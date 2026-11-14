"""Integration tests: email verification, passwords, sessions and login rate limiting."""
import pytest

import auth
from .conftest import PASSWORD, link_token, signup, unique_email

pytestmark = pytest.mark.anyio


async def login(client, email, password=PASSWORD):
    return await client.post("/api/auth/login", json={"email": email, "password": password})


# --- Email verification ------------------------------------------------------

async def test_signup_sends_verification_email(client, outbox):
    email = unique_email()
    user = await signup(client, email=email)
    assert user["email_verified"] is False
    assert outbox[-1]["to"] == email and "Confirm" in outbox[-1]["subject"]

    token = link_token(outbox, email, "/verify-email")
    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json()["email_verified"] is True
    assert (await client.get("/api/auth/me")).json()["email_verified"] is True
    # Links are single-use
    assert (await client.post("/api/auth/verify-email", json={"token": token})).status_code == 400


async def test_verify_rejects_unknown_token(client):
    r = await client.post("/api/auth/verify-email", json={"token": "not-a-real-token-123"})
    assert r.status_code == 400 and "invalid or has expired" in r.json()["detail"]


async def test_resend_verification_is_rate_limited(client, outbox):
    email = unique_email()
    await signup(client, email=email)
    r = await client.post("/api/auth/resend-verification")
    assert r.status_code == 429  # signup just sent one
    assert len([m for m in outbox if m["to"] == email]) == 1


async def test_verification_can_be_required(client, monkeypatch, outbox):
    monkeypatch.setattr(auth, "REQUIRE_EMAIL_VERIFICATION", True)
    email = unique_email()
    await signup(client, email=email)
    assert (await client.get("/api/customers")).status_code == 403
    assert (await client.get("/api/auth/me")).status_code == 200  # auth endpoints still work
    await client.post("/api/auth/verify-email", json={"token": link_token(outbox, email, "/verify-email")})
    assert (await client.get("/api/customers")).status_code == 200


# --- Forgot / reset / change password ----------------------------------------

async def test_forgot_password_does_not_reveal_accounts(client, outbox):
    r = await client.post("/api/auth/forgot-password", json={"email": unique_email()})
    assert r.status_code == 202 and r.json() == {"sent": True}
    assert outbox == []


async def test_reset_password_flow(make_client, outbox):
    email = unique_email()
    browser = await make_client()
    await signup(browser, email=email)
    other_device = await make_client()
    assert (await login(other_device, email)).status_code == 200

    anon = await make_client()
    assert (await anon.post("/api/auth/forgot-password", json={"email": email.upper()})).status_code == 202
    token = link_token(outbox, email, "/reset-password")
    assert (await anon.post("/api/auth/reset-password", json={"token": token, "password": "short"})).status_code == 422
    assert (await anon.post("/api/auth/reset-password", json={"token": token, "password": "brand-new-pass"})).status_code == 204

    assert (await login(anon, email)).status_code == 401
    assert (await login(anon, email, "brand-new-pass")).status_code == 200
    # Resetting signs out every existing session
    assert (await browser.get("/api/auth/me")).status_code == 401
    assert (await other_device.get("/api/auth/me")).status_code == 401
    # The link only works once
    assert (await anon.post("/api/auth/reset-password", json={"token": token, "password": "another-pass-1"})).status_code == 400


async def test_only_newest_reset_link_works(client, outbox):
    email = unique_email()
    await signup(client, email=email)
    await client.post("/api/auth/forgot-password", json={"email": email})
    first = link_token(outbox, email, "/reset-password")
    await client.post("/api/auth/forgot-password", json={"email": email})
    second = link_token(outbox, email, "/reset-password")
    assert first != second
    assert (await client.post("/api/auth/reset-password", json={"token": first, "password": "new-password-1"})).status_code == 400
    assert (await client.post("/api/auth/reset-password", json={"token": second, "password": "new-password-1"})).status_code == 204


async def test_reset_requests_are_limited_per_hour(client, outbox):
    email = unique_email()
    await signup(client, email=email)
    for _ in range(5):
        assert (await client.post("/api/auth/forgot-password", json={"email": email})).status_code == 202
    resets = [m for m in outbox if m["to"] == email and "Reset" in m["subject"]]
    assert len(resets) == auth.MAX_RESET_REQUESTS_PER_HOUR


