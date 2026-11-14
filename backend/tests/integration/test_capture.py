"""Integration tests: public sign-up, stamp card, receipt claims, feedback, WhatsApp opt-in, capture settings."""
import hashlib
import hmac
import json
import uuid

import pytest

import capture
from .conftest import signup

pytestmark = pytest.mark.anyio


async def owner_and_slug(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Kopi Corner")
    s = (await owner.get("/api/capture/settings")).json()
    return owner, s["public_slug"], s


async def test_public_info(make_client):
    _, slug, _ = await owner_and_slug(make_client)
    anon = await make_client()
    info = (await anon.get(f"/api/public/{slug}")).json()
    assert info["business_name"] == "TEST Kopi Corner"
    assert info["welcome_offer"]["title"] == "10% off your next visit"
    assert "TEST Kopi Corner" in info["consent_text"]
    assert info["stamps"] == {"enabled": True, "target": 6, "reward_title": "Free drink"}
    assert (await anon.get("/api/public/nope123456")).status_code == 404


async def test_join_creates_customer_consents_and_welcome_voucher(make_client, outbox):
    owner, slug, _ = await owner_and_slug(make_client)
    anon = await make_client()
    r = await anon.post(f"/api/public/{slug}/join", json={
        "phone": "9123 4567", "email": "Mei@Example.com", "name": "Mei Ling", "birthday": "1992-12-18",
        "consents": ["whatsapp", "email"], "placement": "table", "ref": "ig_oct"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["first_name"] == "Mei" and d["new_member"] is True
    v = d["voucher"]
    assert v["title"] == "10% off your next visit" and v["status"] == "active" and len(v["code"]) == 6

    # Delivered on WhatsApp (logged locally) because they agreed to it
    msgs = (await owner.get("/api/messages")).json()
    assert len(msgs) == 1 and msgs[0]["channel"] == "whatsapp" and msgs[0]["status"] == "logged"
    assert v["code"] in msgs[0]["body"] and msgs[0]["to"] == "+6591234567"

    cust = (await owner.get("/api/customers", params={"q": "4567"})).json()["items"][0]
    assert cust["acquisition_channel"] == "qr"
    detail = (await owner.get(f"/api/customers/{cust['id']}")).json()
    assert set(detail["consents"]) == {"whatsapp", "email"}

    # The welcome offer is given once per customer
    again = (await anon.post(f"/api/public/{slug}/join", json={"phone": "+65 9123 4567", "placement": "receipt"})).json()
    assert again["voucher"] is None and again["new_member"] is False and "already" in again["message"]


async def test_join_without_consent_shows_voucher_but_sends_nothing(make_client):
    owner, slug, _ = await owner_and_slug(make_client)
    r = await (await make_client()).post(f"/api/public/{slug}/join", json={"phone": "92223333", "placement": "delivery"})
    assert r.json()["voucher"]["code"]
    assert (await owner.get("/api/messages")).json() == []
    c = (await owner.get("/api/customers")).json()["items"][0]
    assert c["acquisition_channel"] == "delivery"


async def test_join_validation_and_rate_limit(make_client, monkeypatch):
    _, slug, _ = await owner_and_slug(make_client)
    anon = await make_client()
    assert (await anon.post(f"/api/public/{slug}/join", json={"name": "No contact"})).status_code == 422
    assert (await anon.post(f"/api/public/{slug}/join", json={"phone": "123"})).status_code == 422
    monkeypatch.setattr(capture, "PUBLIC_PER_IP_PER_HOUR", 2)
    flood = await make_client()
    for i in range(2):
        assert (await flood.post(f"/api/public/{slug}/join", json={"phone": f"9100000{i}"})).status_code == 201
    assert (await flood.post(f"/api/public/{slug}/join", json={"phone": "91000009"})).status_code == 429


async def test_stamp_card_with_daily_code_and_reward(make_client):
    owner, slug, s = await owner_and_slug(make_client)
    await owner.put("/api/capture/settings", json={"stamps": {"enabled": True, "target": 2, "claim_gives_stamp": True,
                    "reward": {"title": "Free kopi", "discount_type": "item", "item_text": "Kopi", "expiry_days": 30}}})
    code = (await owner.get("/api/counter/today")).json()["stamp_code"]
    anon = await make_client()
    wrong = "0000" if code != "0000" else "1111"
    assert (await anon.post(f"/api/public/{slug}/stamp", json={"phone": "93334444", "code": wrong})).status_code == 400

    r = await anon.post(f"/api/public/{slug}/stamp", json={"phone": "93334444", "code": code, "name": "Ravi"})
    assert r.status_code == 200 and r.json()["stamps"] == 1 and r.json()["reward"] is None
    # One stamp per day
    assert (await anon.post(f"/api/public/{slug}/stamp", json={"phone": "93334444", "code": code})).status_code == 409

    # Staff add the next day's stamp at the counter; the card is full and the reward is issued
    import auth  # noqa: F401
    cid = (await owner.get("/api/customers", params={"q": "3334444"})).json()["items"][0]["id"]
    from db import SessionLocal
    import models
    async with SessionLocal() as db:
        st = await db.get(models.Stamp, (await db.execute(
            models.Stamp.__table__.select().where(models.Stamp.customer_id == cid))).first().id)
        st.stamp_date = st.stamp_date.replace(day=1) if st.stamp_date.day != 1 else st.stamp_date.replace(day=2)
        await db.commit()
    r = await owner.post("/api/counter/visit", json={"phone": "93334444", "amount": 6.5, "add_stamp": True})
    assert r.status_code == 201
    stamp = r.json()["stamp"]
    assert stamp["stamps"] == 2 and stamp["reward"]["title"] == "Free kopi"
    look = (await owner.get("/api/counter/lookup", params={"phone": "93334444"})).json()
    assert look["stamps"] == {"stamps": 0, "target": 2, "card": 2}
    assert [v["title"] for v in look["vouchers"]] == ["Free kopi"]


async def test_receipt_claim_matched_now_and_later(make_client):
    owner, slug, _ = await owner_and_slug(make_client)
    await owner.post("/api/pos/imports", json={"kind": "csv", "rows": [
        {"bill_no": "R-100", "date": "2026-10-20", "time": "12:30", "amount": "42.80"}]})
    anon = await make_client()
    r = await anon.post(f"/api/public/{slug}/claim", json={"phone": "94445555", "bill_ref": "r-100", "name": "Hannah"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "matched" and r.json()["bill"]["amount"] == 42.8
    assert r.json()["stamp"]["stamps"] == 1
    c = (await owner.get("/api/customers", params={"q": "4445555"})).json()["items"][0]
    assert c["visit_count"] == 1 and c["total_spent"] == 42.8 and c["acquisition_channel"] == "receipt"

    # Someone else can't claim the same bill
    assert (await anon.post(f"/api/public/{slug}/claim", json={"phone": "95556666", "bill_ref": "R-100"})).status_code == 409

    # A bill claimed before it's imported is linked when the import arrives
    r = await anon.post(f"/api/public/{slug}/claim", json={"phone": "94445555", "bill_ref": "R-200"})
    assert r.json()["status"] == "pending"
    imp = await owner.post("/api/pos/imports", json={"kind": "csv", "rows": [
        {"bill_no": "R-200", "date": "2026-10-22", "amount": "18"}]})
    assert imp.status_code == 201
    c = (await owner.get(f"/api/customers/{c['id']}")).json()
    assert c["visit_count"] == 2 and c["total_spent"] == 60.8


async def test_feedback_with_and_without_contact(make_client):
    owner, slug, _ = await owner_and_slug(make_client)
    anon = await make_client()
    r = await anon.post(f"/api/public/{slug}/feedback", json={"rating": 4, "comment": "Great laksa"})
    assert r.status_code == 201 and r.json()["voucher"] is None
    r = await anon.post(f"/api/public/{slug}/feedback", json={"rating": 2, "comment": "Slow", "phone": "96667777", "consents": ["sms"]})
    assert r.json()["voucher"]["title"] == "S$5 off your next visit"
    # Reward at most once per 30 days
    r = await anon.post(f"/api/public/{slug}/feedback", json={"rating": 5, "phone": "96667777"})
    assert r.json()["voucher"] is None
    fb = (await owner.get("/api/feedback")).json()
    assert [f["rating"] for f in fb] == [5, 2, 4] and fb[1]["customer"] == "+6596667777"
    assert (await anon.post(f"/api/public/{slug}/feedback", json={"rating": 6})).status_code == 422
    summary = (await owner.get("/api/capture/summary")).json()
    assert summary["feedback"] == {"count": 3, "average": 3.67}


async def test_public_voucher_page(make_client):
    _, slug, _ = await owner_and_slug(make_client)
    v = (await (await make_client()).post(f"/api/public/{slug}/join", json={"phone": "97778888"})).json()["voucher"]
    page = (await (await make_client()).get(f"/api/public/voucher/{v['token']}")).json()
    assert page["code"] == v["code"] and page["business_name"] == "TEST Kopi Corner" and page["status"] == "active"
    assert "customer_id" not in page


def wa_payload(phone_id, sender, text, name="Wei Ming"):
    return {"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": phone_id},
        "contacts": [{"wa_id": sender, "profile": {"name": name}}],
        "messages": [{"from": sender, "type": "text", "text": {"body": text}}]}}]}]}


