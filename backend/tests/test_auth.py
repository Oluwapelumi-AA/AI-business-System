"""Authentication, sessions, password reset, MFA and HTTP hardening."""

from __future__ import annotations

import pyotp

from tests.conftest import BUSINESS, PASSWORD, count_emails, latest_email_token, signup, superuser_conn


async def test_register_verify_login_me(new_client):
    c = new_client()
    await signup(c, "ada@example.com")
    r = await c.get("/v1/auth/me")
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "ada@example.com" and body["email_verified"] is True and body["mfa_enabled"] is False


async def test_register_does_not_reveal_existing_accounts(new_client):
    c = new_client()
    payload = {"email": "dup@example.com", "password": PASSWORD, "display_name": "Dup"}
    assert (await c.post("/v1/auth/register", json=payload)).status_code == 202
    assert (await c.post("/v1/auth/register", json=payload)).status_code == 202
    assert count_emails("dup@example.com") == 1


async def test_weak_password_rejected(new_client):
    r = await new_client().post(
        "/v1/auth/register", json={"email": "w@example.com", "password": "short", "display_name": "W"}
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "weak_password"
    assert "short" not in r.text  # submitted values are never echoed


async def test_unverified_user_cannot_create_business(new_client):
    c = new_client()
    await signup(c, "unverified@example.com", verify=False)
    r = await c.post("/v1/businesses", json=BUSINESS)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_not_verified"


async def test_verification_token_is_single_use(new_client):
    c = new_client()
    await c.post("/v1/auth/register", json={"email": "once@example.com", "password": PASSWORD, "display_name": "O"})
    token = latest_email_token("once@example.com", "Verify")
    assert (await c.post("/v1/auth/verify-email", json={"token": token})).status_code == 200
    r = await c.post("/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_token"


async def test_login_failures_are_generic(new_client):
    c = new_client()
    await signup(c, "real@example.com")
    wrong_pw = await new_client().post(
        "/v1/auth/login", json={"email": "real@example.com", "password": "nope nope nope"}
    )
    no_user = await new_client().post(
        "/v1/auth/login", json={"email": "ghost@example.com", "password": "nope nope nope"}
    )
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json()["error"]["message"] == no_user.json()["error"]["message"]


async def test_account_lockout_after_five_failures(new_client):
    c = new_client()
    await signup(c, "lock@example.com")
    attacker = new_client()
    for _ in range(5):
        r = await attacker.post("/v1/auth/login", json={"email": "lock@example.com", "password": "wrong password!"})
        assert r.status_code == 401
    r = await attacker.post("/v1/auth/login", json={"email": "lock@example.com", "password": PASSWORD})
    assert r.status_code == 429


async def test_session_cookie_attributes(new_client):
    c = new_client()
    await c.post("/v1/auth/register", json={"email": "ck@example.com", "password": PASSWORD, "display_name": "C"})
    r = await c.post("/v1/auth/login", json={"email": "ck@example.com", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("__host-session=")
    for attr in ("httponly", "secure", "samesite=lax", "path=/"):
        assert attr in cookie
    assert "domain=" not in cookie


async def test_logout_revokes_session(new_client):
    c = new_client()
    await signup(c, "out@example.com")
    stolen = dict(c.cookies)
    assert (await c.post("/v1/auth/logout")).status_code == 204
    replay = new_client()
    replay.cookies.update(stolen)
    assert (await replay.get("/v1/auth/me")).status_code == 401


async def test_csrf_header_required_for_cookie_requests(new_client):
    c = new_client()
    await signup(c, "csrf@example.com")
    r = await c.post("/v1/businesses", json=BUSINESS, headers={"X-Requested-With": ""})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_rejected"


async def test_password_reset_revokes_sessions(new_client):
    c = new_client()
    await signup(c, "reset@example.com")
    anon = new_client()
    assert (await anon.post("/v1/auth/password/forgot", json={"email": "reset@example.com"})).status_code == 202
    assert (await anon.post("/v1/auth/password/forgot", json={"email": "nobody@example.com"})).status_code == 202
    token = latest_email_token("reset@example.com", "Reset")
    new_pw = "a completely new passphrase"
    assert (
        await anon.post("/v1/auth/password/reset", json={"token": token, "new_password": new_pw})
    ).status_code == 200
    assert (await c.get("/v1/auth/me")).status_code == 401  # old session revoked
    assert (
        await anon.post("/v1/auth/password/reset", json={"token": token, "new_password": new_pw})
    ).status_code == 422
    assert (
        await new_client().post("/v1/auth/login", json={"email": "reset@example.com", "password": new_pw})
    ).status_code == 200


async def test_mfa_enrol_login_and_replay_protection(new_client):
    c = new_client()
    await signup(c, "mfa@example.com")
    enrol = (await c.post("/v1/auth/mfa/enrol")).json()
    totp = pyotp.TOTP(enrol["secret"])
    r = await c.post("/v1/auth/mfa/confirm", json={"code": totp.now()})
    assert r.status_code == 200
    recovery = r.json()["recovery_codes"]
    assert len(recovery) == 10

    # The secret is stored encrypted, never in plain text.
    with superuser_conn() as conn:
        stored = conn.execute("select secret_encrypted from mfa_totp").fetchone()[0]
    assert enrol["secret"].encode() not in bytes(stored)

    d = new_client()
    r = await d.post("/v1/auth/login", json={"email": "mfa@example.com", "password": PASSWORD})
    assert r.json()["mfa_required"] is True
    r = await d.get("/v1/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "mfa_required"
    # The code used to confirm enrolment cannot be replayed.
    r = await d.post("/v1/auth/mfa/verify", json={"code": totp.now()})
    assert r.status_code == 422
    # A recovery code works exactly once.
    assert (await d.post("/v1/auth/mfa/verify", json={"recovery_code": recovery[0]})).status_code == 200
    assert (await d.get("/v1/auth/me")).status_code == 200

    e = new_client()
    await e.post("/v1/auth/login", json={"email": "mfa@example.com", "password": PASSWORD})
    assert (await e.post("/v1/auth/mfa/verify", json={"recovery_code": recovery[0]})).status_code == 422


async def test_security_headers_and_error_shape(new_client):
    r = await new_client().get("/v1/does-not-exist", headers={"X-Request-ID": "req-12345678"})
    assert r.status_code == 404
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"] == "req-12345678"
    assert r.json()["error"]["correlation_id"] == "req-12345678"
    assert "Traceback" not in r.text


async def test_request_body_limit(new_client):
    r = await new_client().post(
        "/v1/auth/register", content=b"{" + b" " * 1_100_000 + b"}", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 413


async def test_unknown_fields_rejected(new_client):
    r = await new_client().post(
        "/v1/auth/register",
        json={"email": "x@example.com", "password": PASSWORD, "display_name": "X", "is_admin": True},
    )
    assert r.status_code == 422