async def test_expired_reset_link(client, outbox, monkeypatch):
    monkeypatch.setattr(auth, "RESET_MINUTES", -1)
    email = unique_email()
    await signup(client, email=email)
    await client.post("/api/auth/forgot-password", json={"email": email})
    r = await client.post("/api/auth/reset-password", json={"token": link_token(outbox, email, "/reset-password"), "password": "new-password-1"})
    assert r.status_code == 400


async def test_change_password(make_client):
    email = unique_email()
    here = await make_client()
    await signup(here, email=email)
    elsewhere = await make_client()
    await login(elsewhere, email)

    r = await here.post("/api/auth/change-password", json={"current_password": "wrong-one", "new_password": "new-password-1"})
    assert r.status_code == 400 and "current password" in r.json()["detail"]
    r = await here.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "new-password-1"})
    assert r.status_code == 200
    assert (await here.get("/api/auth/me")).status_code == 200      # this session continues
    assert (await elsewhere.get("/api/auth/me")).status_code == 401  # others are signed out
    assert (await login(elsewhere, email, "new-password-1")).status_code == 200


async def test_logout_everywhere(make_client):
    email = unique_email()
    a = await make_client()
    await signup(a, email=email)
    b = await make_client()
    await login(b, email)
    assert (await a.post("/api/auth/logout-all")).status_code == 204
    assert (await a.get("/api/auth/me")).status_code == 401
    assert (await b.get("/api/auth/me")).status_code == 401
    assert (await login(b, email)).status_code == 200  # can sign in again


# --- Rate limiting -----------------------------------------------------------

async def test_too_many_failed_logins_lock_the_email(make_client):
    email = unique_email()
    await signup(await make_client(), email=email)
    attacker = await make_client()
    for _ in range(auth.MAX_FAILURES_PER_EMAIL):
        assert (await login(attacker, email, "wrong-password")).status_code == 401
    r = await login(attacker, email)  # even the right password is refused for now
    assert r.status_code == 429 and "Too many failed attempts" in r.json()["detail"]
    # A different email from the same place is unaffected
    other = unique_email()
    await signup(await make_client(), email=other)
    assert (await login(attacker, other)).status_code == 200


async def test_successful_login_clears_failures(make_client):
    email = unique_email()
    await signup(await make_client(), email=email)
    c = await make_client()
    for _ in range(auth.MAX_FAILURES_PER_EMAIL - 1):
        await login(c, email, "wrong-password")
    assert (await login(c, email)).status_code == 200
    for _ in range(auth.MAX_FAILURES_PER_EMAIL - 1):
        assert (await login(c, email, "wrong-password")).status_code == 401
    assert (await login(c, email)).status_code == 200


async def test_too_many_failures_from_one_ip(make_client, monkeypatch):
    monkeypatch.setattr(auth, "MAX_FAILURES_PER_IP", 3)
    attacker = await make_client(ip="203.0.113.77")
    for _ in range(3):
        await login(attacker, unique_email(), "guess")
    email = unique_email()
    await signup(await make_client(), email=email)
    assert (await login(attacker, email)).status_code == 429
    assert (await login(await make_client(), email)).status_code == 200


async def test_workspace_locked_until_email_confirmed_when_required(make_client, outbox, monkeypatch):
    import auth
    monkeypatch.setattr(auth, "REQUIRE_EMAIL_VERIFICATION", True)
    owner = await make_client()
    await signup(owner)
    who = (await owner.get("/api/auth/me")).json()
    assert who["verification_required"] is True and who["email_verified"] is False
    r = await owner.get("/api/customers")
    assert r.status_code == 403 and r.json()["detail"] == "Confirm your email address to continue"
    await owner.post("/api/auth/verify-email", json={"token": link_token(outbox, who["email"], "/verify-email")})
    assert (await owner.get("/api/auth/me")).json()["verification_required"] is False
    assert (await owner.get("/api/customers")).status_code == 200
