"""Regression tests for the privilege-escalation fix (GH private report, v1.24.0).

Attack: a low-privilege user creates a test case whose ``http_request`` step
calls the app's own admin endpoints (e.g. ``PUT /api/v1/auth/users/<self>/role``).
Before the fix the internal test client attached an admin Bearer token to
*every* request, so the attacker's user-defined step executed with admin
privileges and could promote itself to admin.

Fix: user-defined ``http_request`` steps now execute with the *initiating
user's* credentials (``auth_client``), while built-in test actions keep the
internal admin semantics.
"""

import pytest


@pytest.fixture(autouse=True)
def _enable_registration(monkeypatch):
    """SEC-01: 注册默认关闭，攻击场景测试需要开放注册来创建低权限用户。"""
    monkeypatch.setenv("PROTOFORGE_ALLOW_REGISTRATION", "true")
    import protoforge.config as cfg
    old_settings = cfg._settings
    cfg._settings = None
    yield
    cfg._settings = old_settings


async def _admin_token(client) -> str:
    """Get a working admin token regardless of earlier-test pollution.

    Other test files (test_500_boundary.py failed-login tests, password tests)
    can lock the admin account or change its password in the shared
    user_manager singleton. Restore admin/admin before logging in so these
    tests are order-independent.
    """
    from protoforge.core.auth import user_manager

    await user_manager.reset_login_attempts("admin")
    # NOTE: "admin" itself is rejected by the weak-password policy, so reset
    # to a strong password and log in with that.
    ok, msg = await user_manager.admin_reset_password("admin", "Admin#Reset123")
    assert ok, f"admin password reset failed: {msg}"
    resp = await client.post("/api/v1/auth/login", json={
        "username": "admin", "password": "Admin#Reset123",
    })
    assert resp.status_code == 200, f"admin login failed: {resp.text}"
    token = resp.json().get("token") or resp.json().get("access_token")
    assert token, f"no token in admin login response: {resp.json()}"
    return token


