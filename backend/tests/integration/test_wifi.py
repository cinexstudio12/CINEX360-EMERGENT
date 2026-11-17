"""Integration tests: guest WiFi sign-in with a one-time code, customer + visit + consent, and device authorisation."""
import re

import pytest

import capture
import wifi
from .conftest import signup

pytestmark = pytest.mark.anyio

GRANT = "http://gw.local:2050/auth?tok={token}&redir={redirect_url}"


async def setup(make_client, **over):
    owner = await make_client()
    await signup(owner, business="TEST WiFi Cafe")
    body = {"enabled": True, "brand": "generic", "require_code": True, "network_name": "Cafe Guest",
            "generic": {"grant_url": GRANT}} | over
    r = await owner.put("/api/wifi/settings", json=body)
    assert r.status_code == 200, r.text
    return owner, r.json()["public_slug"]


async def latest_code(owner, contact):
    msgs = [m for m in (await owner.get("/api/messages")).json() if m["to"] == contact and "WiFi code" in m["body"]]
    return re.match(r"(\d{6})", msgs[0]["body"]).group(1)


async def test_portal_disabled_until_set_up(make_client):
    owner = await make_client()
    await signup(owner)
    slug = (await owner.get("/api/wifi/settings")).json()["public_slug"]
    assert (await (await make_client()).get(f"/api/public/{slug}/wifi")).status_code == 404


async def test_sign_in_with_sms_code(make_client):
    owner, slug = await setup(make_client)
    guest = await make_client()
    info = (await guest.get(f"/api/public/{slug}/wifi")).json()
    assert info["network_name"] == "Cafe Guest" and info["require_code"] and "TEST WiFi Cafe" in info["consent_text"]

    device = {"mac": "aa:bb:cc:00:11:22", "token": "t0k", "redirect_url": "http://example.com/"}
    r = await guest.post(f"/api/public/{slug}/wifi/start", json={"phone": "9876 5432", "name": "Wei Ling", "accept_terms": True,
                                                                 "consents": ["whatsapp"], "device": device})
    assert r.status_code == 201, r.text
    start = r.json()
    assert start == {"code_required": True, "login_id": start["login_id"], "sent_to": "sms"}
    code = await latest_code(owner, "+6598765432")

    wrong = "000000" if code != "000000" else "111111"
    r = await guest.post(f"/api/public/{slug}/wifi/verify", json={"login_id": start["login_id"], "code": wrong})
    assert r.status_code == 400 and "4 tries left" in r.json()["detail"]
    r = await guest.post(f"/api/public/{slug}/wifi/verify", json={"login_id": start["login_id"], "code": code})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["connected"] is True and done["redirect"] == "http://gw.local:2050/auth?tok=t0k&redir=http%3A%2F%2Fexample.com%2F"
    assert done["first_name"] == "Wei" and done["new_member"] is True and done["voucher"]["title"] == "10% off your next visit"
    # The code works once
    assert (await guest.post(f"/api/public/{slug}/wifi/verify", json={"login_id": start["login_id"], "code": code})).status_code == 409

    # Customer recorded from WiFi, with marketing consent kept separate and a visit for today
    c = (await owner.get("/api/customers", params={"q": "98765432"})).json()["items"][0]
    assert c["acquisition_channel"] == "wifi" and c["visit_count"] == 1
    detail = (await owner.get(f"/api/customers/{c['id']}")).json()
    assert detail["consents"]["whatsapp"]["status"] == "granted" and "sms" not in detail["consents"]
    logins = (await owner.get("/api/wifi/logins")).json()
    assert logins[0]["verified"] and logins[0]["authorized"] and logins[0]["customer"] == "Wei Ling"


async def test_wifi_without_marketing_consent_still_connects(make_client):
    owner, slug = await setup(make_client, require_code=False)
    guest = await make_client()
    r = await guest.post(f"/api/public/{slug}/wifi/start", json={"email": "guest@example.com", "accept_terms": True,
                                                                 "device": {"token": "x"}})
    assert r.status_code == 201 and r.json()["connected"] is True and r.json()["voucher"] is None
    c = (await owner.get("/api/customers", params={"q": "guest@example.com"})).json()["items"][0]
    assert (await owner.get(f"/api/customers/{c['id']}")).json()["consents"] == {}
    # A second sign-in the same day doesn't add another visit
    await guest.post(f"/api/public/{slug}/wifi/start", json={"email": "guest@example.com", "accept_terms": True})
    assert (await owner.get(f"/api/customers/{c['id']}")).json()["visits"].__len__() == 1


