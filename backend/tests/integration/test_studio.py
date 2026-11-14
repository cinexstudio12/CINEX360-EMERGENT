"""Integration tests: onboarding, modes and guardrails, credits, photo library, content, reviews and the calendar."""
import io
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from PIL import Image

import credits
import image_ai
from db import SessionLocal
from .conftest import PASSWORD, link_token, signup, unique_email

pytestmark = pytest.mark.anyio


async def owner_client(make_client, business="TEST Studio Laksa"):
    owner = await make_client()
    await signup(owner, business=business)
    return owner


def photo(color=(200, 120, 40), size=(1200, 900)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG")
    return out.getvalue()


async def upload(owner, data=None, title="Laksa"):
    r = await owner.post("/api/media", files={"file": ("laksa.jpg", data or photo(), "image/jpeg")}, data={"title": title})
    assert r.status_code == 201, r.text
    return r.json()


# --- Onboarding --------------------------------------------------------------------------------

async def test_onboarding_saves_each_step_and_completes(make_client):
    owner = await owner_client(make_client)
    r = (await owner.get("/api/onboarding")).json()
    assert r["completed"] is False and "cuisine" in r["missing"] and "chinese" in r["options"]["cuisines"]
    await owner.put("/api/onboarding", json={"cuisine_tags": ["chinese", "hawker"], "signature_dishes": ["Laksa", "Chicken rice"], "step": 1})
    r = (await owner.put("/api/onboarding", json={"cuisine_tags": ["chinese", "hawker"], "signature_dishes": ["Laksa"], "audience": ["office_workers"],
                                                  "goals": ["more_regulars", "fill_quiet_times"], "brand_voice": "warm",
                                                  "quiet_times": [{"day": "tue", "period": "afternoon"}], "step": 4})).json()
    assert r["missing"] == [] and r["profile"]["quiet_times"] == [{"day": "tue", "period": "afternoon"}]
    r = (await owner.post("/api/onboarding/complete")).json()
    assert r["completed"] is True
    assert (await owner.put("/api/onboarding", json={"cuisine_tags": ["martian"]})).status_code == 422
    audit = (await owner.get("/api/audit")).json()
    assert audit[0]["action"] == "onboarding.completed"


# --- Modes and guardrails ------------------------------------------------------------------------

async def test_modes_guardrails_and_audit(make_client, outbox):
    owner = await owner_client(make_client)
    a = (await owner.get("/api/autonomy")).json()
    assert a["mode"] == "advisor" and a["max_discount_pct"] == 20 and set(a["actions"]) == {"winback", "positive_review_replies", "festival_posts"}
    body = {"mode": "copilot", "auto": {"winback": True}, "max_discount_pct": 10, "max_discount_amount": 5, "max_messages_per_week": 2}
    r = await owner.put("/api/autonomy", json=body)
    assert r.status_code == 200 and r.json()["auto"] == {"winback": True, "positive_review_replies": False, "festival_posts": False}
    assert (await owner.put("/api/autonomy", json=body | {"auto": {"launch_rockets": True}})).status_code == 422
    log = (await owner.get("/api/audit", params={"action": "settings"})).json()
    assert log[0]["summary"].startswith("Changed modes and guardrails") and log[0]["user"] == "TEST Owner"

    # A 15% win-back is above the 10% limit: refused, and the refusal is recorded
    ph = f"+65 9{uuid.uuid4().int % 9}{uuid.uuid4().int % 1000:03d}111"
    c = (await owner.post("/api/customers", json={"full_name": "Ann", "phone": ph, "consents": ["whatsapp"]})).json()
    at = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    await owner.post(f"/api/customers/{c['id']}/visits", json={"visited_at": at, "amount": 20})
    camp = (await owner.post("/api/campaigns", json={"kind": "winback", "overrides": {}})).json()
    r = await owner.post(f"/api/campaigns/{camp['id']}/send")
    assert r.status_code == 422 and "15% off is above your limit of 10%" in r.json()["detail"]
    assert (await owner.get("/api/audit", params={"action": "guardrail"})).json()[0]["action"] == "guardrail.blocked"
    # Within the discount limit, but over the weekly message limit of 0
    await owner.put("/api/autonomy", json=body | {"max_discount_pct": 20, "max_messages_per_week": 0})
    r = await owner.post(f"/api/campaigns/{camp['id']}/send")
    assert r.status_code == 422 and "weekly limit is 0" in r.json()["detail"]
    await owner.put("/api/autonomy", json=body | {"max_discount_pct": 20})
    r = await owner.post(f"/api/campaigns/{camp['id']}/send")
    assert r.status_code == 200 and r.json()["logged"] == 1
    assert (await owner.get("/api/audit", params={"action": "campaign.sent"})).json()[0]["summary"].startswith("Win back")

    # Only the owner changes guardrails
    owner_email = (await owner.get("/api/auth/me")).json()["email"]
    await owner.post("/api/auth/verify-email", json={"token": link_token(outbox, owner_email, "/verify-email")})
    mgr_email = unique_email("mgr")
    await owner.post("/api/team/invitations", json={"email": mgr_email, "role": "manager"})
    mgr = await make_client()
    await mgr.post("/api/auth/accept-invitation", json={"token": link_token(outbox, mgr_email, "/accept-invite"), "full_name": "Mgr", "password": PASSWORD})
    assert (await mgr.get("/api/autonomy")).status_code == 200
    assert (await mgr.put("/api/autonomy", json=body)).status_code == 403


# --- Credits -------------------------------------------------------------------------------------

async def test_credits_allowance_grants_and_holds(make_client, monkeypatch):
    owner = await owner_client(make_client)
    me = (await owner.get("/api/auth/me")).json()
    r = (await owner.get("/api/credits")).json()
    assert r["balance"] == 20 and r["entries"][0]["kind"] == "allowance" and r["monthly_allowance"] == 20
    assert (await owner.get("/api/credits")).json()["balance"] == 20  # once a month

    assert (await owner.post("/api/credits/grant", json={"business_id": me["business"]["id"], "amount": 50, "note": "x"})).status_code == 403
    monkeypatch.setenv("ADMIN_EMAILS", me["email"])
    r = await owner.post("/api/credits/grant", json={"business_id": me["business"]["id"], "amount": 50, "note": "Pilot credits"})
    assert r.json()["balance"] == 70

    bid = uuid.UUID(me["business"]["id"])
    async with SessionLocal() as s:
        held = await credits.spend(s, bid, "image.generate")
        assert held.delta == -3 and held.balance_after == 67
        await credits.refund(s, held, "failed")
        assert await credits.spend(s, bid, "content.draft") is None  # free
        await s.commit()
        assert await credits.balance(s, bid) == 70
        await credits._add(s, bid, "adjustment", -68)
        with pytest.raises(credits.InsufficientCredits, match="needs 3 credits; you have 2"):
            await credits.spend(s, bid, "image.generate")
        await s.commit()
    kinds = [e["kind"] for e in (await owner.get("/api/credits")).json()["entries"]]
    assert kinds[:4] == ["adjustment", "refund", "use", "grant"]


# --- Photo library -------------------------------------------------------------------------------

async def test_photo_upload_quick_fix_and_public_link(make_client):
    owner = await owner_client(make_client)
    a = await upload(owner)
    assert a["kind"] == "upload" and a["ai_generated"] is False and a["url"].startswith("/api/media/f/")
    anon = await make_client()
    r = await anon.get(a["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    fixed = (await owner.post(f"/api/media/{a['id']}/quick-fix", json={"aspect": "portrait"})).json()
    assert fixed["kind"] == "quick_fix" and fixed["parent_id"] == a["id"] and (fixed["width"], fixed["height"]) == (1080, 1350)
    lib = (await owner.get("/api/media")).json()
    assert [x["id"] for x in lib["items"]] == [fixed["id"], a["id"]] and lib["ai_images"] is False
    bad = await owner.post("/api/media", files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 422
    other = await owner_client(make_client, "TEST Other")
    assert (await other.post(f"/api/media/{a['id']}/quick-fix", json={})).status_code == 404
    assert (await owner.delete(f"/api/media/{a['id']}")).status_code == 204
    assert (await anon.get(a["url"])).status_code == 404


async def test_ai_enhance_and_generate_use_credits(make_client, monkeypatch):
    owner = await owner_client(make_client)
    a = await upload(owner)
    assert (await owner.post(f"/api/media/{a['id']}/enhance", json={})).status_code == 503  # no image service: nothing charged
    assert (await owner.get("/api/credits")).json()["balance"] == 20

    calls = []
    monkeypatch.setattr(image_ai, "available", lambda: True)

    async def fake_enhance(png, aspect="square"):
        calls.append(("enhance", aspect))
        return photo((230, 150, 60))

    async def fake_generate(prompt, aspect="square"):
        calls.append(("generate", prompt))
        return photo((90, 60, 30), (1024, 1024))

    monkeypatch.setattr(image_ai, "enhance", fake_enhance)
    monkeypatch.setattr(image_ai, "generate", fake_generate)
    e = (await owner.post(f"/api/media/{a['id']}/enhance", json={"aspect": "portrait"})).json()
    assert e["kind"] == "enhanced" and e["ai_generated"] is True and e["parent_id"] == a["id"]
    g = await owner.post("/api/media/generate", json={"description": "Festive Deepavali sweets on a brass plate", "style": "festive"})
    assert g.status_code == 201 and g.json()["ai_generated"] is True and "brass plate" in calls[-1][1]
    assert (await owner.get("/api/credits")).json()["balance"] == 16  # 20 - 1 - 3

    async def failing(prompt, aspect="square"):
        raise image_ai.ImageAIError("The image service is busy", 429)
    monkeypatch.setattr(image_ai, "generate", failing)
    r = await owner.post("/api/media/generate", json={"description": "A bowl of laksa"})
    assert r.status_code == 429 and (await owner.get("/api/credits")).json()["balance"] == 16  # refunded
    entries = (await owner.get("/api/credits")).json()["entries"]
    assert entries[0]["kind"] == "refund" and entries[1]["kind"] == "use"
    assert [x["action"] for x in (await owner.get("/api/audit", params={"action": "media"})).json()] == ["media.generated", "media.enhanced"]


# --- Content --------------------------------------------------------------------------------------

async def test_content_draft_edit_approve_and_post(make_client):
    owner = await owner_client(make_client)
    await owner.put("/api/onboarding", json={"signature_dishes": ["Laksa"]})
    a = await upload(owner)
    r = await owner.post("/api/content/drafts", json={"occasion": "deepavali-2026", "count": 3, "media_ids": [a["id"]]})
    assert r.status_code == 201
    drafts = r.json()["items"]
    assert len(drafts) == 3 and all(d["source"] == "template" and "Deepavali" in d["caption"] for d in drafts)
    assert drafts[0]["media"][0]["id"] == a["id"] and drafts[0]["full_text"].endswith("#Deepavali")
    p = drafts[0]
    r = await owner.put(f"/api/content/{p['id']}", json={"caption": "Happy Deepavali from us!", "hashtags": ["#Deepavali", "SG Food"],
                                                        "media_ids": [a["id"]]})
    assert r.json()["hashtags"] == ["Deepavali", "SGFood"]
    r = (await owner.post(f"/api/content/{p['id']}/approve", json={})).json()
    assert r["status"] == "approved"  # Instagram not connected: the owner posts it
    r = (await owner.post(f"/api/content/{p['id']}/mark-posted")).json()
    assert r["status"] == "published" and r["published_via"] == "manual"
    assert (await owner.put(f"/api/content/{p['id']}", json={"caption": "x"})).status_code == 409
    assert (await owner.post(f"/api/content/{drafts[1]['id']}/skip")).json()["status"] == "skipped"
    assert (await owner.post(f"/api/content/{drafts[2]['id']}/mark-posted")).status_code == 409  # not approved
    listed = (await owner.get("/api/content")).json()
    assert {x["id"] for x in listed["items"]} == {p["id"], drafts[2]["id"]} and listed["instagram_connected"] is False
    assert (await owner.post("/api/content/drafts", json={"occasion": "no-such-day"})).status_code == 422
    assert (await owner.post("/api/content/drafts", json={"media_ids": [str(uuid.uuid4())]})).status_code == 422


# --- Reviews --------------------------------------------------------------------------------------

async def test_review_reply_workflow(make_client):
    owner = await owner_client(make_client)
    r = await owner.post("/api/reviews", json={"author": "Mei Ling", "rating": 2, "text": "Food was cold"})
    assert r.status_code == 201
    rv = r.json()
    assert rv["reply_status"] == "draft" and rv["reply_source"] == "template" and rv["reply_text"].startswith("Hi Mei")
    assert (await owner.post(f"/api/reviews/{rv['id']}/mark-posted")).status_code == 409  # not approved yet
    r = (await owner.put(f"/api/reviews/{rv['id']}/reply", json={"text": "Sorry Mei, please message us."})).json()
    assert r["reply_source"] == "owner"
    assert (await owner.post(f"/api/reviews/{rv['id']}/approve")).json()["reply_status"] == "approved"
    assert (await owner.post(f"/api/reviews/{rv['id']}/mark-posted")).json()["reply_status"] == "posted"
    assert (await owner.post(f"/api/reviews/{rv['id']}/draft")).status_code == 409
    await owner.post("/api/reviews", json={"rating": 5, "text": "Great"})
    listing = (await owner.get("/api/reviews")).json()
    assert listing["summary"] == {"count": 2, "average": 3.5, "replied": 1} and listing["google_connected"] is False
    assert len((await owner.get("/api/reviews", params={"status": "unanswered"})).json()["items"]) == 1
    assert (await owner.post("/api/reviews", json={"rating": 6})).status_code == 422


# --- Calendar --------------------------------------------------------------------------------------

async def test_calendar_combines_festivals_events_quiet_days_and_posts(make_client):
    owner = await owner_client(make_client)
    await owner.put("/api/onboarding", json={"cuisine_tags": ["japanese"], "quiet_times": [{"day": "mon", "period": "lunch"}]})
    r = await owner.post("/api/calendar/events", json={"event_date": "2026-11-14", "title": "Pasar malam outside", "kind": "event"})
    assert r.status_code == 201
    event_id = r.json()["id"]
    cal = (await owner.get("/api/calendar", params={"start": "2026-11-01", "days": 30})).json()
    by = {}
    for x in cal["items"]:
        by.setdefault(x["type"], []).append(x)
    deepavali = next(x for x in by["public_holiday"] if x["key"] == "deepavali-2026")
    assert deepavali["relevant"] is True and deepavali["promote_from"] == "2026-10-25"
    assert [x["title"] for x in by["event"]] == ["Pasar malam outside"]
    assert {date.fromisoformat(x["date"]).weekday() for x in by["quiet"]} == {0} and "Monday lunch is quiet" in by["quiet"][0]["reason"]
    raya = (await owner.get("/api/calendar", params={"start": "2027-03-01", "days": 30})).json()["items"]
    assert next(x for x in raya if x["key"] == "hari-raya-puasa-2027")["relevant"] is False  # not relevant to a Japanese restaurant
    bad = await owner.post("/api/calendar/events", json={"event_date": "2026-11-14", "end_date": "2026-11-10", "title": "x"})
    assert bad.status_code == 422
    assert (await owner.delete(f"/api/calendar/events/{event_id}")).status_code == 204
