"""Integration tests: campaigns from templates, audiences and consent, sending, control groups and results."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import campaigns
import offers
from db import SessionLocal
from .conftest import PASSWORD, link_token, signup, unique_email

pytestmark = pytest.mark.anyio
SG = timezone(timedelta(hours=8))


def phone(n: int) -> str:
    """A valid Singapore mobile number (9[0-8]xxxxxx), unique enough for one test business."""
    return f"+65 9{uuid.uuid4().int % 9}{uuid.uuid4().int % 100:02d}{n:04d}"


async def owner_client(make_client, business="TEST Campaign Cafe"):
    owner = await make_client()
    await signup(owner, business=business)
    return owner


async def add_customer(owner, *, consents=("whatsapp",), days_ago=None, name="Test Person", email=None, tags=(), birthday=None, ph=None):
    body = {"full_name": name, "phone": ph or phone(1), "consents": list(consents), "tags": list(tags)}
    if email:
        body["email"] = email
    if birthday:
        body["birthday"] = birthday
    r = await owner.post("/api/customers", json=body)
    assert r.status_code == 201, r.text
    c = r.json()
    if days_ago is not None:
        at = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
        assert (await owner.post(f"/api/customers/{c['id']}/visits", json={"visited_at": at, "amount": 30})).status_code == 201
    return c


async def create(owner, kind, **overrides):
    r = await owner.post("/api/campaigns", json={"kind": kind, "overrides": overrides})
    assert r.status_code == 201, r.text
    return r.json()


async def test_templates_and_create(make_client):
    owner = await owner_client(make_client)
    kinds = [t["kind"] for t in (await owner.get("/api/campaigns/templates")).json()]
    assert kinds == ["winback", "birthday", "quiet_hours", "vip", "welcome", "custom"]
    c = await create(owner, "winback")
    assert c["status"] == "draft" and c["automatic"] and c["audience"] == {"inactive_days": 30, "max_inactive_days": 180}
    assert c["offer"]["discount_value"] == 15
    c2 = await create(owner, "custom", name="Laksa launch", channel="sms", offer=None, message="New laksa at {business}!")
    assert c2["channel"] == "sms" and c2["offer"] is None
    bad = await owner.post("/api/campaigns", json={"kind": "custom", "overrides": {"message": "Hi {first_name"}})
    assert bad.status_code == 422
    listed = (await owner.get("/api/campaigns")).json()
    assert {x["id"] for x in listed} == {c["id"], c2["id"]} and listed[0]["results"]["recipients"] == 0


async def test_preview_counts_only_customers_who_agreed(make_client):
    owner = await owner_client(make_client)
    await add_customer(owner, days_ago=40, name="Ada Agreed")
    await add_customer(owner, days_ago=45, consents=())                       # no consent
    await add_customer(owner, days_ago=50, consents=("email",), email=unique_email())  # agreed to email only
    await add_customer(owner, days_ago=2)                                     # visited recently: not in the audience
    await add_customer(owner, days_ago=400)                                   # gone too long (max 180 days)
    c = await create(owner, "winback")
    p = (await owner.post(f"/api/campaigns/{c['id']}/preview")).json()
    assert (p["matched"], p["eligible"], p["no_consent"], p["control"]) == (3, 1, 2, 0)
    assert p["control_note"] and "Fewer than 20" in p["control_note"]
    assert p["sample_message"].startswith("Hi Ada, we miss you at TEST Campaign Cafe! Here's 15% off when you come back (valid 14 days)")
    assert p["sample_message"].endswith("Reply STOP to opt out.") and p["needs_template"] is True
    assert p["estimated_cost"] == 0.11


async def test_send_issues_unique_vouchers_and_measures_redemptions(make_client):
    owner = await owner_client(make_client)
    a = await add_customer(owner, days_ago=40, name="Ada")
    b = await add_customer(owner, days_ago=60, name="Ben", ph=phone(2))
    c = await create(owner, "winback", whatsapp_template="winback_v1")
    r = (await owner.post(f"/api/campaigns/{c['id']}/send")).json()
    assert r["status"] == "active" and r["logged"] == 2 and r["held_back"] == 0
    msgs = [m for m in (await owner.get("/api/messages")).json() if m["campaign_id"] == c["id"]]
    assert len(msgs) == 2 and all(m["status"] == "logged" for m in msgs)
    vs = [v for v in (await owner.get("/api/vouchers")).json() if v["campaign_id"] == c["id"]]
    assert len({v["code"] for v in vs}) == 2 and all(v["kind"] == "campaign" for v in vs)
    code = next(v["code"] for v in vs if v["customer"] == "Ada")
    assert any(code in m["body"] for m in msgs)

    # Sending again the same day reaches nobody new (cooldown)
    again = (await owner.post(f"/api/campaigns/{c['id']}/send")).json()
    assert again["logged"] == 0 and again["cooling_down"] == 2

    # Ada comes back and uses her voucher on a S$54 bill (S$63.53 before 15% off)
    assert (await owner.post("/api/counter/visit", json={"voucher_code": code, "amount": 54})).status_code == 201
    res = (await owner.get(f"/api/campaigns/{c['id']}")).json()["results"]
    assert res["recipients"] == 2 and res["returned"] == 1 and res["return_rate"] == 0.5
    assert res["vouchers_issued"] == 2 and res["vouchers_redeemed"] == 1 and res["redemption_rate"] == 0.5
    assert res["redemption_revenue"] == 54.0 and res["discounts_given"] == 9.53
    assert res["message_cost"] == 0.22 and res["cost"] == 9.75
    assert res["has_control"] is False and res["revenue_caused"] == 54.0 and res["return_on_cost"] == 5.54
    rec = (await owner.get(f"/api/campaigns/{c['id']}/recipients")).json()
    assert {x["customer"] for x in rec} == {"Ada", "Ben"} and any(x["redeemed_at"] for x in rec)
    assert a["id"] and b["id"]


async def test_control_group_shows_what_the_campaign_caused(make_client):
    owner = await owner_client(make_client)
    phones = [phone(i) for i in range(30)]
    for i, p in enumerate(phones):
        await add_customer(owner, name=f"Guest {i}", tags=["Lunch club"], ph=p)
    c = await create(owner, "custom", name="Lunch club offer", audience={"tags": ["lunch club"]}, control_pct=10,
                     offer={"title": "S$3 off", "discount_type": "amount", "discount_value": 3, "expiry_days": 14},
                     message="Hi {first_name}, {offer}: {code}")
    r = (await owner.post(f"/api/campaigns/{c['id']}/send")).json()
    assert r["status"] == "ended" and r["logged"] == 27 and r["held_back"] == 3
    rec = (await owner.get(f"/api/campaigns/{c['id']}/recipients")).json()
    held = {x["customer"] for x in rec if x["arm"] == "control"}
    assert len(held) == 3 and all(x["voucher_code"] is None for x in rec if x["arm"] == "control")

    # 9 of the 27 who got it come back (S$40 each); 1 of the 3 held back comes anyway (S$40)
    offered = [p for i, p in enumerate(phones) if f"Guest {i}" not in held]
    control = [p for i, p in enumerate(phones) if f"Guest {i}" in held]
    for p in offered[:9] + control[:1]:
        assert (await owner.post("/api/counter/visit", json={"phone": p, "amount": 40})).status_code == 201
    res = (await owner.get(f"/api/campaigns/{c['id']}")).json()["results"]
    assert res["return_rate"] == round(9 / 27, 4) and res["control_return_rate"] == round(1 / 3, 4)
    assert res["has_control"] and res["lift"] == 0.0 and res["extra_visits"] == 0.0 and res["confident"] is False
    # Spend per head: 360/27 vs 40/3, the same, so the campaign caused nothing extra
    assert res["revenue_caused"] == 0.0

    # Sent and ended: can't be sent again or deleted
    assert (await owner.post(f"/api/campaigns/{c['id']}/send")).status_code == 409
    assert (await owner.delete(f"/api/campaigns/{c['id']}")).status_code == 409
    dup = (await owner.post(f"/api/campaigns/{c['id']}/duplicate")).json()
    assert dup["status"] == "draft" and dup["name"] == "Lunch club offer (copy)"
    assert (await owner.delete(f"/api/campaigns/{dup['id']}")).status_code == 204


async def test_customers_get_at_most_one_campaign_message_every_few_days(make_client):
    owner = await owner_client(make_client)
    await add_customer(owner, days_ago=40, tags=["VIPish"])
    first = await create(owner, "winback")
    assert (await owner.post(f"/api/campaigns/{first['id']}/send")).json()["logged"] == 1
    second = await create(owner, "custom", audience={"tags": ["VIPish"]}, message="News from {business}")
    p = (await owner.post(f"/api/campaigns/{second['id']}/preview")).json()
    assert p["matched"] == 1 and p["eligible"] == 0 and p["cooling_down"] == 1


async def test_quiet_hours_voucher_only_works_in_its_hours(make_client, monkeypatch):
    owner = await owner_client(make_client)
    await add_customer(owner, days_ago=10, ph="+6581110000")
    c = await create(owner, "quiet_hours")
    assert (await owner.post(f"/api/campaigns/{c['id']}/send")).json()["logged"] == 1
    v = (await owner.get("/api/vouchers")).json()[0]
    assert v["valid_times_text"] == "Mon-Thu 14:00-17:00"
    saturday = datetime(2026, 10, 31, 15, 0, tzinfo=SG)
    monkeypatch.setattr(offers, "now", lambda: saturday)
    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 25})
    assert r.status_code == 422 and "only valid Mon-Thu 14:00-17:00" in r.json()["detail"]
    monkeypatch.setattr(offers, "now", lambda: datetime(2026, 10, 27, 15, 0, tzinfo=SG))  # a Tuesday at 3pm
    assert (await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 25})).status_code == 201


async def test_automatic_campaigns_run_daily_within_sending_hours(make_client):
    owner = await owner_client(make_client)
    today = datetime.now(SG).date()
    soon = today + timedelta(days=3)
    await add_customer(owner, birthday=f"1990-{soon.month:02d}-{soon.day:02d}" if (soon.month, soon.day) != (2, 29) else "1990-02-28", name="Bea")
    c = await create(owner, "birthday")
    assert (await owner.post(f"/api/campaigns/{c['id']}/status", json={"status": "active"})).status_code == 200

    def at(hour):
        return datetime(today.year, today.month, today.day, hour, 0, tzinfo=SG)

    async with SessionLocal() as s:
        assert await campaigns.run_automatic(s, at(22)) == 0  # too late in the evening
        ran = await campaigns.run_automatic(s, at(11))
        assert ran >= 1
    detail = (await owner.get(f"/api/campaigns/{c['id']}")).json()
    assert detail["results"]["recipients"] == 1 and detail["last_run_at"]
    msgs = [m for m in (await owner.get("/api/messages")).json() if m["campaign_id"] == c["id"]]
    assert msgs[0]["body"].startswith("Happy birthday from TEST Campaign Cafe, Bea!")
    async with SessionLocal() as s:
        await campaigns.run_automatic(s, at(15))  # once a day: this campaign doesn't run again today
    assert (await owner.get(f"/api/campaigns/{c['id']}")).json()["results"]["recipients"] == 1

    # Paused campaigns don't run; one-off campaigns can't be switched on
    assert (await owner.post(f"/api/campaigns/{c['id']}/status", json={"status": "paused"})).json()["status"] == "paused"
    one_off = await create(owner, "vip")
    assert (await owner.post(f"/api/campaigns/{one_off['id']}/status", json={"status": "active"})).status_code == 422


async def test_email_unsubscribe_link(make_client, outbox):
    owner = await owner_client(make_client)
    email = unique_email("cust")
    cust = await add_customer(owner, consents=("email",), email=email, days_ago=40, name="Eve")
    c = await create(owner, "winback", channel="email")
    assert (await owner.post(f"/api/campaigns/{c['id']}/send")).json()["sent"] == 1
    mail = next(m for m in outbox if m["to"] == email)
    token = mail["text"].split("/unsubscribe/")[1].split()[0]
    anon = await make_client()
    r = await anon.post("/api/public/unsubscribe", json={"token": token})
    assert r.status_code == 200 and r.json()["channel"] == "email"
    detail = (await owner.get(f"/api/customers/{cust['id']}")).json()
    assert detail["consents"]["email"]["status"] == "withdrawn"
    assert (await anon.post("/api/public/unsubscribe", json={"token": token[:-2] + "zz"})).status_code == 404


async def test_whatsapp_stop_withdraws_consent(make_client, monkeypatch):
    import json
    owner = await owner_client(make_client)
    pn = "PN-" + uuid.uuid4().hex[:10]
    await owner.put("/api/capture/settings", json={"whatsapp": {"number": "+6561234567", "keyword": "VOUCHER", "phone_number_id": pn}})
    cust = await add_customer(owner, ph="+6582223333")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    body = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": pn}, "contacts": [],
                                              "messages": [{"from": "6582223333", "type": "text", "text": {"body": "stop"}}]}}]}]}
    r = await (await make_client()).post("/api/webhooks/whatsapp", content=json.dumps(body), headers={"content-type": "application/json"})
    assert r.json() == {"handled": 1}
    detail = (await owner.get(f"/api/customers/{cust['id']}")).json()
    assert detail["consents"]["whatsapp"]["status"] == "withdrawn"


async def test_staff_and_other_businesses_cant_see_campaigns(make_client, outbox):
    owner = await owner_client(make_client)
    c = await create(owner, "vip")
    owner_email = (await owner.get("/api/auth/me")).json()["email"]
    await owner.post("/api/auth/verify-email", json={"token": link_token(outbox, owner_email, "/verify-email")})
    staff_email = unique_email("staff")
    await owner.post("/api/team/invitations", json={"email": staff_email, "role": "staff"})
    staff = await make_client()
    await staff.post("/api/auth/accept-invitation", json={"token": link_token(outbox, staff_email, "/accept-invite"),
                                                          "full_name": "Staff", "password": PASSWORD})
    assert (await staff.get("/api/campaigns")).status_code == 403
    other = await owner_client(make_client, "TEST Other")
    assert (await other.get(f"/api/campaigns/{c['id']}")).status_code == 404
    assert (await other.post(f"/api/campaigns/{c['id']}/send")).status_code == 404