async def test_whatsapp_opt_in(make_client, monkeypatch):
    owner, slug, _ = await owner_and_slug(make_client)
    pn = "PN-" + uuid.uuid4().hex[:12]
    r = await owner.put("/api/capture/settings", json={"whatsapp": {"number": "+65 6123 4567", "keyword": "VOUCHER", "phone_number_id": pn}})
    assert r.status_code == 200
    # The same WhatsApp number can't be connected to two businesses
    other = await make_client()
    await signup(other)
    assert (await other.put("/api/capture/settings", json={"whatsapp": {"phone_number_id": pn}})).status_code == 409
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    anon = await make_client()
    body = json.dumps(wa_payload(pn, "6598889999", "Hi, I'd like my voucher please")).encode()
    assert (await anon.post("/api/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": "sha256=bad"})).status_code == 401
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    r = await anon.post("/api/webhooks/whatsapp", content=body, headers={"x-hub-signature-256": sig, "content-type": "application/json"})
    assert r.status_code == 200 and r.json() == {"handled": 1}

    c = (await owner.get("/api/customers", params={"q": "98889999"})).json()["items"][0]
    assert c["full_name"] == "Wei Ming" and c["acquisition_channel"] == "whatsapp"
    detail = (await owner.get(f"/api/customers/{c['id']}")).json()
    assert detail["consents"]["whatsapp"]["status"] == "granted"
    msgs = (await owner.get("/api/messages")).json()
    assert msgs[0]["channel"] == "whatsapp" and "10% off" in msgs[0]["body"]
    info = (await anon.get(f"/api/public/{slug}")).json()
    assert info["whatsapp_link"] == "https://wa.me/6561234567?text=VOUCHER"

    # Messages without the keyword, or to unknown numbers, are ignored
    other = json.dumps(wa_payload("PN-UNKNOWN", "6590001111", "VOUCHER")).encode()
    sig = "sha256=" + hmac.new(b"s3cret", other, hashlib.sha256).hexdigest()
    assert (await anon.post("/api/webhooks/whatsapp", content=other, headers={"x-hub-signature-256": sig})).json() == {"handled": 0}