async def test_email_code_and_too_many_tries(make_client, outbox):
    owner, slug = await setup(make_client)
    guest = await make_client()
    start = (await guest.post(f"/api/public/{slug}/wifi/start", json={"email": "codey@example.com", "accept_terms": True})).json()
    assert start["sent_to"] == "email"
    mail = next(m for m in outbox if m["to"] == "codey@example.com")
    code = re.match(r"(\d{6})", mail["text"]).group(1)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(wifi.MAX_CODE_ATTEMPTS):
        await guest.post(f"/api/public/{slug}/wifi/verify", json={"login_id": start["login_id"], "code": wrong})
    r = await guest.post(f"/api/public/{slug}/wifi/verify", json={"login_id": start["login_id"], "code": code})
    assert r.status_code == 410


async def test_sign_in_is_rate_limited(make_client, monkeypatch):
    _, slug = await setup(make_client)
    monkeypatch.setattr(capture, "PUBLIC_PER_CONTACT_PER_DAY", 2)
    guest = await make_client()
    for _ in range(2):
        assert (await guest.post(f"/api/public/{slug}/wifi/start", json={"phone": "91112233", "accept_terms": True})).status_code == 201
    assert (await guest.post(f"/api/public/{slug}/wifi/start", json={"phone": "91112233", "accept_terms": True})).status_code == 429


async def test_controller_failure_still_records_customer(make_client):
    owner, slug = await setup(make_client, brand="unifi", require_code=False,
                              unifi={"controller_url": "http://127.0.0.1:9", "username": "u", "password": "p"})
    s = (await owner.get("/api/wifi/settings")).json()["settings"]
    assert s["unifi"]["password_set"] is True and "password" not in s["unifi"]
    # Saving again without a password keeps the stored one
    await owner.put("/api/wifi/settings", json={"enabled": True, "brand": "unifi", "require_code": False,
                                                "unifi": {"controller_url": "http://127.0.0.1:9", "username": "u"}})
    assert (await owner.get("/api/wifi/settings")).json()["settings"]["unifi"]["password_set"] is True
    r = await (await make_client()).post(f"/api/public/{slug}/wifi/start", json={"phone": "93334455", "accept_terms": True,
                                                                                 "device": {"mac": "aa:bb:cc:dd:ee:ff"}})
    assert r.status_code == 201 and r.json()["connected"] is False and "ask the staff" in r.json()["message"]
    assert (await owner.get("/api/customers", params={"q": "93334455"})).json()["total"] == 1
    assert (await owner.get("/api/wifi/logins")).json()[0]["error"]
    test = (await owner.post("/api/wifi/test")).json()
    assert test["ok"] is False and "Couldn't reach" in test["message"]


async def test_settings_validation(make_client):
    owner = await make_client()
    await signup(owner)
    bad = await owner.put("/api/wifi/settings", json={"enabled": True, "brand": "generic", "success_url": "javascript:alert(1)"})
    assert bad.status_code == 422
    bad = await owner.put("/api/wifi/settings", json={"enabled": True, "brand": "cisco"})
    assert bad.status_code == 422


async def test_controller_password_is_encrypted_and_never_returned(make_client):
    from sqlalchemy import select
    from db import SessionLocal
    import models
    owner, slug = await setup(make_client, brand="unifi", require_code=False,
                              unifi={"controller_url": "http://127.0.0.1:9", "username": "u", "password": "s3cret-pw"})
    async with SessionLocal() as session:
        b = await session.scalar(select(models.Business).where(models.Business.public_slug == slug))
        stored = b.settings["wifi"]["unifi"]["password"]
    assert stored.startswith("enc:v1:") and "s3cret-pw" not in stored
    assert wifi.wifi_settings(b)["unifi"]["password"] == "s3cret-pw"
    # Other settings screens don't return it either
    capture_settings = (await owner.get("/api/capture/settings")).json()
    assert "wifi" not in capture_settings["settings"] and "enc:v1" not in str(capture_settings)
