
import json
import os
import subprocess
import sys

from urllib.parse import urlencode
from urllib.request import urlopen

from ruamel.yaml import YAML


MODEL_NAME = "cnc-wearpoint-multitask-onnx-test"
DEPLOYMENT_NAME = "cnc-wearpoint-serving"

TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI",
    "http://mlflow.aim.internal"
)


def log(*args):
    print(*args, file=sys.stderr)


# 1. 최신 main 브랜치의 배포 매니페스트 조회

manifest = subprocess.check_output(
    [
        "git",
        "show",
        "origin/main:k8s/serving-k8s.yaml",
    ],
    text=True,
    encoding="utf-8",
)

yaml = YAML(typ="safe")
documents = list(yaml.load_all(manifest))

matches = []

for doc in documents:
    if not doc or doc.get("kind") != "Deployment":
        continue

    if doc["metadata"]["name"] != DEPLOYMENT_NAME:
        continue

    containers = doc["spec"]["template"]["spec"]["containers"]

    for container in containers:
        if container["name"] != "serving":
            continue

        envs = {
            env["name"]: env.get("value")
            for env in container.get("env", [])
        }

        matches.append(envs)

if len(matches) != 1:
    raise RuntimeError("Expected exactly one serving container")

envs = matches[0]

current_version = str(envs["MODEL_VERSION"])

if current_version == "2":
    log("[BLOCKED] Model fault test is active.")
    print("BLOCKED")
    sys.exit(0)

if envs.get("MODEL_NAME") != MODEL_NAME:
    raise RuntimeError("Unexpected model name")

if envs.get("MODEL_URI") != f"models:/{MODEL_NAME}/{current_version}":
    raise RuntimeError("MODEL_URI and MODEL_VERSION mismatch")


# 2. MLflow Champion 모델 조회

query = urlencode({
    "name": MODEL_NAME,
    "alias": "champion",
})

url = (
    f"{TRACKING_URI.rstrip('/')}"
    f"/api/2.0/mlflow/registered-models/alias?{query}"
)

with urlopen(url, timeout=10) as response:
    result = json.load(response)

model = result["model_version"]

target_version = str(model["version"])

tags = {
    tag["key"]: tag["value"]
    for tag in model.get("tags", [])
}

eligible = (
    tags.get("deployment_eligible", "false").lower()
    == "true"
)

log("=== Model Watch ===")
log("Model:", MODEL_NAME)
log("Current Git version:", current_version)
log("Champion version:", target_version)
log("Target status:", model["status"])
log("Deployment eligible:", eligible)


# 3. 모델 상태 확인

if model["status"] != "READY":
    log("[BLOCKED] Target model is not READY.")
    print("BLOCKED")
    sys.exit(0)


# 4. 동일 버전 확인

if current_version == target_version:
    log("[INFO] Model version is unchanged.")
    print("NO_CHANGE")
    sys.exit(0)


# 5. 배포 적격성 확인

if not eligible:
    log("[BLOCKED] Model is not approved for deployment.")
    print("BLOCKED")
    sys.exit(0)


# 6. 모델 버전 변경 감지

log("[INFO] Model version change detected.")
log("[INFO] Model deployment is required.")

print("DEPLOY")
