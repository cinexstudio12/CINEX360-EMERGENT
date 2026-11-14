"""Integration tests: Growth Score, Today's actions (approve / skip / Co-pilot), notifications and the morning digest."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

import today
from db import SessionLocal
import models
from .conftest import signup

pytestmark = pytest.mark.anyio
SG = timezone(timedelta(hours=8))
DAY = date(2026, 11, 1)  # a week before Deepavali (8 Nov 2026)


def phone(n: int) -> str:
    return f"+65 9{uuid.uuid4().int % 9}{uuid.uuid4().int % 100:02d}{n:04d}"


async def owner_client(make_client, business="TEST Today Kopitiam"):
    owner = await make_client()
    me = await signup(owner, business=business)
    return owner, (await owner.get("/api/auth/me")).json()


async def lapsed(owner, n, days_ago=40, consent=True):
    for i in range(n):
        c = (await owner.post("/api/customers", json={"full_name": f"Lapsed {i}", "phone": phone(i),
                                                      "consents": ["whatsapp"] if consent else []})).json()
        at = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
        assert (await owner.post(f"/api/customers/{c['id']}/visits", json={"visited_at": at, "amount": 25})).status_code == 201


async def generate(bid, day=DAY):
    async with SessionLocal() as s:
        b = await s.get(models.Business, uuid.UUID(bid))
        rows = await today.generate(s, b, day)
        await s.commit()
        return [(a.kind, a.status) for a in rows]


async def profile(owner, **extra):
    await owner.put("/api/onboarding", json={"cuisine_tags": ["indian"], "signature_dishes": ["Thosai"], "audience": ["families"],
                                             "goals": ["more_regulars"], "brand_voice": "warm", **extra})
    await owner.post("/api/onboarding/complete")


async def test_growth_score_needs_data_then_explains_itself(make_client):
    owner, me = await owner_client(make_client)
    g = (await owner.get("/api/growth")).json()
    assert g["score"] is None and g["confidence"] < 0.3
    parts = {p["key"]: p for p in g["parts"]}
    assert parts["reputation"]["status"] == "not_connected" and parts["presence"]["action"]["module"] == "content"

    await lapsed(owner, 6)          # drifting away, can be messaged
    for i in range(6):              # regulars with two visits
        c = (await owner.post("/api/customers", json={"phone": phone(100 + i), "consents": ["sms"]})).json()
        for d in (3, 10):
            at = (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()
            await owner.post(f"/api/customers/{c['id']}/visits", json={"visited_at": at, "amount": 30})
    await owner.post("/api/reviews", json={"rating": 4, "text": "Nice"})
    g = (await owner.get("/api/growth")).json()
    parts = {p["key"]: p for p in g["parts"]}
    assert g["score"] is not None and g["confidence"] >= 0.6
    assert parts["repeat"]["score"] is not None and "came back" in parts["repeat"]["evidence"][0]
    assert parts["reengage"]["evidence"][1] == "Win-back is off" and parts["reengage"]["action"]["kind"] == "winback"
    assert parts["reputation"]["score"] is not None and parts["capture"]["evidence"][0].startswith("12 new customers")
    assert g["history"][-1]["score"] == g["score"]


async def test_today_suggests_profile_festival_and_winback(make_client):
    owner, me = await owner_client(make_client)
    await lapsed(owner, 4)
    kinds = await generate(me["business"]["id"])
    # Profile first; Deepavali is for everyone, so it's suggested before the cuisine is known; then win-back
    assert [k for k, _ in kinds] == ["navigate", "festival_post", "winback"]
    # With the profile done, the profile action goes and the next suggestion takes its place
    await profile(owner)
    async with SessionLocal() as s:
        await s.execute(models.TodayAction.__table__.delete().where(models.TodayAction.business_id == uuid.UUID(me["business"]["id"])))
        await s.commit()
    kinds = await generate(me["business"]["id"])
    # Deepavali already has a draft post from the first round, so it isn't suggested twice; a weekly post takes its slot
    assert [k for k, _ in kinds] == ["winback", "content_post", "navigate"]


async def test_approving_actions_does_the_work(make_client, monkeypatch):
    owner, me = await owner_client(make_client)
    await profile(owner)
    await lapsed(owner, 4)
    await owner.post("/api/reviews", json={"author": "Raj", "rating": 1, "text": "Waited 40 minutes"})
    monkeypatch.setattr(today, "today_sg", lambda: DAY)
    items = (await owner.get("/api/today")).json()["items"]
    by = {a["kind"]: a for a in items}
    assert set(by) == {"review_reply", "festival_post", "winback"}  # the 1-star review comes first
    assert items[0]["kind"] == "review_reply" and by["review_reply"]["payload"]["preview"].startswith("Hi Raj, we're sorry")
    assert "Deepavali" in by["festival_post"]["payload"]["preview"]

    r = await owner.post(f"/api/today/{by['review_reply']['id']}/approve")
    assert r.status_code == 200 and r.json()["result"]["status"] == "approved"
    r = (await owner.post(f"/api/today/{by['festival_post']['id']}/approve")).json()
    assert r["status"] == "approved" and r["result"]["status"] == "approved"
    post = (await owner.get("/api/content", params={"status": "approved"})).json()["items"]
    assert post[0]["occasion"] == "deepavali-2026"

    # Win-back blocked by a stricter guardrail, then sent once it's within limits
    await owner.put("/api/autonomy", json={"mode": "advisor", "max_discount_pct": 10, "max_discount_amount": 10, "max_messages_per_week": 300})
    r = await owner.post(f"/api/today/{by['winback']['id']}/approve")
    assert r.status_code == 422 and "above your limit" in r.json()["detail"]
    await owner.put("/api/autonomy", json={"mode": "advisor", "max_discount_pct": 20, "max_discount_amount": 10, "max_messages_per_week": 300})
    r = (await owner.post(f"/api/today/{by['winback']['id']}/approve")).json()
    assert r["status"] == "approved" and r["result"]["logged"] == 4
    camps = (await owner.get("/api/campaigns")).json()
    assert camps[0]["kind"] == "winback" and camps[0]["status"] == "active"
    assert (await owner.post(f"/api/today/{by['winback']['id']}/approve")).status_code == 409
    log = [e["action"] for e in (await owner.get("/api/audit")).json()]
    assert {"today.approved", "campaign.sent", "guardrail.blocked", "content.approved", "review.reply_approved"} <= set(log)


async def test_skip_fills_the_slot_and_isnt_suggested_again(make_client, monkeypatch):
    owner, me = await owner_client(make_client)
    await profile(owner)
    await lapsed(owner, 4)
    monkeypatch.setattr(today, "today_sg", lambda: DAY)
    items = (await owner.get("/api/today")).json()["items"]
    fest = next(a for a in items if a["kind"] == "festival_post")
    r = await owner.post(f"/api/today/{fest['id']}/skip", json={"reason": "Closed that week"})
    assert r.json()["status"] == "skipped"
    items = (await owner.get("/api/today")).json()["items"]
    assert len([a for a in items if a["status"] == "pending"]) == 3  # the free slot was filled
    assert (await owner.get("/api/content", params={"status": "skipped"})).json()["items"][0]["id"] == fest["payload"]["post_id"]
    # Tomorrow it isn't suggested again
    kinds = await generate(me["business"]["id"], DAY + timedelta(days=1))
    assert "festival_post" not in [k for k, _ in kinds]


async def test_copilot_runs_switched_on_actions(make_client):
    owner, me = await owner_client(make_client)
    await profile(owner)
    await lapsed(owner, 4)
    await owner.put("/api/autonomy", json={"mode": "copilot", "auto": {"winback": True, "festival_posts": False},
                                           "max_discount_pct": 20, "max_discount_amount": 10, "max_messages_per_week": 300})
    kinds = dict(await generate(me["business"]["id"]))
    assert kinds["winback"] == "done" and kinds["festival_post"] == "pending"
    log = (await owner.get("/api/audit", params={"action": "campaign.sent"})).json()
    assert log[0]["actor"] == "ai"


async def test_notifications_and_morning_digest(make_client, outbox):
    owner, me = await owner_client(make_client)
    await lapsed(owner, 4)
    async with SessionLocal() as s:
        eight = datetime(2026, 11, 2, 8, 0, tzinfo=SG)
        assert await today.prepare_all(s, eight.replace(hour=6), [uuid.UUID(me["business"]["id"])]) == 0  # before 7am
        assert await today.prepare_all(s, eight, [uuid.UUID(me["business"]["id"])]) == 1
        assert await today.prepare_all(s, eight.replace(hour=11), [uuid.UUID(me["business"]["id"])]) == 0  # once a day
    mail = next(m for m in outbox if m["to"] == me["email"] and "today's actions" in m["subject"])
    assert "Win back 4 customers" in mail["text"]
    n = (await owner.get("/api/notifications")).json()
    assert n["unread"] == 1 and n["items"][0]["kind"] == "today.ready" and n["items"][0]["link"] == {"module": "today"}
    assert (await owner.post("/api/notifications/read", json={})).json()["marked"] == 1
    assert (await owner.get("/api/notifications")).json()["unread"] == 0


async def test_finishing_onboarding_rewrites_todays_drafts(make_client, monkeypatch):
    owner, me = await owner_client(make_client)
    monkeypatch.setattr(today, "today_sg", lambda: DAY)
    import onboarding
    from capture import SG as _SG
    items = (await owner.get("/api/today")).json()["items"]
    fest = next(a for a in items if a["kind"] == "festival_post")
    assert "our favourites" in fest["payload"]["preview"]  # written before the profile existed
    # The rewrite looks at today's actions in Singapore time; pin "now" to the same day as DAY
    monkeypatch.setattr(onboarding, "now", lambda: datetime(2026, 11, 1, 12, tzinfo=_SG))
    await profile(owner)
    fest = next(a for a in (await owner.get("/api/today")).json()["items"] if a["kind"] == "festival_post")
    assert "Thosai" in fest["payload"]["preview"]
    post = next(p for p in (await owner.get("/api/content")).json()["items"] if p["id"] == fest["payload"]["post_id"])
    assert "Thosai" in post["caption"]
