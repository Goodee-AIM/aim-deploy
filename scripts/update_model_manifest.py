import argparse
import difflib
from io import StringIO
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

# =========================
# 1. 기본 설정
# =========================

ROOT = Path(__file__).resolve().parents[1]

MANIFEST_PATH = ROOT / "k8s/serving-k8s.yaml"

DEPLOYMENT_NAME = "cnc-wearpoint-serving"

MODEL_NAME = "cnc-wearpoint-multitask-onnx-test"

parser = argparse.ArgumentParser()

parser.add_argument(
    "--version",
    type=int,
    required=True
)

parser.add_argument(
    "--apply",
    action="store_true",
    help="Apply changes to the local YAML file"
)

args = parser.parse_args()

if args.version < 1:
    raise ValueError("Model version must be positive")

target_version = str(args.version)

target_uri = f"models:/{MODEL_NAME}/{target_version}"

# =========================
# 2. 기존 YAML 읽기
# =========================

yaml = YAML()
yaml.preserve_quotes = True
yaml.indent(mapping=2, sequence=4, offset=2)

original_text = MANIFEST_PATH.read_text(encoding="utf-8")

documents = list(yaml.load_all(original_text))

# =========================
# 3. 대상 Deployment 찾기
# =========================

deployments = [
    doc for doc in documents
    if doc
    and doc.get("kind") == "Deployment"
    and doc.get("metadata", {}).get("name") == DEPLOYMENT_NAME
]

if len(deployments) != 1:
    raise RuntimeError("Expected exactly one Serving Deployment")

deployment = deployments[0]

containers = deployment["spec"]["template"]["spec"]["containers"]

# =========================
# 4. 대상 환경 변수 찾기
# =========================

matches = []

for container in containers:
    env_map = {
        env["name"]: env
        for env in container.get("env", [])
    }

    if {"MODEL_URI", "MODEL_VERSION"} <= env_map.keys():
        matches.append(env_map)

if len(matches) != 1:
    raise RuntimeError("Expected exactly one model-serving container")

env_map = matches[0]

uri_env = env_map["MODEL_URI"]
version_env = env_map["MODEL_VERSION"]

if "value" not in uri_env or "value" not in version_env:
    raise RuntimeError("Expected direct environment variable values")

old_uri = uri_env["value"]
old_version = str(version_env["value"])

# =========================
# 5. 변경 필요 여부 확인
# =========================

print("=== Model Deployment Update ===")
print("Manifest:", MANIFEST_PATH)
print("Current version:", old_version)
print("Target version:", target_version)
print("Current URI:", old_uri)
print("Target URI:", target_uri)

if old_version == target_version and old_uri == target_uri:
    print("\n[INFO] No changes required.")
    raise SystemExit(0)

# =========================
# 6. 환경 변수 변경
# =========================

uri_env["value"] = DoubleQuotedScalarString(target_uri)

version_env["value"] = DoubleQuotedScalarString(target_version)

# =========================
# 7. 변경사항 미리보기
# =========================

buffer = StringIO()
yaml.dump_all(documents, buffer)

updated_text = buffer.getvalue()

print("\n=== YAML Diff ===")

diff = difflib.unified_diff(
    original_text.splitlines(),
    updated_text.splitlines(),
    fromfile="before/serving-k8s.yaml",
    tofile="after/serving-k8s.yaml",
    lineterm=""
)

print("\n".join(diff))

# =========================
# 8. 파일 저장 여부
# =========================

if args.apply:
    MANIFEST_PATH.write_text(
        updated_text,
        encoding="utf-8"
    )

    print("\n[APPLY] Local manifest updated.")

else:
    print("\n[DRY-RUN] No files modified.")