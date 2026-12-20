# argocd test
import argparse
import base64
import json
import os
import subprocess
import urllib.request
import urllib.parse
import urllib.error


parser = argparse.ArgumentParser()
parser.add_argument("--import-test", action="store_true")
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()


if args.import_test:
    secret = json.loads(
        subprocess.check_output([
            "kubectl", "-n", "auth-import-test",
            "get", "secret", "keycloak-import-env",
            "-o", "json"
        ])
    )["data"]

    username = base64.b64decode(
        secret["KC_BOOTSTRAP_ADMIN_USERNAME"]
    ).decode()

    password = base64.b64decode(
        secret["KC_BOOTSTRAP_ADMIN_PASSWORD"]
    ).decode()

    base_url = "http://localhost:18084"

else:
    username = os.environ["KC_BOOTSTRAP_ADMIN_USERNAME"]
    password = os.environ["KC_BOOTSTRAP_ADMIN_PASSWORD"]
    base_url = os.environ["KEYCLOAK_URL"].rstrip("/")


realm = "aim"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect())


token_request = urllib.request.Request(
    f"{base_url}/realms/master/protocol/openid-connect/token",
    data=urllib.parse.urlencode({
        "client_id": "admin-cli",
        "grant_type": "password",
        "username": username,
        "password": password,
    }).encode(),
    method="POST",
    headers={
        "Content-Type": "application/x-www-form-urlencoded"
    }
)

with opener.open(token_request, timeout=15) as response:
    token = json.load(response)["access_token"]

print("[SUCCESS] Temporary admin authentication")


def api(path, method="GET", payload=None):
    request = urllib.request.Request(
        f"{base_url}/admin/realms/{realm}{path}",
        data=(
            json.dumps(payload).encode()
            if payload is not None else None
        ),
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )

    try:
        with opener.open(request, timeout=15) as response:
            body = response.read()
            return json.loads(body) if body else None

    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"{method} {path}: HTTP {error.code}"
        ) from None


def get_client(client_id):
    query = urllib.parse.urlencode({"clientId": client_id})
    clients = api(f"/clients?{query}")

    return next(
        c for c in clients
        if c["clientId"] == client_id
    )


def ensure_role(mapping_path, role):
    assigned = api(mapping_path)

    if any(r["id"] == role["id"] for r in assigned):
        print("[EXISTS]", role["name"])
        return

    if args.apply:
        api(mapping_path, "POST", [role])

        assert any(
            r["id"] == role["id"]
            for r in api(mapping_path)
        ), "Role assignment verification failed"

        print("[ADDED]", role["name"])

    else:
        print("[PLAN] Add role:", role["name"])


def remove_pending_group(user):
    uid = user["id"]
    groups = api(f"/users/{uid}/groups?first=0&max=100")

    pending = next(
        (g for g in groups
         if g["path"] == "/pending-members"),
        None
    )

    if pending is None:
        print("[CLEAN]", user["username"])
        return

    if args.apply:
        api(
            f"/users/{uid}/groups/{pending['id']}",
            "DELETE"
        )

        assert not any(
            g["path"] == "/pending-members"
            for g in api(
                f"/users/{uid}/groups?first=0&max=100"
            )
        ), "Group removal verification failed"

        print("[REMOVED] pending-members:", user["username"])

    else:
        print("[PLAN] Remove pending-members:", user["username"])


backend = get_client("aim-backend")
management = get_client("realm-management")
permissions = get_client("admin-permissions")
audit = get_client("aim-audit")

backend_user = api(
    f"/clients/{backend['id']}/service-account-user"
)

permissions_user = api(
    f"/clients/{permissions['id']}/service-account-user"
)

audit_user = api(
    f"/clients/{audit['id']}/service-account-user"
)

uid = backend_user["id"]
management_id = management["id"]

print("\n=== Security check ===")

allowed = {
    "query-users",
    "query-groups",
    "view-users",
}

