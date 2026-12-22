import argparse
import os
import subprocess
import sys
from pathlib import Path

import json

from urllib.parse import urlencode
from urllib.request import urlopen

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[1]

MANIFEST_PATH = ROOT / "k8s/serving-k8s.yaml"

UPDATE_SCRIPT = ROOT / "scripts/update_model_manifest.py"

MODEL_NAME = "cnc-wearpoint-multitask-onnx-test"

TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI",
    "http://localhost:5000"
)

parser = argparse.ArgumentParser()

parser.add_argument(
    "--alias",
    choices=["champion", "fault-test"],
    default="champion"
)

parser.add_argument(
    "--apply",
    action="store_true"
)

parser.add_argument(
    "--operation",
    choices=["DEPLOY", "FAULT_TEST", "ROLLBACK"],
    default="DEPLOY"
)

args = parser.parse_args()

expected_alias = (
    "fault-test" if args.operation == "FAULT_TEST"
    else "champion"
)

if args.alias != expected_alias:
    raise RuntimeError("Invalid alias for selected operation")

# =========================
# 1. 현재 Git 배포 버전 확인
# =========================

yaml = YAML(typ="safe")

with MANIFEST_PATH.open(encoding="utf-8") as file:
    documents = list(yaml.load_all(file))

matches = []

for doc in documents:

    if not doc or doc.get("kind") != "Deployment":
        continue

    if doc["metadata"]["name"] != "cnc-wearpoint-serving":
        continue

    containers = doc["spec"]["template"]["spec"]["containers"]

    for container in containers:

        envs = {
            env["name"]: env.get("value")
            for env in container.get("env", [])
        }

        if "MODEL_VERSION" in envs:
            matches.append(envs)

if len(matches) != 1:
    raise RuntimeError("Expected one model-serving container")

current_version = str(matches[0]["MODEL_VERSION"])

current_uri = matches[0].get("MODEL_URI")

expected_uri = f"models:/{MODEL_NAME}/{current_version}"

if current_uri != expected_uri:
    raise RuntimeError("MODEL_VERSION and MODEL_URI mismatch")

# =========================
# 2. MLflow REST API 조회
# =========================

query = urlencode({
    "name": MODEL_NAME,
    "alias": args.alias
})

url = (
    f"{TRACKING_URI.rstrip('/')}"
    f"/api/2.0/mlflow/registered-models/alias?{query}"
)

with urlopen(url, timeout=10) as response:
    result = json.load(response)

model = result["model_version"]

target_version = str(model["version"])

model_tags = {
    tag["key"]: tag["value"]
    for tag in model.get("tags", [])
}

print("=== Model Sync ===")
print("Alias:", args.alias)
print("Current Git version:", current_version)
print("Target version:", target_version)

# =========================
# 3. 모델 상태 확인
# =========================

if model.get("status") != "READY":
    raise RuntimeError("Target model is not READY")

# =========================
# 4. 버전 변경 감지
# =========================

if args.operation == "DEPLOY":
    if current_version == "2":
        raise RuntimeError("Normal deployment blocked during fault test")

elif args.operation == "FAULT_TEST":
    if current_version != "1" or target_version != "2":
        raise RuntimeError("Fault test requires version 1 -> version 2")

    if model_tags.get("deployment_eligible", "").lower() != "false":
        raise RuntimeError("Unexpected fault model eligibility")

elif args.operation == "ROLLBACK":
    if target_version != "1":
        raise RuntimeError("Rollback target must be version 1")

    if current_version not in ("1", "2"):
        raise RuntimeError("Unexpected current version for rollback")

if current_version == target_version:
    print("[INFO] Model version is unchanged.")
    raise SystemExit(0)

print("[INFO] Model version change detected.")

# =========================
# 5. 실제 변경 권한 확인
# =========================

if args.apply and args.operation != "FAULT_TEST":

    if model_tags.get(
        "deployment_eligible", "false"
    ).lower() != "true":
        raise RuntimeError(
            "Target model is not approved for deployment"
        )

# =========================
# 6. 매니페스트 변경 스크립트 호출
# =========================

command = [
    sys.executable,
    str(UPDATE_SCRIPT),
    "--version",
    target_version
]

if args.apply:
    command.append("--apply")

subprocess.run(command, check=True)