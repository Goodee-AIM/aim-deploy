import base64
import json
import os
import time

from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROMETHEUS_URL = os.getenv(
    "PROMETHEUS_URL",
    "http://10.104.169.41:9090"
).rstrip("/")

JENKINS_URL = os.getenv("JENKINS_URL", "").rstrip("/")
JENKINS_USER = os.getenv("JENKINS_USER", "")
JENKINS_TOKEN = os.getenv("JENKINS_TOKEN", "")

CHECK_INTERVAL = 5
MAX_EVALUATION_AGE = 90
FAILURE_THRESHOLD = int(os.getenv("FAILURE_THRESHOLD", "3"))
DRY_RUN = os.getenv("DRY_RUN", "true").lower() != "false"

METRICS = {
    "version": "aim_model_quality_loaded_version",
    "evaluation_success": "aim_model_quality_evaluation_success",
    "failures": "aim_model_quality_consecutive_failures",
    "incident": "aim_model_quality_incident",
    "timestamp": "aim_model_quality_last_evaluation_timestamp_seconds",
    "passed": "aim_model_quality_passed",
}


def get_metrics():
    names = "|".join(METRICS.values())

    query = (
        '{__name__=~"' + names + '",'
        'namespace="cnc-wearpoint",'
        'job="monitoring/aim-model-quality-validator"}'
    )

    url = (
        PROMETHEUS_URL
        + "/api/v1/query?"
        + urlencode({"query": query})
    )

    with urlopen(url, timeout=10) as response:
        result = json.load(response)

    if result["status"] != "success":
        raise RuntimeError("Prometheus query failed")

    values = {}
    sources = set()

    for item in result["data"]["result"]:
        metric = item["metric"]
        name = metric["__name__"]

        if name in values:
            raise RuntimeError("Duplicate validator metric")

        values[name] = float(item["value"][1])

        sources.add((
            metric.get("instance"),
            metric.get("pod"),
        ))

    if len(sources) != 1:
        raise RuntimeError("Expected one validator instance")

    if not all(name in values for name in METRICS.values()):
        raise RuntimeError("Missing validator metrics")

    return {
        key: values[name]
        for key, name in METRICS.items()
    }


def should_rollback(metrics, now):
    age = now - metrics["timestamp"]

    return (
        metrics["version"] == 2
        and metrics["evaluation_success"] == 1
        and metrics["passed"] == 0
        and metrics["incident"] == 1
        and metrics["failures"] >= FAILURE_THRESHOLD
        and 0 <= age <= MAX_EVALUATION_AGE
    )


def trigger_rollback():
    if DRY_RUN:
        print("[DRY-RUN] Rollback requested: version 2 -> 1")
        return

    if not all([JENKINS_URL, JENKINS_USER, JENKINS_TOKEN]):
        raise RuntimeError("Jenkins configuration is missing")

    credentials = f"{JENKINS_USER}:{JENKINS_TOKEN}"
    token = base64.b64encode(credentials.encode()).decode()

    payload = urlencode({
        "OPERATION": "ROLLBACK",
        "MODEL_ALIAS": "champion",
        "APPLY_DEPLOY": "true",
    }).encode()

    request = Request(
        JENKINS_URL + "/job/aim-model-deploy/buildWithParameters",
        data=payload,
        headers={
            "Authorization": f"Basic {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    with urlopen(request, timeout=15) as response:
        if response.status != 201:
            raise RuntimeError("Unexpected Jenkins response")

        print("[ROLLBACK] Jenkins accepted rollback request")


def main():
    attempted = False

    print(f"[START] Auto Rollback Controller")
    print(f"[CONFIG] DRY_RUN={DRY_RUN}")

    while True:
        try:
            metrics = get_metrics()
            now = time.time()

            print(
                "[STATUS]",
                f"version={metrics['version']:.0f}",
                f"incident={metrics['incident']:.0f}",
                f"failures={metrics['failures']:.0f}",
            )

            if (
                metrics["version"] == 1
                and metrics["incident"] == 0
                and metrics["passed"] == 1
                and metrics["evaluation_success"] == 1
                and 0 <= now - metrics["timestamp"] <= MAX_EVALUATION_AGE
            ):
                if attempted:
                    print("[RECOVERED] Model quality restored")

                attempted = False

            elif not attempted and should_rollback(metrics, now):
                attempted = True
                print("[INCIDENT] Model regression detected")
                trigger_rollback()

        except Exception as exc:
            print("[ERROR]", type(exc).__name__)

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
