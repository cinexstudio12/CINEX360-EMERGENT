"""Today (F9): up to three suggested actions a day, each with its reasons, that the owner approves, edits or skips.

Suggestions come from what Cinex360 knows: the calendar (festivals, quiet days), customers drifting away,
unanswered reviews, posting gaps, the profile and capture numbers. Approving does the work (approves the
post or reply, sends the campaign), always within the guardrails. In Co-pilot mode, the kinds of action the
owner switched on are approved automatically and shown as done."""
import uuid
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
import autonomy
import campaigns
import content
from capture import SG
from db import get_session
import market
import models
from onboarding import is_complete, missing, profile_of
from plan_calendar import quiet_weekdays
import reviews

router = APIRouter(tags=["today"])
manager_only = require_role("owner", "manager")

PER_DAY = 3
SKIP_QUIET_DAYS = 7
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def today_sg() -> date:
    return now().astimezone(SG).date()


async def _recently_decided(session, bid, key: str, days: int) -> bool:
    t = models.TodayAction
    return bool(await session.scalar(select(t.id).where(t.business_id == bid, t.key == key, t.status != "pending",
                                                        t.day >= today_sg() - timedelta(days=days)).limit(1)))


async def _ever_done(session, bid, key: str) -> bool:
    t = models.TodayAction
    return bool(await session.scalar(select(t.id).where(t.business_id == bid, t.key == key, t.status.in_(("approved", "done"))).limit(1)))


