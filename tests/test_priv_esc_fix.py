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
    # expected.status_code == 403: after the fix the step runs as the attacker
    # (role "user") and the admin-only endpoint must reject it.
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
            "expected": {"status_code": 403},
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

    # 4. The step now carries the attacker's identity → 403 expected.
    cases = report.get("test_cases", [])
    assert cases, f"no test cases in report: {report}"
    steps = cases[0].get("steps", [])
    assert steps, f"no steps in report: {report}"
    step = steps[0]
    status = step.get("status", "").lower()
    assert status == "passed", (
        f"expected the escalation attempt to be rejected with 403 "
        f"(step asserts status_code=403), got status={status}, error={step.get('error')}, "
        f"actual={step.get('actual')}"
    )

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
    """Admin-initiated runs keep working: http_request executes with admin identity."""
    from protoforge.api.v1.test_routes import _close_internal_client

    resp = await client.post("/api/v1/auth/login", json={
        "username": "admin", "password": "admin",
    })
    admin_token = resp.json().get("token") or resp.json().get("access_token")

    case_def = {
        "name": "admin-list-users",
        "steps": [{
            "name": "list_users",
            "action": "http_request",
            "params": {"method": "GET", "url": "/api/v1/auth/users"},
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