@pytest.mark.asyncio
async def test_http_request_step_cannot_escalate_role(auth_enabled, client):
    """The reported exploit: http_request -> PUT /auth/users/<self>/role."""
    from protoforge.api.v1.test_routes import _close_internal_client

    # 1. Attacker registers (role "user") and logs in.
    resp = await client.post("/api/v1/auth/register", json={
        "username": "esc_attacker", "password": "Attacker#12345",
    })
    assert resp.status_code in (200, 409), resp.text

    resp = await client.post("/api/v1/auth/login", json={
        "username": "esc_attacker", "password": "Attacker#12345",
    })
    assert resp.status_code == 200, resp.text
    attacker_token = resp.json().get("token") or resp.json().get("access_token")
    assert attacker_token, f"no token in login response: {resp.json()}"

    # 2. Verify attacker starts as plain "user".
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json().get("role") == "user"

    # 3. Run a test case whose only step is the escalation attempt.
    # v1.24.2: the step is blocked outright by the account-management guard
    # (second layer) — it never reaches the endpoint and is marked ERROR.
    case_def = {
        "name": "self-promote",
        "steps": [{
            "name": "escalate",
            "action": "http_request",
            "params": {
                "method": "PUT",
                "url": "/api/v1/auth/users/esc_attacker/role",
                "body": {"role": "admin"},
            },
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_def]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert report.get("total") == 1, f"unexpected report: {report}"

    # 4. The step is blocked by the account-management guard.
    cases = report.get("test_cases", [])
    assert cases, f"no test cases in report: {report}"
    steps = cases[0].get("steps", [])
    assert steps, f"no steps in report: {report}"
    step = steps[0]
    status = step.get("status", "").lower()
    assert status == "error", (
        f"expected the escalation attempt to be blocked (error), "
        f"got status={status}, error={step.get('error')}, "
        f"actual={step.get('actual')}"
    )
    assert "account-management" in str(step.get("error", "")), step

    # 5. Role is still "user" — the attack failed.
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200
    assert resp.json().get("role") == "user", "PRIVILEGE ESCALATION STILL WORKS"

    await _close_internal_client()


@pytest.mark.asyncio
async def test_admin_http_request_steps_still_work(auth_enabled, client):
    """Admin-initiated runs keep working: http_request executes with admin identity.

    Note: account-management routes (auth/users, auth/admin, auth/change-password)
    are blocked for *all* test steps since v1.24.2 (anti-poisoning guard), so the
    admin step targets a normal read-only endpoint instead.
    """
    from protoforge.api.v1.test_routes import _close_internal_client

    admin_token = await _admin_token(client)

    case_def = {
        "name": "admin-list-cases",
        "steps": [{
            "name": "list_cases",
            "action": "http_request",
            "params": {"method": "GET", "url": "/api/v1/tests/cases"},
        }],
    }
    resp = await client.post(
        "/api/v1/tests/run",
        json={"test_cases": [case_def]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    steps = resp.json().get("test_cases", [{}])[0].get("steps", [])
    assert steps and steps[0].get("status", "").lower() == "passed", (
        f"admin http_request step broke: {steps}"
    )

    await _close_internal_client()


@pytest.mark.asyncio
async def test_test_plan_run_cannot_escalate_role(auth_enabled, client):
    """v1.24.2 regression: POST /test-plans/{id}/run used the admin internal client.

    A test plan's http_request steps must run as the initiating user, not admin.
    """
    from protoforge.api.v1.test_routes import _close_internal_client

    # 1. Attacker registers and logs in.
    resp = await client.post("/api/v1/auth/register", json={
        "username": "plan_attacker", "password": "Attacker#12345",
    })
    assert resp.status_code in (200, 409), resp.text
    resp = await client.post("/api/v1/auth/login", json={
        "username": "plan_attacker", "password": "Attacker#12345",
    })
    assert resp.status_code == 200, resp.text
    attacker_token = resp.json().get("token") or resp.json().get("access_token")

    # 2. Store an escalation test case (the v1.24.2 guard blocks it outright).
    case_def = {
        "name": "plan-escalate",
        "steps": [{
            "name": "escalate",
            "action": "http_request",
            "params": {
                "method": "PUT",
                "url": "/api/v1/auth/users/plan_attacker/role",
                "body": {"role": "admin"},
            },
        }],
    }
    resp = await client.post(
        "/api/v1/tests/cases",
        json=case_def,
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    case_id = resp.json().get("id")

    # 3. Wrap the case in a suite, and the suite in a test plan.
    resp = await client.post(
        "/api/v1/tests/suites",
        json={"name": "esc-suite", "test_case_ids": [case_id]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    suite_id = resp.json().get("id")

    resp = await client.post(
        "/api/v1/test-plans",
        json={"name": "esc-plan", "test_suite_ids": [suite_id]},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    plan_id = resp.json().get("id")

    # 4. Attacker runs the plan: the step is blocked by the
    #    account-management guard and never reaches the endpoint.
    resp = await client.post(
        f"/api/v1/test-plans/{plan_id}/run",
        json={},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    run = resp.json()
    suite_reports = run.get("report_data", {}).get("suites", []) or run.get("suites", [])
    assert suite_reports, f"no suite reports in run: {run}"
    report_id = suite_reports[0].get("report_id")
    assert report_id, f"suite report missing report_id: {suite_reports}"

    resp = await client.get(
        f"/api/v1/tests/reports/{report_id}",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    report = resp.json()
    steps = report.get("test_cases", [{}])[0].get("steps", [])
    assert steps, f"no steps in report: {report}"
    assert steps[0].get("status", "").lower() == "error", (
        f"expected the escalation attempt to be blocked (error), got: {steps[0]}"
    )
    assert "account-management" in str(steps[0].get("error", "")), steps[0]

    # 5. Role is still "user" — the attack failed.
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200
    assert resp.json().get("role") == "user", "PRIVILEGE ESCALATION VIA TEST PLAN STILL WORKS"

    await _close_internal_client()


@pytest.mark.asyncio
async def test_stored_case_poisoning_blocked(auth_enabled, client):
    """v1.24.2 second layer: a stored case cannot escalate when an admin runs it.

    A low-privilege user stores a case whose http_request step changes their own
    role. Even when an administrator later runs that stored case, the
    account-management route is refused and the role stays "user".
    """
    from protoforge.api.v1.test_routes import _close_internal_client

    # 1. Attacker stores the poisoned case (no assertions — before the guard
    #    this step would silently "pass" when executed by an admin).
    resp = await client.post("/api/v1/auth/register", json={
        "username": "poisoner", "password": "Poisoner#12345",
    })
    assert resp.status_code in (200, 409), resp.text
    resp = await client.post("/api/v1/auth/login", json={
        "username": "poisoner", "password": "Poisoner#12345",
    })
    attacker_token = resp.json().get("token") or resp.json().get("access_token")

    case_def = {
        "name": "poisoned-case",
        "steps": [{
            "name": "promote-me",
            "action": "http_request",
            "params": {
                "method": "PUT",
                "url": "/api/v1/auth/users/poisoner/role",
                "body": {"role": "admin"},
            },
        }],
    }
    resp = await client.post(
        "/api/v1/tests/cases",
        json=case_def,
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200, resp.text
    case_id = resp.json().get("id")

    # 2. Admin runs the stored case.
    admin_token = await _admin_token(client)

    resp = await client.post(
        f"/api/v1/tests/run/case/{case_id}",
        json={},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    steps = resp.json().get("test_cases", [{}])[0].get("steps", [])
    assert steps, f"no steps in report: {resp.json()}"
    assert steps[0].get("status", "").lower() == "error", (
        f"expected the poisoned step to be blocked (error), got: {steps[0]}"
    )
    assert "account-management" in str(steps[0].get("error", "")), steps[0]

    # 3. The attacker's role is still "user".
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert resp.status_code == 200
    assert resp.json().get("role") == "user", "STORED-CASE POISONING STILL WORKS"

    await _close_internal_client()