async def candidates(session, b: models.Business, day: date) -> list[dict]:
    """Every suggestion that applies today, before picking the top three. Nothing is created here."""
    out = []
    bid = b.id
    profile = profile_of(b)

    if not is_complete(b):
        out.append({"key": "onboarding", "kind": "navigate", "priority": 100, "title": "Finish your 5-minute profile",
                    "reason": "Suggestions and drafts are much better once Cinex360 knows your restaurant.",
                    "evidence": [f"Missing: {', '.join(missing(profile)) or 'final confirmation'}"], "payload": {"module": "onboarding"}})

    # Festivals inside their promotion window that matter to this restaurant and don't have a post yet
    for o in market.occasions(day, day + timedelta(days=45)):
        if not market.relevant(o, profile.get("cuisine_tags")) or day < o["date"] - timedelta(days=o["lead_days"]):
            continue
        key = f"festival:{o['key']}"
        has_post = await session.scalar(select(models.ContentPost.id).where(models.ContentPost.business_id == bid,
                                                                            models.ContentPost.occasion == o["key"],
                                                                            models.ContentPost.status != "skipped").limit(1))
        if has_post or await _ever_done(session, bid, key) or await _recently_decided(session, bid, key, SKIP_QUIET_DAYS):
            continue
        days_left = (o["date"] - day).days
        out.append({"key": key, "kind": "festival_post", "priority": 80 + max(0, 15 - days_left), "auto": "festival_posts",
                    "title": f"Post for {o['name']} ({o['date']:%a %d %b})",
                    "reason": f"{o['name']} is in {days_left} day{'s' if days_left != 1 else ''}. {o['idea']}.",
                    "evidence": [f"Most restaurants start promoting about {o['lead_days']} days before"], "payload": {"occasion": o["key"]}})
        break  # one festival at a time

    # Customers drifting away who agreed to WhatsApp, with no win-back running
    has_winback = await session.scalar(select(models.Campaign.id).where(models.Campaign.business_id == bid, models.Campaign.kind == "winback",
                                                                       models.Campaign.status == "active").limit(1))
    if not has_winback and not await _recently_decided(session, bid, "winback", SKIP_QUIET_DAYS):
        t = campaigns.TEMPLATES["winback"]
        aud = await campaigns.build_audience(session, bid, t["audience"], t["channel"])
        if len(aud["eligible"]) >= 3:
            out.append({"key": "winback", "kind": "winback", "priority": 70, "auto": "winback",
                        "title": f"Win back {len(aud['eligible'])} customers you haven't seen in a month",
                        "reason": "They agreed to WhatsApp messages but haven't visited for 30+ days. The win-back offer runs daily from now on.",
                        "evidence": [f"{aud['matched']} customers haven't visited in 30-180 days", f"{len(aud['eligible'])} can be messaged",
                                     f"Offer: {t['offer']['title']}"], "payload": {"template": "winback"}})

    # The oldest unanswered review (negative ones first)
    rv = models.Review
    review = await session.scalar(select(rv).where(rv.business_id == bid, rv.reply_status.in_(("none", "draft")))
                                  .order_by(rv.rating, rv.reviewed_at).limit(1))
    if review:
        key = f"review:{review.id}"
        if not await _recently_decided(session, bid, key, SKIP_QUIET_DAYS):
            out.append({"key": key, "kind": "review_reply", "priority": 90 if review.rating <= 2 else 65,
                        "auto": "positive_review_replies" if review.rating >= 4 else None,
                        "title": f"Reply to {review.author or 'a customer'}'s {review.rating}-star review",
                        "reason": "Replying quickly, especially to unhappy customers, shows you care and helps your rating.",
                        "evidence": [f"\"{(review.text or '')[:120]}\""] if review.text else [], "payload": {"review_id": str(review.id)}})

    # Tomorrow is a quiet day
    tomorrow = day + timedelta(days=1)
    quiet = await quiet_weekdays(session, b, day)
    key = f"quiet:{tomorrow.isoformat()}"
    if tomorrow.weekday() in quiet and not await _recently_decided(session, bid, key, SKIP_QUIET_DAYS):
        recent = await session.scalar(select(models.Campaign.id).where(models.Campaign.business_id == bid, models.Campaign.kind == "quiet_hours",
                                                                      models.Campaign.last_run_at >= now() - timedelta(days=14)).limit(1))
        t = campaigns.TEMPLATES["quiet_hours"]
        aud = await campaigns.build_audience(session, bid, t["audience"], t["channel"])
        if not recent and len(aud["eligible"]) >= 3:
            out.append({"key": key, "kind": "quiet_offer", "priority": 60,
                        "title": f"Fill tomorrow ({DAY_NAMES[tomorrow.weekday()]}) with an afternoon offer",
                        "reason": quiet[tomorrow.weekday()] + ".",
                        "evidence": [f"{len(aud['eligible'])} recent customers can be messaged",
                                     f"Offer: {t['offer']['title']} ({DAY_NAMES[tomorrow.weekday()]}s, 2-5pm)"],
                        "payload": {"template": "quiet_hours", "weekday": tomorrow.weekday()}})

    # Nothing posted for a week
    week = f"cadence:{day.isocalendar().year}-{day.isocalendar().week}"
    cp = models.ContentPost
    recent_post = await session.scalar(select(cp.id).where(cp.business_id == bid, cp.status.in_(("approved", "scheduled", "published")),
                                                           cp.approved_at >= now() - timedelta(days=7)).limit(1))
    if not recent_post and not await _recently_decided(session, bid, week, SKIP_QUIET_DAYS) and not await _ever_done(session, bid, week):
        dish = (profile.get("signature_dishes") or [None])[0]
        out.append({"key": week, "kind": "content_post", "priority": 50,
                    "title": f"Post about {dish}" if dish else "Post something this week",
                    "reason": "Nothing has been posted in the last 7 days. Regular posts keep you in your followers' feeds.",
                    "evidence": ["Aim for about 3 posts a week"], "payload": {"idea": f"Our signature {dish}" if dish else None}})

    # Few new customers
    new14 = await session.scalar(select(func.count()).where(models.Customer.business_id == bid,
                                                            models.Customer.created_at >= now() - timedelta(days=14)))
    if new14 < 5 and not await _recently_decided(session, bid, "capture", 14):
        out.append({"key": "capture", "kind": "navigate", "priority": 40, "title": "Put sign-up QR cards on your tables",
                    "reason": "Diners scan for a welcome offer, and you get their number and consent to bring them back.",
                    "evidence": [f"{new14} new customers in the last 14 days"], "payload": {"module": "diners", "tab": "capture"}})
    return out


async def prepare(session, b: models.Business, c: dict) -> dict:
    """Create the draft an action needs (post or reply), so the owner sees what they're approving."""
    payload = dict(c["payload"])
    if c["kind"] in ("festival_post", "content_post"):
        posts = await content.draft_posts(session, b, occasion_key=payload.get("occasion"), idea=payload.get("idea"), count=1)
        await session.flush()
        payload["post_id"] = str(posts[0].id)
        payload["preview"] = posts[0].caption
    elif c["kind"] == "review_reply":
        r = await session.get(models.Review, uuid.UUID(payload["review_id"]))
        if not r.reply_text:
            await reviews.draft_reply(session, b, r)
        payload["preview"] = r.reply_text
    return payload