mapping = (
    f"/users/{uid}/role-mappings/clients/{management_id}"
)

effective = {
    r["name"] for r in api(f"{mapping}/composite")
}

unexpected = effective - allowed

if unexpected:
    raise RuntimeError(
        f"Unexpected management roles: {sorted(unexpected)}"
    )

# 감사 서비스 계정의 관리 권한 검사
audit_allowed = {"view-events"}

audit_mapping = (
    f"/users/{audit_user['id']}"
    f"/role-mappings/clients/{management_id}"
)

audit_effective = {
    r["name"]
    for r in api(f"{audit_mapping}/composite")
}

audit_unexpected = audit_effective - audit_allowed

if audit_unexpected:
    raise RuntimeError(
        "Unexpected audit management roles: "
        f"{sorted(audit_unexpected)}"
    )

# 감사 서비스 계정은 승인된 회원 그룹에 속하면 안 됨
audit_groups = api(
    f"/users/{audit_user['id']}/groups?first=0&max=100"
)

if any(
    g["path"] != "/pending-members"
    for g in audit_groups
):
    raise RuntimeError(
        "Unexpected audit service account group"
    )

print("[SUCCESS] Audit security check")

print("\n=== Realm role ===")

role = api("/roles/aim-approval-service")

ensure_role(
    f"/users/{uid}/role-mappings/realm",
    role
)


print("\n=== Client roles ===")

for name in sorted(allowed):
    role = api(
        f"/clients/{management_id}/roles/{name}"
    )
    ensure_role(mapping, role)

print("\n=== Audit service account roles ===")

# 감사 로그 읽기 전용 권한 부여
audit_role = api(
    f"/clients/{management_id}/roles/view-events"
)

ensure_role(audit_mapping, audit_role)

# 감사 Client에 필요한 Role Scope만 명시적으로 허용
audit_scope_mapping = (
    f"/clients/{audit['id']}"
    f"/scope-mappings/clients/{management_id}"
)

ensure_role(audit_scope_mapping, audit_role)

print("\n=== Service account groups ===")

remove_pending_group(backend_user)
remove_pending_group(permissions_user)
remove_pending_group(audit_user)


if args.apply:
    # 기존 백엔드 관리 권한 검증
    effective = {
        r["name"] for r in api(f"{mapping}/composite")
    }

    assert effective == allowed, \
        "Management role verification failed"

    # 감사 서비스 계정의 관리 권한 검증
    audit_effective = {
        r["name"]
        for r in api(f"{audit_mapping}/composite")
    }

    if audit_effective != audit_allowed:
        raise RuntimeError(
            "Audit management role verification failed"
        )

    # 감사 Client의 Role Scope 검증
    audit_scoped = {
        r["name"]
        for r in api(audit_scope_mapping)
    }

    if audit_scoped != audit_allowed:
        raise RuntimeError(
            "Audit role scope verification failed"
        )

    # 감사 서비스 계정의 그룹 소속 검증
    audit_groups = api(
        f"/users/{audit_user['id']}/groups?first=0&max=100"
    )

    if audit_groups:
        raise RuntimeError(
            "Audit service account group verification failed"
        )

    # 서비스 관련 Realm Role 상속 여부 검증
    audit_realm_roles = {
        r["name"]
        for r in api(
            f"/users/{audit_user['id']}"
            "/role-mappings/realm/composite"
        )
    }

    forbidden_roles = {
        "aim-pending",
        "aim-user",
        "aim-admin",
        "aim-approval-service",
    }

    if audit_realm_roles & forbidden_roles:
        raise RuntimeError(
            "Unexpected audit realm roles"
        )

    print("[SUCCESS] Audit minimum permissions verified")
    print("\n[SUCCESS] Service account bootstrap completed")

else:
    print("\n[SUCCESS] Dry run completed")
    print("No configuration changes applied")