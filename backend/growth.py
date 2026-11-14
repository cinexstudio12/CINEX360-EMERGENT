"""Growth Score (F8): one number from 0 to 100, built from parts that each show their evidence.

Each part scores 0-100 from the restaurant's own data, or is left out when there isn't enough data
(or the channel isn't connected yet). The score is the weighted average of the parts that have data;
confidence is the share of the total weight that had data. Below 30% confidence there's no score yet.
Every part names the next step that would raise it, and those steps feed Today.

Parts and weights:
  capture (20)    new customers with contact details in 30 days, and how many agreed to marketing
  repeat (20)     share of recent customers who came back at least twice
  reengage (15)   how few consenting customers are drifting away (no visit in 30+ days); win-back on
  sales (15)      sales in the last 4 weeks against the 4 weeks before
  marketing (10)  campaigns sent, posts published and Today actions approved in 30 days
  reputation (10) public review rating and replies (private feedback if there are no public reviews)
  presence (10)   Instagram posts in 30 days (target: 3 a week)
"""
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import SG
from crm import _customer_rows
from db import get_session
import models

router = APIRouter(tags=["growth"])
manager_only = require_role("owner", "manager")

WEIGHTS = {"capture": 20, "repeat": 20, "reengage": 15, "sales": 15, "marketing": 10, "reputation": 10, "presence": 10}
LABELS = {"capture": "Capturing customers", "repeat": "Repeat visits", "reengage": "Winning back regulars", "sales": "Sales trend",
          "marketing": "Marketing activity", "reputation": "Reputation", "presence": "Instagram presence"}
MIN_CONFIDENCE = 0.3


def clamp(x: float) -> int:
    return int(round(max(0.0, min(100.0, x))))


def part(key, score: Optional[float], evidence: list, action: Optional[dict] = None, status: str = "ok") -> dict:
    return {"key": key, "label": LABELS[key], "weight": WEIGHTS[key], "score": clamp(score) if score is not None else None,
            "status": status if score is not None else (status if status != "ok" else "low_data"), "evidence": evidence, "action": action}


def combine(parts: list[dict]) -> dict:
    have = [p for p in parts if p["score"] is not None]
    weight = sum(p["weight"] for p in have)
    confidence = weight / sum(WEIGHTS.values())
    score = round(sum(p["score"] * p["weight"] for p in have) / weight) if have and confidence >= MIN_CONFIDENCE else None
    return {"score": score, "confidence": round(confidence, 2), "parts": parts}