async def execute(session, b: models.Business, a: models.TodayAction, *, user=None, actor=None) -> dict:
    """Do what the action proposes. Raises HTTPException on guardrail problems."""
    p = a.payload
    if a.kind == "navigate":
        return {"module": p.get("module"), "tab": p.get("tab")}
    if a.kind in ("festival_post", "content_post"):
        post = await session.get(models.ContentPost, uuid.UUID(p["post_id"]))
        await content.approve_post(session, b, post, user=user, actor=actor)
        return {"post_id": p["post_id"], "status": post.status}
    if a.kind == "review_reply":
        r = await session.get(models.Review, uuid.UUID(p["review_id"]))
        await reviews.approve_reply(session, b, r, user=user, actor=actor)
        return {"review_id": p["review_id"], "status": r.reply_status}
    if a.kind in ("winback", "quiet_offer"):
        t = campaigns._template(p["template"])
        if a.kind == "quiet_offer":
            t["offer"] = {**t["offer"], "valid_days": [p["weekday"]]}
            t["name"] = f"{DAY_NAMES[p['weekday']]} afternoon offer"
        data = campaigns.CampaignIn.model_validate({k: v for k, v in t.items() if k in campaigns.CampaignIn.model_fields})
        camp = models.Campaign(id=uuid.uuid4(), business_id=b.id, kind=p["template"], status="draft", created_by_user_id=user.id if user else None)
        campaigns._apply(camp, data)
        session.add(camp)
        await session.flush()
        try:
            counts = await campaigns.guarded_send(session, b, camp, user=user, actor=actor)
        except campaigns.GuardrailBlocked as e:
            raise HTTPException(status_code=422, detail="Blocked by your guardrails: " + "; ".join(e.problems))
        return {"campaign_id": str(camp.id), **counts}
    raise HTTPException(status_code=422, detail="Unknown action")


async def _sync(session, rows: list[models.TodayAction]) -> None:
    """Mark actions done when the owner finished them elsewhere (e.g. approved the post in Content)."""
    for a in rows:
        if a.status != "pending":
            continue
        if a.kind in ("festival_post", "content_post") and a.payload.get("post_id"):
            post = await session.get(models.ContentPost, uuid.UUID(a.payload["post_id"]))
            if post is None or post.status == "skipped":
                a.status, a.decided_at = "skipped", now()
            elif post.status != "draft":
                a.status, a.decided_at = "done", now()
        elif a.kind == "review_reply":
            r = await session.get(models.Review, uuid.UUID(a.payload["review_id"]))
            if r is None:
                a.status, a.decided_at = "skipped", now()
            elif r.reply_status in ("approved", "posted"):
                a.status, a.decided_at = "done", now()


async def generate(session, b: models.Business, day: Optional[date] = None) -> list[models.TodayAction]:
    """Fill today's list up to three actions (keeps the ones already there). Caller commits."""
    day = day or today_sg()
    t = models.TodayAction
    existing = (await session.scalars(select(t).where(t.business_id == b.id, t.day == day))).all()
    have = {a.key for a in existing}
    room = PER_DAY - len([a for a in existing if a.status != "skipped"])  # a skipped action frees its slot
    added = []
    for c in sorted(await candidates(session, b, day), key=lambda c: -c["priority"]):
        if room <= 0:
            break
        if c["key"] in have:
            continue
        a = models.TodayAction(id=uuid.uuid4(), business_id=b.id, day=day, key=c["key"], kind=c["kind"], title=c["title"][:200],
                               reason=c["reason"], evidence=c["evidence"], payload=await prepare(session, b, c), priority=c["priority"])
        session.add(a)
        await session.flush()
        added.append(a)
        room -= 1
        if c.get("auto") and autonomy.can_auto(b, c["auto"]):
            try:
                a.result = await execute(session, b, a, actor="ai")
                a.status, a.decided_at = "done", now()
            except HTTPException as e:
                a.result = {"error": e.detail}
    if added:
        await autonomy.notify(session, b.id, "today.ready", f"{len(added)} new action{'s' if len(added) != 1 else ''} for today",
                              "; ".join(a.title for a in added), module="today", dedupe_key=f"today:{day.isoformat()}")
    return existing + added


