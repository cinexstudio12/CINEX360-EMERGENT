"""Unit tests for auth helpers and email templates (no database, no network)."""
import uuid
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException, Response

import auth
import emailer


def test_new_token_is_random_and_only_its_hash_is_stored():
    raw1, hash1 = auth.new_token()
    raw2, hash2 = auth.new_token()
    assert raw1 != raw2 and hash1 != hash2
    assert len(raw1) >= 40  # 32 random bytes, URL-safe
    assert hash1 == auth.hash_token(raw1)
    assert raw1 not in hash1 and len(hash1) == 64


def test_normalize_email():
    assert auth.normalize_email("  Ayushi.S@Example.COM ") == "ayushi.s@example.com"


def test_session_cookie_carries_user_and_session_version():
    user = SimpleNamespace(id=uuid.uuid4(), session_version=3)
    response = Response()
    auth._set_session_cookie(response, user)
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{auth.SESSION_COOKIE}=") and "HttpOnly" in cookie and "SameSite=lax" in cookie
    token = cookie.split(";")[0].split("=", 1)[1]
    claims = jwt.decode(token, auth.JWT_SECRET, algorithms=[auth.JWT_ALGORITHM])
    assert claims["sub"] == str(user.id) and claims["sv"] == 3


def test_user_out_reports_verification():
    business = SimpleNamespace(id=uuid.uuid4(), name="Bistro")
    base = dict(id=uuid.uuid4(), email="a@b.com", full_name="A B", role="owner", business=business)
    assert auth.user_out(SimpleNamespace(**base, email_verified_at=None))["email_verified"] is False
    assert auth.user_out(SimpleNamespace(**base, email_verified_at=auth.now()))["email_verified"] is True


@pytest.mark.anyio
@pytest.mark.parametrize("role,allowed", [("owner", True), ("manager", True), ("staff", False)])
async def test_require_role(role, allowed):
    check = auth.require_role("owner", "manager")
    user = SimpleNamespace(role=role)
    if allowed:
        assert await check(user=user) is user
    else:
        with pytest.raises(HTTPException) as e:
            await check(user=user)
        assert e.value.status_code == 403 and "owners or managers" in e.value.detail


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_email_templates_include_link_and_name():
    url = "http://localhost:3000/verify-email?token=abc"
    subject, text = emailer.verify_email("Ayushi", url)
    assert "Confirm" in subject and url in text and "Hi Ayushi" in text and "48 hours" in text
    subject, text = emailer.reset_password("Ayushi", "http://x/reset-password?token=t")
    assert "Reset" in subject and "30 minutes" in text and "ignore this email" in text
    subject, text = emailer.invitation("Sarah Chen", "Sora Kitchen", "manager", "http://x/accept-invite?token=t")
    assert subject == "Sarah Chen invited you to Sora Kitchen on Cinex360"
    assert "as manager" in text and "7 days" in text


def test_link_uses_app_url(monkeypatch):
    monkeypatch.setattr(emailer, "APP_URL", "https://app.cinex360.com")
    assert emailer.link("/reset-password?token=x") == "https://app.cinex360.com/reset-password?token=x"