async def compute(session, b: models.Business) -> dict:
    t = now()
    d30, d90 = t - timedelta(days=30), t - timedelta(days=90)
    bid = b.id
    c, cc, v = models.Customer, models.CustomerConsent, models.Visit
    parts = []

    # Capture: new customers with contact details, and consent rate among them
    new = await session.scalar(select(func.count()).where(c.business_id == bid, c.created_at >= d30))
    consented = await session.scalar(select(func.count(func.distinct(cc.customer_id))).join(c, c.id == cc.customer_id)
                                     .where(c.business_id == bid, c.created_at >= d30, cc.status == "granted"))
    visits30 = await session.scalar(select(func.count()).where(v.business_id == bid, v.visited_at >= d30))
    target = max(20, visits30 * 0.15)
    if new or visits30:
        rate = consented / new if new else 0
        parts.append(part("capture", min(70, new / target * 70) + rate * 30,
                          [f"{new} new customers in 30 days (target about {round(target)})",
                           f"{round(rate * 100)}% agreed to hear from you" if new else "No sign-ups yet"],
                          {"kind": "capture", "label": "Put sign-up QR cards on your tables", "module": "diners", "tab": "capture"}))
    else:
        parts.append(part("capture", None, ["No customers or visits recorded yet"],
                          {"kind": "capture", "label": "Start collecting customers with a QR code", "module": "diners", "tab": "capture"}))

    # Repeat: of customers seen in the last 90 days, the share with 2+ visits
    rows = _customer_rows(bid)
    recent = (await session.execute(select(func.count(), func.count().filter(rows.c.visit_count >= 2))
                                    .where(rows.c.last_visit_at >= d90))).one()
    if recent[0] >= 10:
        share = recent[1] / recent[0]
        parts.append(part("repeat", share / 0.4 * 100, [f"{recent[1]} of {recent[0]} recent customers came back ({round(share * 100)}%)",
                                                        "40% or more scores full marks"],
                          {"kind": "winback", "label": "Bring regulars back with a win-back offer", "module": "diners", "tab": "campaigns"}))
    else:
        parts.append(part("repeat", None, [f"Only {recent[0]} customers with visits in 90 days; needs 10"],
                          {"kind": "pos", "label": "Import sales or record visits at the counter", "module": "diners", "tab": "counter"}))

    # Re-engage: share of consenting customers drifting away, plus credit for an active win-back
    # Customers whose latest choice on at least one channel is "granted" (opt-outs don't count)
    latest = (select(cc.customer_id, cc.status).where(cc.business_id == bid)
              .order_by(cc.customer_id, cc.channel, cc.captured_at.desc()).ext(distinct_on(cc.customer_id, cc.channel)).subquery())
    reachable = select(latest.c.customer_id).where(latest.c.status == "granted")
    drift = (await session.execute(select(func.count(), func.count().filter(rows.c.segment.in_(("At Risk", "Lost"))))
                                   .where(rows.c.id.in_(reachable)))).one()
    winback = await session.scalar(select(func.count()).where(models.Campaign.business_id == bid, models.Campaign.kind == "winback",
                                                              models.Campaign.status == "active"))
    if drift[0] >= 10:
        share = drift[1] / drift[0]
        parts.append(part("reengage", (1 - share) * 80 + (20 if winback else 0),
                          [f"{drift[1]} of {drift[0]} customers you can message haven't visited in 30+ days",
                           "Win-back is on" if winback else "Win-back is off"],
                          None if winback else {"kind": "winback", "label": "Switch on win-back", "module": "diners", "tab": "campaigns"}))
    else:
        parts.append(part("reengage", None, [f"{drift[0]} customers have agreed to messages; needs 10"],
                          {"kind": "capture", "label": "Ask for marketing consent at sign-up", "module": "diners", "tab": "capture"}))

    # Sales: last 28 days against the 28 before (needs 7 days of data in each)
    from reports import daily_sales
    today = t.astimezone(SG).date()
    sales = await daily_sales(session, bid, today - timedelta(days=56), today + timedelta(days=1))
    cur = {d: x for d, x in sales.items() if d > today - timedelta(days=28)}
    prev = {d: x for d, x in sales.items() if d <= today - timedelta(days=28)}
    if len(cur) >= 7 and len(prev) >= 7:
        a, p = sum(cur.values()) / len(cur), sum(prev.values()) / len(prev)
        change = (a - p) / p * 100 if p else 0
        parts.append(part("sales", 50 + change * 2.5, [f"Average day S${a:,.0f} in the last 4 weeks vs S${p:,.0f} before ({change:+.0f}%)"],
                          {"kind": "quiet_offer", "label": "Fill your quiet days with an offer", "module": "diners", "tab": "campaigns"}))
    else:
        parts.append(part("sales", None, [f"{len(sales)} days of sales in the last 8 weeks; needs a week in each half"],
                          {"kind": "pos", "label": "Import your POS sales", "module": "settings", "tab": "pos"}))

    # Marketing activity
    sent = await session.scalar(select(func.count(func.distinct(models.CampaignRecipient.campaign_id)))
                                .where(models.CampaignRecipient.business_id == bid, models.CampaignRecipient.sent_at >= d30))
    posted = await session.scalar(select(func.count()).where(models.ContentPost.business_id == bid, models.ContentPost.status == "published",
                                                             models.ContentPost.published_at >= d30))
    approved = await session.scalar(select(func.count()).where(models.TodayAction.business_id == bid, models.TodayAction.status.in_(("approved", "done")),
                                                               models.TodayAction.decided_at >= d30))
    parts.append(part("marketing", (sent + posted + approved) * 12.5,
                      [f"{sent} campaigns sent, {posted} posts published, {approved} Today actions approved in 30 days"],
                      {"kind": "today", "label": "Approve today's actions", "module": "today"}))

    # Reputation: public reviews, else private feedback
    rv = models.Review
    pub = (await session.execute(select(func.count(), func.avg(rv.rating), func.count().filter(rv.reply_status == "posted"))
                                 .where(rv.business_id == bid, rv.reviewed_at >= d90))).one()
    if pub[0]:
        reply_rate = pub[2] / pub[0]
        parts.append(part("reputation", (float(pub[1]) - 1) / 4 * 70 + reply_rate * 30,
                          [f"{pub[0]} reviews in 90 days, average {float(pub[1]):.1f} stars", f"{round(reply_rate * 100)}% have a reply"],
                          {"kind": "reviews", "label": "Reply to your reviews", "module": "reviews"}))
    else:
        fb = (await session.execute(select(func.count(), func.avg(models.Feedback.rating)).where(
            models.Feedback.business_id == bid, models.Feedback.created_at >= d90))).one()
        if fb[0] >= 5:
            parts.append(part("reputation", (float(fb[1]) - 1) / 4 * 100,
                              [f"No public reviews added; {fb[0]} private feedback ratings average {float(fb[1]):.1f} stars"],
                              {"kind": "reviews", "label": "Add your Google reviews", "module": "reviews"}))
        else:
            parts.append(part("reputation", None, ["No reviews yet"], {"kind": "reviews", "label": "Add your Google reviews (or connect Google)",
                                                                       "module": "reviews"}, status="not_connected"))

    # Instagram presence: published posts (posted by hand until Instagram is connected)
    if posted:
        parts.append(part("presence", posted / 12 * 100, [f"{posted} posts in 30 days (target: about 3 a week)"],
                          {"kind": "content", "label": "Draft this week's posts", "module": "content"}))
    else:
        parts.append(part("presence", None, ["No posts published from Cinex360 yet"],
                          {"kind": "content", "label": "Draft and publish your first post", "module": "content"}, status="not_connected"))

    out = combine(parts)
    out["computed_at"] = t
    return out


async def remember(session, b: models.Business, result: dict) -> Optional[int]:
    """Keep one score a day (up to 90) so the trend can be shown; returns the score from about a week ago."""
    day = now().astimezone(SG).date().isoformat()
    history = [h for h in (b.settings or {}).get("growth_history", []) if h.get("date") != day]
    if result["score"] is not None:
        history.append({"date": day, "score": result["score"]})
    history = history[-90:]
    b.settings = {**(b.settings or {}), "growth_history": history}
    week_ago = (now().astimezone(SG).date() - timedelta(days=7)).isoformat()
    older = [h for h in history if h["date"] <= week_ago]
    return older[-1]["score"] if older else None


@router.get("/growth")
async def get_growth(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    result = await compute(session, b)
    previous = await remember(session, b, result)
    await session.commit()
    return result | {"previous_week": previous, "history": (b.settings or {}).get("growth_history", [])[-30:]}
