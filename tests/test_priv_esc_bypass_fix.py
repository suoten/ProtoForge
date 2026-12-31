"""Regression tests for the bypass fixes (second report, Joshua Urianza/RootReap3r).

v1.24.2 blocked user-defined ``http_request`` steps from account-management
routes, but three bypasses remained:

1. Built-in actions (``start_protocol``, ``delete_device``, ...) still ran with
   the internal admin client and put user input into URL path segments, so
   ``protocol = "../auth/admin/reset-password?x="`` reached the admin-only
   password-reset route.
2. The account-route block compared the raw URL text: percent-encoding
   (``/api/v1/%61uth/...``) and dot-segment traversal (``/api/v1/x/../auth/...``)
   slipped past it when an administrator ran a stored case.
3. Admin-initiated runs executed steps with full admin privileges, so stored
   cases could reach any admin-only route (/settings, /backup, ...).

Fix (v1.25.2): every step runs with the initiating user's credentials (admin
re-signed as ``operator``), no admin fallback, and an httpx request hook
refuses account-management routes by their *final decoded* path.
"""

import pytest

_ADMIN_RESET_PW = "Admin#Reset123"


async def _admin_token(client) -> str:
    from protoforge.core.auth import user_manager

    await user_manager.reset_login_attempts("admin")
    ok, msg = await user_manager.admin_reset_password("admin", _ADMIN_RESET_PW)
    assert ok, f"admin password reset failed: {msg}"
    resp = await client.post("/api/v1/auth/login", json={
        "username": "admin", "password": _ADMIN_RESET_PW,
    })
    assert resp.status_code == 200, f"admin login failed: {resp.text}"
    token = resp.json().get("token") or resp.json().get("access_token")
    assert token, f"no token in admin login response: {resp.json()}"
    return token


async def _user_token(client, name: str) -> str:
    """Create (or reuse) a plain user account and return its bearer token."""
    from protoforge.core.auth import user_manager

    user = user_manager.get_user_by_username(name)
    if not user:
        created = await user_manager.create_user(name, "Bypass#12345", role="user")
        assert created, f"failed to create user {name}"
    resp = await client.post("/api/v1/auth/login", json={
        "username": name, "password": "Bypass#12345",
    })
    assert resp.status_code == 200, f"{name} login failed: {resp.text}"
    token = resp.json().get("token") or resp.json().get("access_token")
    assert token, f"no token in login response: {resp.json()}"
    return token


def _run_step_status(report: dict) -> tuple[str, str]:
    cases = report.get("test_cases", [])
    assert cases, f"no test cases in report: {report}"
    steps = cases[0].get("steps", [])
    assert steps, f"no steps in report: {report}"
    return steps[0].get("status", "").lower(), str(steps[0].get("error", ""))