async def test_whatsapp_webhook_verification(make_client, monkeypatch):
    anon = await make_client()
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "verify-me")
    r = await anon.get("/api/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "12345"})
    assert r.status_code == 200 and r.text == "12345"
    r = await anon.get("/api/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"})
    assert r.status_code == 403


async def test_settings_update_and_roles(make_client, outbox):
    owner, slug, s = await owner_and_slug(make_client)
    assert s["settings"]["welcome_offer"]["discount_value"] == 10 and len(s["stamp_code_today"]) == 4
    r = await owner.put("/api/capture/settings", json={
        "welcome_offer": {"enabled": True, "title": "S$3 off", "discount_type": "amount", "discount_value": 3, "expiry_days": 14},
        "consent_text": "Send me {business} news by WhatsApp or email."})
    assert r.status_code == 200
    assert r.json()["settings"]["welcome_offer"]["title"] == "S$3 off"
    assert r.json()["consent_text_preview"] == "Send me TEST Kopi Corner news by WhatsApp or email."
    bad = await owner.put("/api/capture/settings", json={"welcome_offer": {"title": "x", "discount_type": "percent", "discount_value": 150}})
    assert bad.status_code == 422
    v = (await (await make_client()).post(f"/api/public/{slug}/join", json={"phone": "91239876"})).json()["voucher"]
    assert v["title"] == "S$3 off"


async def test_wrong_stamp_codes_are_rate_limited(make_client, monkeypatch):
    """A 4-digit code can't be brute-forced: failed guesses count towards the limit too."""
    _, slug, _ = await owner_and_slug(make_client)
    monkeypatch.setattr(capture, "PUBLIC_PER_CONTACT_PER_DAY", 3)
    anon = await make_client()
    for _ in range(3):
        assert (await anon.post(f"/api/public/{slug}/stamp", json={"phone": "91110000", "code": "abcd"})).status_code in (400, 422)
    assert (await anon.post(f"/api/public/{slug}/stamp", json={"phone": "91110000", "code": "abcd"})).status_code == 429
    # The same number at a different restaurant isn't affected
    _, slug2, _ = await owner_and_slug(make_client)
    assert (await anon.post(f"/api/public/{slug2}/stamp", json={"phone": "91110000", "code": "abcd"})).status_code in (400, 422)