def action_out(a: models.TodayAction) -> dict:
    return {"id": a.id, "day": a.day, "kind": a.kind, "title": a.title, "reason": a.reason, "evidence": a.evidence, "payload": a.payload,
            "priority": a.priority, "status": a.status, "result": a.result, "decided_at": a.decided_at}


# --- Routes ---------------------------------------------------------------------------------

@router.get("/today")
async def get_today(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    rows = await generate(session, b)
    await _sync(session, rows)
    await session.commit()
    rows = sorted(rows, key=lambda a: (a.status != "pending", -a.priority))
    return {"day": today_sg(), "mode": autonomy.settings_of(b)["mode"], "items": [action_out(a) for a in rows]}


async def _action(session, user, action_id) -> models.TodayAction:
    a = await session.get(models.TodayAction, action_id)
    if a is None or a.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Action not found")
    if a.status != "pending":
        raise HTTPException(status_code=409, detail=f"This action is already {a.status}")
    return a


@router.post("/today/{action_id}/approve")
async def approve(action_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    a = await _action(session, user, action_id)
    b = await session.get(models.Business, user.business_id)
    try:
        result = await execute(session, b, a, user=user)
    except HTTPException:
        await session.commit()  # keep any guardrail record
        raise
    a.status, a.result, a.decided_at, a.decided_by_user_id = "approved", result, now(), user.id
    await autonomy.audit(session, b.id, "today.approved", f"Approved: {a.title}", user=user, target_type="today", target_id=a.id)
    await session.commit()
    return action_out(a)


class SkipIn(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=300)


@router.post("/today/{action_id}/skip")
async def skip(action_id: uuid.UUID, payload: SkipIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    a = await _action(session, user, action_id)
    a.status, a.decided_at, a.decided_by_user_id = "skipped", now(), user.id
    a.result = {"reason": payload.reason} if payload.reason else None
    if a.payload.get("post_id"):
        post = await session.get(models.ContentPost, uuid.UUID(a.payload["post_id"]))
        if post and post.status == "draft":
            post.status = "skipped"
    await autonomy.audit(session, user.business_id, "today.skipped", f"Skipped: {a.title}", user=user, target_type="today", target_id=a.id,
                         details={"reason": payload.reason} if payload.reason else None)
    # Fill the free slot with the next suggestion
    b = await session.get(models.Business, user.business_id)
    await generate(session, b)
    await session.commit()
    return action_out(a)


# --- Daily job: prepare Today and email the digest --------------------------------------------

async def prepare_all(session, at=None, business_ids: Optional[list] = None) -> int:
    """From 7am Singapore time: prepare each business's actions and email owners and managers a short digest."""
    import emailer
    local = (at or now()).astimezone(SG)
    if local.hour < 7:
        return 0
    q = select(models.Business)
    if business_ids is not None:
        q = q.where(models.Business.id.in_(business_ids))
    sent = 0
    for b in (await session.scalars(q)).all():
        cfg = autonomy.settings_of(b)
        day = local.date().isoformat()
        if (b.settings or {}).get("today_digest_date") == day:
            continue
        try:
            rows = await generate(session, b, local.date())
            pending = [a for a in rows if a.status == "pending"]
            if pending and cfg["email_digest"]:
                to = (await session.scalars(select(models.User.email).where(models.User.business_id == b.id,
                                                                            models.User.role.in_(("owner", "manager"))))).all()
                lines = [f"Good morning! {len(pending)} thing{'s' if len(pending) != 1 else ''} for {b.name} today:", ""]
                lines += [f"  - {a.title}" for a in pending]
                lines += ["", f"Approve, edit or skip them here: {emailer.link('/?m=today')}"]
                for addr in to:
                    await emailer.send(addr, f"{b.name}: today's actions", "\n".join(lines) + emailer.SIGNATURE)
                sent += 1
            b.settings = {**(b.settings or {}), "today_digest_date": day}
            await session.commit()
        except Exception:
            await session.rollback()
            import logging
            logging.getLogger(__name__).exception("Today prep failed for %s", b.id)
    return sent