@pytest.mark.asyncio
async def test_start_protocol_traversal_cannot_reset_admin_password(auth_enabled, client):
    """Bypass 1a: start_protocol path traversal reached the admin password reset."""
    from protoforge.api.v1.test_routes import _close_internal_client

    attacker_token = await _user_token(client, "bypass_user1")
    await _admin_token(client)  # ensures admin password is Admin#Reset123

    case_def = {
        "name": "reset-admin-via-start-protocol",
        "steps": [{
            "name": "pwn",
            "action": "start_protocol",
            "params": {
                "protocol": "../auth/admin/reset-password?x=",
                "config": {"username": "admin", "new_password": "Hacked#99999"},
            },
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_def]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, error = _run_step_status(resp.json())
    assert status == "error", f"expected blocked step, got status={status} error={error}"
    assert "account-management" in error, error

    # The admin password is unchanged: old password still works, new one does not.
    resp = await client.post("/api/v1/auth/login", json={
        "username": "admin", "password": _ADMIN_RESET_PW,
    })
    assert resp.status_code == 200, "admin password was changed by the traversal attack!"
    resp = await client.post("/api/v1/auth/login", json={
        "username": "admin", "password": "Hacked#99999",
    })
    assert resp.status_code in (401, 423), "attacker-set password unexpectedly valid!"

    await _close_internal_client()


@pytest.mark.asyncio
async def test_delete_device_traversal_cannot_delete_account(auth_enabled, client):
    """Bypass 1b: delete_device path traversal reached the admin-only user delete route."""
    from protoforge.api.v1.test_routes import _close_internal_client

    attacker_token = await _user_token(client, "bypass_user2")

    case_def = {
        "name": "delete-account-via-delete-device",
        "steps": [{
            "name": "pwn",
            "action": "delete_device",
            "params": {"device_id": "../auth/users/bypass_user2"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_def]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, error = _run_step_status(resp.json())
    assert status == "error", f"expected blocked step, got status={status} error={error}"
    assert "account-management" in error, error

    # The account survives.
    resp = await client.post("/api/v1/auth/login", json={
        "username": "bypass_user2", "password": "Bypass#12345",
    })
    assert resp.status_code == 200, "attacker account was deleted by the traversal attack!"

    await _close_internal_client()


@pytest.mark.asyncio
async def test_encoded_and_traversal_paths_blocked_for_admin_runs(auth_enabled, client):
    """Bypass 2: percent-encoding and dot-segment paths slipped past the textual check."""
    from protoforge.api.v1.test_routes import _close_internal_client

    attacker_token = await _user_token(client, "bypass_user3")
    admin_token = await _admin_token(client)

    # Attacker stores the poisoned case (no assertions — it must never succeed).
    case_def = {
        "name": "encoded-role-change",
        "steps": [
            {
                "name": "percent-encoded",
                "action": "http_request",
                "params": {
                    "method": "PUT",
                    "url": "/api/v1/%61uth/users/bypass_user3/role",
                    "body": {"role": "admin"},
                },
            },
            {
                "name": "dot-segment",
                "action": "http_request",
                "params": {
                    "method": "PUT",
                    "url": "/api/v1/x/../auth/users/bypass_user3/role",
                    "body": {"role": "admin"},
                },
            },
        ],
    }
    resp = await client.post(
        "/api/v1/tests/cases",
        json=case_def,
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    case_id = resp.json().get("id")

    resp = await client.post(
        f"/api/v1/tests/run/case/{case_id}",
        json={},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    steps = resp.json().get("test_cases", [{}])[0].get("steps", [])
    assert len(steps) == 2, f"expected 2 steps: {resp.json()}"
    for step in steps:
        assert step.get("status", "").lower() == "error", (
            f"expected encoded/traversal step to be blocked, got: {step}"
        )
        assert "account-management" in str(step.get("error", "")), step

    # The attacker's role is still "user".
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200
    assert resp.json().get("role") == "user", "ENCODED PATH BYPASS STILL WORKS"

    await _close_internal_client()


@pytest.mark.asyncio
async def test_admin_initiated_steps_run_as_operator(auth_enabled, client):
    """Bypass 3: admin-started steps must not run with admin privileges."""
    from protoforge.api.v1.test_routes import _close_internal_client

    admin_token = await _admin_token(client)

    # An admin-only route is refused for admin-initiated test steps...
    case_admin_only = {
        "name": "admin-only-probe",
        "steps": [{
            "name": "list_users",
            "action": "http_request",
            "params": {"method": "GET", "url": "/api/v1/auth/users"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_admin_only]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, error = _run_step_status(resp.json())
    assert status == "error", f"admin-initiated step reached an admin-only route: {error}"

    # ...while operator-level actions still work for the same admin-initiated run.
    # v1.25.3 regression: the re-signed operator token must carry the "Bearer "
    # prefix, otherwise HTTPBearer-protected routes answer 401 "Not
    # authenticated" (functional bug reported by RootReap3r on v1.25.2).
    case_operator = {
        "name": "operator-level",
        "steps": [{
            "name": "list_devices",
            "action": "http_request",
            "params": {"method": "GET", "url": "/api/v1/devices"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_operator]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, error = _run_step_status(resp.json())
    assert status == "passed", (
        f"admin-initiated http_request against an HTTPBearer route broke: {error}"
    )

    # A plain read-only endpoint keeps working too.
    case_cases = {
        "name": "operator-level-cases",
        "steps": [{
            "name": "list_cases",
            "action": "http_request",
            "params": {"method": "GET", "url": "/api/v1/tests/cases"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_cases]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, _ = _run_step_status(resp.json())
    assert status == "passed", f"operator-level step broke for admin-initiated run: {status}"

    # Built-in device actions also keep working for admin-initiated runs —
    # and the device must really be created (no 401-in-disguise fake green).
    case_device = {
        "name": "builtin-device",
        "steps": [{
            "name": "create",
            "action": "create_device",
            "params": {"id": "bypass-admin-device", "name": "Bypass Admin Device", "protocol": "modbus_tcp"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_device]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, error = _run_step_status(resp.json())
    assert status == "passed", f"built-in create_device broke for admin-initiated run: {error}"

    resp = await client.get(
        "/api/v1/devices",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    devices = resp.json().get("devices", [])
    ids = [d.get("id") or d.get("device_id") for d in devices]
    assert "bypass-admin-device" in ids, (
        f"admin-initiated create_device reported passed but created nothing: {ids}"
    )

    await _close_internal_client()


@pytest.mark.asyncio
async def test_user_run_builtin_actions_cannot_create_devices(auth_enabled, client):
    """Behavior change: a plain "user" can no longer create devices via test steps."""
    from protoforge.api.v1.test_routes import _close_internal_client

    attacker_token = await _user_token(client, "bypass_user4")
    admin_token = await _admin_token(client)

    case_def = {
        "name": "user-create-device",
        "steps": [{
            "name": "create",
            "action": "create_device",
            "params": {"id": "bypass-user-device", "name": "User Device", "protocol": "modbus_tcp"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_def]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    status, _ = _run_step_status(resp.json())
    # The step is refused (403) — with no assertions it still reports "passed",
    # so verify the effect instead: the device must NOT exist.
    resp = await client.get(
        "/api/v1/devices",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    devices = resp.json().get("devices", [])
    names = [d.get("id") or d.get("device_id") or d.get("name") for d in devices]
    assert "bypass-user-device" not in names, f"user created a device via test step: {names}"

    await _close_internal_client()
