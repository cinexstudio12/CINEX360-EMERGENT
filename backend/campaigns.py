"""Campaigns: ready-made offers sent over WhatsApp, SMS or email to customers who agreed to them,
with a random control group held back so the results show what the campaign actually caused."""
import hashlib
import hmac
import logging
import math
import os
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import SG
from crm import SEGMENTS, _customer_rows
from db import get_session
import autonomy
import emailer
import messaging
import models
import offers

logger = logging.getLogger(__name__)
router = APIRouter(tags=["campaigns"])
manager_only = require_role("owner", "manager")

# Below this many eligible customers a control group is too small to say anything, so everyone gets the offer
MIN_AUDIENCE_FOR_CONTROL = 20
# Nobody gets more than one campaign message in this many days, across all campaigns
MIN_GAP_DAYS = 3
# Automatic campaigns only send between these hours, Singapore time
SEND_HOURS = (10, 20)
OPT_OUT = {"whatsapp": "Reply STOP to opt out.", "sms": "Reply STOP to opt out."}

TEMPLATES = {
    "winback": {
        "name": "Win back customers we haven't seen", "channel": "whatsapp", "automatic": True, "cooldown_days": 60,
        "description": "Every day, customers who haven't visited for 30 days get an offer to come back.",
        "audience": {"inactive_days": 30, "max_inactive_days": 180},
        "offer": {"title": "15% off when you come back", "discount_type": "percent", "discount_value": 15, "expiry_days": 14},
        "message": "Hi {first_name}, we miss you at {business}! Here's {offer}. Show code {code} when you pay: {link}",
    },
    "birthday": {
        "name": "Birthday treat", "channel": "whatsapp", "automatic": True, "cooldown_days": 300,
        "description": "Customers get a treat a week before their birthday.",
        "audience": {"birthday_within_days": 7},
        "offer": {"title": "Free dessert for your birthday", "discount_type": "item", "item_text": "Dessert", "expiry_days": 21},
        "message": "Happy birthday from {business}, {first_name}! Enjoy {offer}. Show code {code}: {link}",
    },
    "quiet_hours": {
        "name": "Weekday afternoon offer", "channel": "whatsapp", "automatic": False, "cooldown_days": 30,
        "description": "Fill quiet weekday afternoons with recent customers. The voucher only works Mon-Thu, 2-5pm.",
        "audience": {"active_within_days": 90},
        "offer": {"title": "S$5 off weekday afternoons", "discount_type": "amount", "discount_value": 5, "min_spend": 20,
                  "expiry_days": 21, "valid_days": [0, 1, 2, 3], "valid_from": "14:00", "valid_to": "17:00"},
        "message": "Hi {first_name}, beat the crowds at {business}: {offer}. Code {code}: {link}",
    },
    "vip": {
        "name": "Thank you to our regulars", "channel": "whatsapp", "automatic": False, "cooldown_days": 90,
        "description": "A thank-you for your VIP customers (10+ visits).",
        "audience": {"segments": ["VIP"]},
        "offer": {"title": "A free drink on us", "discount_type": "item", "item_text": "Any drink", "expiry_days": 30},
        "message": "{first_name}, thank you for being one of our regulars at {business}! Here's {offer}. Code {code}: {link}",
    },
    "welcome": {
        "name": "Welcome new customers", "channel": "whatsapp", "automatic": True, "cooldown_days": 3650, "control_pct": 0,
        "description": "Customers added at the counter or from POS imports get the welcome offer the next day "
                       "(QR sign-ups already get it straight away).",
        "audience": {"signed_up_within_days": 3, "exclude_welcomed": True},
        "offer": {"title": "10% off your next visit", "discount_type": "percent", "discount_value": 10, "expiry_days": 30},
        "message": "Welcome to {business}, {first_name}! Here's {offer}. Show code {code}: {link}",
    },
    "custom": {
        "name": "New campaign", "channel": "whatsapp", "automatic": False, "cooldown_days": 30,
        "description": "Pick your own audience, offer and message.",
        "audience": {}, "offer": None, "message": "Hi {first_name}, news from {business}!",
    },
}


# --- Schemas -------------------------------------------------------------------

class _Blank(dict):
    def __missing__(self, key):
        return "{" + key + "}"



class Audience(BaseModel):
    segments: Optional[List[Literal[SEGMENTS]]] = None  # type: ignore[valid-type]
    inactive_days: Optional[int] = Field(default=None, ge=1, le=730)  # no visit for at least this long
    max_inactive_days: Optional[int] = Field(default=None, ge=1, le=3650)  # ...but not longer than this
    active_within_days: Optional[int] = Field(default=None, ge=1, le=730)  # visited recently
    min_visits: Optional[int] = Field(default=None, ge=0)
    max_visits: Optional[int] = Field(default=None, ge=0)
    min_spent: Optional[Decimal] = Field(default=None, ge=0)
    birthday_within_days: Optional[int] = Field(default=None, ge=0, le=31)
    signed_up_within_days: Optional[int] = Field(default=None, ge=1, le=3650)
    tags: Optional[List[str]] = None
    placements: Optional[List[Literal[models.SIGNUP_PLACEMENTS]]] = None  # type: ignore[valid-type]
    exclude_welcomed: bool = False


class CampaignIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    channel: Literal[models.MESSAGE_CHANNELS]  # type: ignore[valid-type]
    audience: Audience = Field(default_factory=Audience)
    offer: Optional[offers.Offer] = None
    message: str = Field(min_length=5, max_length=1000)
    whatsapp_template: Optional[str] = Field(default=None, max_length=120)
    control_pct: int = Field(default=10, ge=0, le=50)
    attribution_days: int = Field(default=14, ge=1, le=90)
    automatic: bool = False
    cooldown_days: int = Field(default=60, ge=1, le=3650)

    @field_validator("whatsapp_template", mode="before")
    @classmethod
    def blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("message")
    @classmethod
    def placeholders_ok(cls, v):
        try:
            v.format_map(_Blank())
        except (ValueError, IndexError):
            raise ValueError("Check the curly brackets: use placeholders like {first_name}, {offer}, {code} or {link}")
        return v


class CampaignCreate(BaseModel):
    kind: Literal[models.CAMPAIGN_KINDS]  # type: ignore[valid-type]
    overrides: dict = Field(default_factory=dict)


# --- Messages ------------------------------------------------------------------

def render(template: str, *, first_name: Optional[str], business: str, offer: Optional[dict] = None,
           voucher: Optional[models.Voucher] = None) -> str:
    """Fill {first_name}, {business}, {offer}, {code}, {link} and {expiry}. Unknown placeholders stay as typed."""
    expiry = voucher.expires_at.astimezone(SG) if voucher else None
    values = _Blank(first_name=first_name or "there", business=business,
                    offer=offers.describe(offer) if offer else "", code=voucher.code if voucher else "",
                    link=emailer.link(f"/v/{voucher.token}") if voucher else "",
                    expiry=f"{expiry.day} {expiry:%b}" if expiry else "")
    return template.format_map(values).strip()


def unsubscribe_token(customer_id: uuid.UUID, channel: str) -> str:
    secret = os.environ.get("JWT_SECRET", "dev-secret").encode()
    sig = hmac.new(secret, f"{customer_id}:{channel}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{customer_id}.{channel}.{sig}"


def read_unsubscribe_token(token: str) -> tuple[uuid.UUID, str]:
    try:
        cid, channel, _ = token.split(".")
        cid = uuid.UUID(cid)
    except ValueError:
        raise ValueError("Invalid link")
    if channel not in models.CONSENT_CHANNELS or not hmac.compare_digest(unsubscribe_token(cid, channel), token):
        raise ValueError("Invalid link")
    return cid, channel


def with_opt_out(body: str, channel: str, customer_id: uuid.UUID) -> str:
    if channel == "email":
        return f"{body}\n\nDon't want these emails? Unsubscribe: {emailer.link('/unsubscribe/' + unsubscribe_token(customer_id, 'email'))}"
    return f"{body}\n{OPT_OUT[channel]}"


# --- Audience ------------------------------------------------------------------

def birthday_soon(bday: Optional[date], today: date, within: int) -> bool:
    if not bday:
        return False
    for year in (today.year, today.year + 1):
        try:
            nxt = bday.replace(year=year)
        except ValueError:  # 29 Feb in a non-leap year: celebrate on 28 Feb
            nxt = date(year, 2, 28)
        if 0 <= (nxt - today).days <= within:
            return True
    return False


async def build_audience(session, business_id, audience: dict, channel: str, campaign_id=None,
                         cooldown_days: int = 0, at: Optional[datetime] = None) -> dict:
    """Customers matching the rules, then those we may message on this channel.

    Returns {"matched", "no_contact", "no_consent", "cooling_down", "eligible": [(customer_id, to, first_name)]}.
    """
    a = Audience.model_validate(audience or {})
    at = at or now()
    rows = _customer_rows(business_id)
    c = models.Customer
    q = select(rows.c.id, rows.c.phone, rows.c.email, rows.c.full_name, c.birthday).join(c, c.id == rows.c.id)
    last_activity = func.coalesce(rows.c.last_visit_at, rows.c.created_at)
    if a.segments:
        q = q.where(rows.c.segment.in_(a.segments))
    if a.inactive_days:
        q = q.where(last_activity < at - timedelta(days=a.inactive_days))
    if a.max_inactive_days:
        q = q.where(last_activity >= at - timedelta(days=a.max_inactive_days))
    if a.active_within_days:
        q = q.where(rows.c.last_visit_at >= at - timedelta(days=a.active_within_days))
    if a.min_visits is not None:
        q = q.where(rows.c.visit_count >= a.min_visits)
    if a.max_visits is not None:
        q = q.where(rows.c.visit_count <= a.max_visits)
    if a.min_spent is not None:
        q = q.where(rows.c.total_spent >= a.min_spent)
    if a.signed_up_within_days:
        q = q.where(rows.c.created_at >= at - timedelta(days=a.signed_up_within_days))
    if a.placements:
        q = q.where(c.signup_placement.in_(a.placements))
    if a.tags:
        tagged = select(models.CustomerTag.customer_id).join(models.Tag, models.Tag.id == models.CustomerTag.tag_id) \
            .where(models.Tag.business_id == business_id, func.lower(models.Tag.name).in_([t.lower() for t in a.tags]))
        q = q.where(rows.c.id.in_(tagged))
    if a.exclude_welcomed:
        welcomed = select(models.Voucher.customer_id).where(models.Voucher.business_id == business_id, models.Voucher.kind == "welcome")
        q = q.where(rows.c.id.not_in(welcomed))
    found = (await session.execute(q)).all()
    today = at.astimezone(SG).date()
    if a.birthday_within_days is not None:
        found = [r for r in found if birthday_soon(r.birthday, today, a.birthday_within_days)]

    result = {"matched": len(found), "no_contact": 0, "no_consent": 0, "cooling_down": 0, "eligible": []}
    if not found:
        return result
    ids = [r.id for r in found]
    cc = models.CustomerConsent
    latest = dict((await session.execute(
        select(cc.customer_id, cc.status).where(cc.customer_id.in_(ids), cc.channel == channel)
        .order_by(cc.customer_id, cc.captured_at.desc()).ext(distinct_on(cc.customer_id)))).all())
    cr = models.CampaignRecipient
    busy = set()
    if campaign_id is not None:
        busy |= set(await session.scalars(select(cr.customer_id).where(
            cr.campaign_id == campaign_id, cr.sent_at > at - timedelta(days=cooldown_days))))
    recent = set(await session.scalars(select(cr.customer_id).where(
        cr.business_id == business_id, cr.arm == "offer", cr.status != "failed", cr.sent_at > at - timedelta(days=MIN_GAP_DAYS))))
    for r in found:
        to = r.email if channel == "email" else r.phone
        if not to:
            result["no_contact"] += 1
        elif latest.get(r.id) != "granted":
            result["no_consent"] += 1
        elif r.id in busy or r.id in recent:
            result["cooling_down"] += 1
        else:
            result["eligible"].append((r.id, to, (r.full_name or "").split(" ")[0] or None))
    return result


def split_control(eligible: list, control_pct: int, rng: Optional[random.Random] = None) -> tuple[list, list]:
    """Randomly hold back control_pct% of the audience (none when the audience is too small to measure)."""
    if control_pct <= 0 or len(eligible) < MIN_AUDIENCE_FOR_CONTROL:
        return list(eligible), []
    rng = rng or random.SystemRandom()
    k = max(1, round(len(eligible) * control_pct / 100))
    control = set(rng.sample(range(len(eligible)), k))
    return [e for i, e in enumerate(eligible) if i not in control], [e for i, e in enumerate(eligible) if i in control]


async def run(session, business: models.Business, campaign: models.Campaign, at: Optional[datetime] = None) -> dict:
    """Send the campaign to everyone currently eligible. Caller commits."""
    at = at or now()
    aud = await build_audience(session, business.id, campaign.audience, campaign.channel, campaign.id, campaign.cooldown_days, at)
    send_to, hold = split_control(aud["eligible"], campaign.control_pct)
    counts = {"sent": 0, "logged": 0, "failed": 0, "held_back": len(hold)}
    for cid, to, first in send_to:
        voucher = None
        if campaign.offer:
            voucher = await offers.issue(session, business.id, cid, campaign.offer, "campaign", campaign.id)
            await session.flush()
        body = render(campaign.message, first_name=first, business=business.name, offer=campaign.offer, voucher=voucher)
        msg = await messaging.send(session, business.id, campaign.channel, to, with_opt_out(body, campaign.channel, cid),
                                   subject=f"{campaign.name} - {business.name}", customer_id=cid, campaign_id=campaign.id,
                                   voucher_id=voucher.id if voucher else None, whatsapp_template=campaign.whatsapp_template)
        await session.flush()
        session.add(models.CampaignRecipient(business_id=business.id, campaign_id=campaign.id, customer_id=cid, arm="offer",
                                             status=msg.status, channel=campaign.channel, voucher_id=voucher.id if voucher else None,
                                             message_id=msg.id, sent_at=at))
        counts[msg.status] += 1
    for cid, _, _ in hold:
        session.add(models.CampaignRecipient(business_id=business.id, campaign_id=campaign.id, customer_id=cid, arm="control",
                                             status="held_back", channel=campaign.channel, sent_at=at))
    campaign.last_run_at = at
    return {**counts, "matched": aud["matched"], "no_consent": aud["no_consent"], "no_contact": aud["no_contact"],
            "cooling_down": aud["cooling_down"]}


class GuardrailBlocked(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


async def guardrail_problems(session, b: models.Business, c: models.Campaign) -> list[str]:
    problems = autonomy.offer_problems(b, c.offer)
    aud = await build_audience(session, b.id, c.audience, c.channel, c.id, c.cooldown_days)
    to_send, _ = split_control(aud["eligible"], c.control_pct, random.Random(0))
    return problems + await autonomy.send_problems(session, b, len(to_send))


async def guarded_send(session, b: models.Business, c: models.Campaign, *, user=None, actor=None, at=None) -> dict:
    """Send a campaign if it's within the guardrails, and record it. Raises GuardrailBlocked. Caller commits."""
    problems = await guardrail_problems(session, b, c)
    if problems:
        await autonomy.audit(session, b.id, "guardrail.blocked", f"Blocked {c.name}: {'; '.join(problems)}", user=user, actor=actor,
                             target_type="campaign", target_id=c.id, details={"problems": problems})
        raise GuardrailBlocked(problems)
    counts = await run(session, b, c, at)
    if not c.automatic:
        c.status = "ended"
    elif c.status in ("draft", "paused"):
        c.status = "active"
    n = counts["sent"] + counts["logged"]
    await autonomy.audit(session, b.id, "campaign.sent", f"{c.name}: sent to {n}, held back {counts['held_back']}", user=user, actor=actor,
                         target_type="campaign", target_id=c.id, details=counts)
    return counts


# --- Results -------------------------------------------------------------------

def lift_interval(r1: int, n1: int, r0: int, n0: int) -> Optional[tuple[float, float]]:
    """95% confidence interval for the difference in return rates (offer minus control)."""
    if not n1 or not n0:
        return None
    p1, p0 = r1 / n1, r0 / n0
    se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    d = p1 - p0
    return (d - 1.96 * se, d + 1.96 * se)


async def results(session, campaign: models.Campaign, since: Optional[datetime] = None, until: Optional[datetime] = None) -> dict:
    """What the campaign earned: redemptions, return rates against the control group, costs and return."""
    cr, v, vo, m = models.CampaignRecipient, models.Visit, models.Voucher, models.OutboundMessage
    window = timedelta(days=campaign.attribution_days)
    conds = [cr.campaign_id == campaign.id]
    if since:
        conds.append(cr.sent_at >= since)
    if until:
        conds.append(cr.sent_at < until)
    # Each recipient's first visit (and its spend) within the attribution window after their message
    returned = (
        select(cr.id.label("rid"), cr.arm, func.count(v.id).label("visits"), func.coalesce(func.sum(v.amount), 0).label("spend"))
        .select_from(cr)
        .outerjoin(v, and_(v.customer_id == cr.customer_id, v.business_id == cr.business_id,
                           v.visited_at > cr.sent_at, v.visited_at <= cr.sent_at + window))
        .where(*conds, cr.status != "failed")
        .group_by(cr.id, cr.arm).subquery()
    )
    arms = {a: {"n": 0, "returned": 0, "visits": 0, "spend": 0.0} for a in models.RECIPIENT_ARMS}
    for arm, n, ret, visits, spend in (await session.execute(
            select(returned.c.arm, func.count(), func.count().filter(returned.c.visits > 0),
                   func.coalesce(func.sum(returned.c.visits), 0), func.coalesce(func.sum(returned.c.spend), 0))
            .group_by(returned.c.arm))).all():
        arms[arm] = {"n": n, "returned": ret, "visits": int(visits), "spend": float(spend)}

    sent_ids = select(cr.voucher_id).where(*conds, cr.voucher_id.is_not(None))
    red = (await session.execute(
        select(func.count(vo.id), func.coalesce(func.sum(v.amount), 0), func.coalesce(func.sum(vo.discount_given), 0))
        .select_from(vo).outerjoin(v, v.id == vo.redeemed_visit_id)
        .where(vo.id.in_(sent_ids), vo.redeemed_at.is_not(None)))).one()
    issued = await session.scalar(select(func.count()).select_from(vo).where(vo.id.in_(sent_ids)))
    expired = await session.scalar(select(func.count()).select_from(vo).where(vo.id.in_(sent_ids), vo.redeemed_at.is_(None), vo.expires_at <= now()))
    msg_ids = select(cr.message_id).where(*conds, cr.message_id.is_not(None))
    message_cost = float(await session.scalar(select(func.coalesce(func.sum(m.cost), 0)).where(m.id.in_(msg_ids))))
    discounts = float(red[2])
    cost = round(message_cost + discounts, 2)

    o, c = arms["offer"], arms["control"]
    rate = lambda a: round(a["returned"] / a["n"], 4) if a["n"] else None  # noqa: E731
    out = {
        "recipients": o["n"], "control": c["n"],
        "returned": o["returned"], "return_rate": rate(o), "control_returned": c["returned"], "control_return_rate": rate(c),
        "revenue_from_recipients": round(o["spend"], 2),
        "vouchers_issued": issued, "vouchers_redeemed": red[0], "vouchers_expired": expired,
        "redemption_rate": round(red[0] / issued, 4) if issued else None,
        "redemption_revenue": round(float(red[1]), 2), "discounts_given": round(discounts, 2),
        "message_cost": round(message_cost, 2), "cost": cost,
        "still_measuring": bool(await session.scalar(select(func.count()).where(*conds, cr.sent_at > now() - window))),
        "has_control": c["n"] > 0,
    }
    if c["n"] and o["n"]:
        lift = rate(o) - rate(c)
        per_head = o["spend"] / o["n"] - c["spend"] / c["n"]
        ci = lift_interval(o["returned"], o["n"], c["returned"], c["n"])
        out |= {
            "lift": round(lift, 4), "lift_low": round(ci[0], 4), "lift_high": round(ci[1], 4),
            "confident": ci[0] > 0,
            "extra_visits": round(lift * o["n"], 1), "extra_revenue": round(per_head * o["n"], 2),
            "revenue_caused": round(per_head * o["n"], 2),
        }
    else:
        # No control group: credit only the bills where the campaign's voucher was used
        out |= {"lift": None, "extra_visits": None, "extra_revenue": None, "confident": None,
                "revenue_caused": out["redemption_revenue"]}
    out["return_on_cost"] = round(out["revenue_caused"] / cost, 2) if cost > 0 else None
    return out


# --- Routes --------------------------------------------------------------------

def _template(kind: str) -> dict:
    t = TEMPLATES[kind]
    return {"kind": kind, "name": t["name"], "description": t["description"], "channel": t["channel"],
            "audience": t["audience"], "offer": t["offer"], "message": t["message"], "automatic": t["automatic"],
            "cooldown_days": t["cooldown_days"], "control_pct": t.get("control_pct", 10), "attribution_days": 14,
            "whatsapp_template": None}


def campaign_out(c: models.Campaign) -> dict:
    return {"id": c.id, "name": c.name, "kind": c.kind, "channel": c.channel, "status": c.status, "audience": c.audience,
            "offer": c.offer, "message": c.message, "whatsapp_template": c.whatsapp_template, "control_pct": c.control_pct,
            "attribution_days": c.attribution_days, "automatic": c.automatic, "cooldown_days": c.cooldown_days,
            "last_run_at": c.last_run_at, "created_at": c.created_at}


async def _campaign(session, user, campaign_id) -> models.Campaign:
    c = await session.get(models.Campaign, campaign_id)
    if c is None or c.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return c


def _apply(c: models.Campaign, data: CampaignIn) -> None:
    d = data.model_dump(mode="json")
    for k in ("name", "channel", "message", "whatsapp_template", "control_pct", "attribution_days", "automatic", "cooldown_days"):
        setattr(c, k, d[k])
    c.audience = {k: _num(v) for k, v in d["audience"].items() if v not in (None, False, [])}
    c.offer = {k: _num(v) for k, v in d["offer"].items() if v is not None} if d["offer"] else None


def _num(v):
    """JSON mode writes decimals as strings; keep amounts as numbers in the stored JSON."""
    if isinstance(v, str):
        try:
            return int(v) if v.isdigit() else float(v) if v.replace(".", "", 1).isdigit() else v
        except ValueError:
            return v
    return v


@router.get("/campaigns/templates")
async def templates(user: models.User = Depends(manager_only)):
    return [_template(k) for k in TEMPLATES]


@router.get("/campaigns")
async def list_campaigns(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    rows = await session.scalars(select(models.Campaign).where(models.Campaign.business_id == user.business_id)
                                 .order_by(models.Campaign.created_at.desc()))
    out = []
    for c in rows:
        r = await results(session, c)
        out.append(campaign_out(c) | {"results": {k: r[k] for k in (
            "recipients", "control", "vouchers_redeemed", "redemption_revenue", "revenue_caused", "cost", "return_on_cost")}})
    return out


@router.post("/campaigns", status_code=201)
async def create_campaign(payload: CampaignCreate, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    base = _template(payload.kind)
    try:
        data = CampaignIn.model_validate({k: v for k, v in (base | payload.overrides).items() if k in CampaignIn.model_fields})
    except ValidationError as e:
        err = e.errors()[0]
        raise HTTPException(status_code=422, detail=str(err["msg"]).removeprefix("Value error, "))
    await offers.check_outlets(session, user.business_id, data.model_dump(mode="json")["offer"])
    c = models.Campaign(id=uuid.uuid4(), business_id=user.business_id, kind=payload.kind, status="draft", created_by_user_id=user.id)
    _apply(c, data)
    session.add(c)
    await session.commit()
    await session.refresh(c)
    return campaign_out(c)


@router.get("/campaigns/{campaign_id}")
async def get_campaign(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    return campaign_out(c) | {"results": await results(session, c)}


@router.put("/campaigns/{campaign_id}")
async def update_campaign(campaign_id: uuid.UUID, payload: CampaignIn, user: models.User = Depends(manager_only),
                          session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    if c.status == "ended":
        raise HTTPException(status_code=409, detail="This campaign has ended. Duplicate it to send again.")
    await offers.check_outlets(session, user.business_id, payload.model_dump(mode="json")["offer"])
    _apply(c, payload)
    await session.commit()
    return campaign_out(c)


@router.delete("/campaigns/{campaign_id}", status_code=204)
async def delete_campaign(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    if c.last_run_at is not None:
        raise HTTPException(status_code=409, detail="This campaign has been sent, so its results are kept. End it instead.")
    await session.delete(c)
    await session.commit()


@router.post("/campaigns/{campaign_id}/preview")
async def preview(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    aud = await build_audience(session, user.business_id, c.audience, c.channel, c.id, c.cooldown_days)
    n = len(aud["eligible"])
    control = 0 if c.control_pct <= 0 or n < MIN_AUDIENCE_FOR_CONTROL else max(1, round(n * c.control_pct / 100))
    sample_name = aud["eligible"][0][2] if aud["eligible"] else "Mei"
    fake = models.Voucher(code="K7XQ2M", token="sample", expires_at=now() + timedelta(days=(c.offer or {}).get("expiry_days", 30))) if c.offer else None
    body = render(c.message, first_name=sample_name, business=user.business.name, offer=c.offer, voucher=fake)
    return {"matched": aud["matched"], "no_consent": aud["no_consent"], "no_contact": aud["no_contact"],
            "cooling_down": aud["cooling_down"], "eligible": n, "will_send": n - control, "control": control,
            "control_note": None if control or c.control_pct <= 0 else
            f"Fewer than {MIN_AUDIENCE_FOR_CONTROL} customers, so nobody is held back and results count redeemed vouchers only.",
            "estimated_cost": round(float(messaging.COSTS[c.channel]) * (n - control), 2),
            "sample_message": with_opt_out(body, c.channel, uuid.UUID(int=0)) if c.channel != "email" else body,
            "needs_template": c.channel == "whatsapp" and not c.whatsapp_template}


@router.post("/campaigns/{campaign_id}/send")
async def send_now(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """One-off campaigns are sent once and end; automatic ones switch on and also send now."""
    c = await _campaign(session, user, campaign_id)
    if c.status == "ended":
        raise HTTPException(status_code=409, detail="This campaign has already been sent")
    try:
        counts = await guarded_send(session, user.business, c, user=user)
    except GuardrailBlocked as e:
        await session.commit()  # keep the audit record
        raise HTTPException(status_code=422, detail="Blocked by your guardrails: " + "; ".join(e.problems))
    c.status = "active" if c.automatic else "ended"
    await session.commit()
    return {"status": c.status, **counts}


class StatusIn(BaseModel):
    status: Literal["active", "paused", "ended"]


@router.post("/campaigns/{campaign_id}/status")
async def set_status(campaign_id: uuid.UUID, payload: StatusIn, user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    if payload.status in ("active", "paused") and not c.automatic:
        raise HTTPException(status_code=422, detail="Only automatic campaigns can be switched on or paused. Use Send instead.")
    if c.status == "ended":
        raise HTTPException(status_code=409, detail="This campaign has ended")
    c.status = payload.status
    await session.commit()
    return campaign_out(c)


@router.post("/campaigns/{campaign_id}/duplicate", status_code=201)
async def duplicate(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    copy = models.Campaign(id=uuid.uuid4(), business_id=c.business_id, kind=c.kind, status="draft", created_by_user_id=user.id,
                           name=f"{c.name} (copy)"[:120], channel=c.channel, audience=c.audience, offer=c.offer, message=c.message,
                           whatsapp_template=c.whatsapp_template, control_pct=c.control_pct, attribution_days=c.attribution_days,
                           automatic=c.automatic, cooldown_days=c.cooldown_days)
    session.add(copy)
    await session.commit()
    await session.refresh(copy)
    return campaign_out(copy)


@router.get("/campaigns/{campaign_id}/recipients")
async def recipients(campaign_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    c = await _campaign(session, user, campaign_id)
    cr, cu, vo = models.CampaignRecipient, models.Customer, models.Voucher
    rows = await session.execute(
        select(cr, cu.full_name, cu.phone, cu.email, vo.code, vo.redeemed_at)
        .join(cu, cu.id == cr.customer_id).outerjoin(vo, vo.id == cr.voucher_id)
        .where(cr.campaign_id == c.id).order_by(cr.sent_at.desc()).limit(500))
    return [{"customer_id": r.customer_id, "customer": name or phone or email, "arm": r.arm, "status": r.status,
             "sent_at": r.sent_at, "voucher_code": code, "redeemed_at": red}
            for r, name, phone, email, code, red in rows]


# --- Opting out -----------------------------------------------------------------

async def withdraw(session, business_id, customer_id, channel: str, source: str, evidence: str) -> None:
    session.add(models.CustomerConsent(business_id=business_id, customer_id=customer_id, channel=channel,
                                       status="withdrawn", source=source, evidence=evidence))


class UnsubscribeIn(BaseModel):
    token: str = Field(max_length=200)


@router.post("/public/unsubscribe")
async def unsubscribe(payload: UnsubscribeIn, session: AsyncSession = Depends(get_session)):
    try:
        cid, channel = read_unsubscribe_token(payload.token)
    except ValueError:
        raise HTTPException(status_code=404, detail="This link isn't valid")
    c = await session.get(models.Customer, cid)
    if c is None:
        raise HTTPException(status_code=404, detail="This link isn't valid")
    b = await session.get(models.Business, c.business_id)
    await withdraw(session, c.business_id, c.id, channel, "web_form", "Clicked the unsubscribe link in an email")
    await session.commit()
    return {"business_name": b.name, "channel": channel}


# --- Scheduled runs ---------------------------------------------------------------

async def run_automatic(session, at: Optional[datetime] = None) -> int:
    """Run each active automatic campaign once a day, within sending hours. Returns how many ran."""
    at = at or now()
    local = at.astimezone(SG)
    if not SEND_HOURS[0] <= local.hour < SEND_HOURS[1]:
        return 0
    start_of_day = datetime(local.year, local.month, local.day, tzinfo=SG).astimezone(timezone.utc)
    due = (await session.scalars(select(models.Campaign).where(
        models.Campaign.status == "active", models.Campaign.automatic.is_(True),
        or_(models.Campaign.last_run_at.is_(None), models.Campaign.last_run_at < start_of_day)))).all()
    ran = 0
    for c in due:
        try:
            b = await session.get(models.Business, c.business_id)
            try:
                await guarded_send(session, b, c, actor="system", at=at)
            except GuardrailBlocked as e:
                await autonomy.notify(session, b.id, "guardrail.blocked", f"{c.name} wasn't sent", "; ".join(e.problems),
                                      module="diners", tab="campaigns", dedupe_key=f"blocked:{c.id}:{at.astimezone(SG):%Y-%m-%d}")
                c.last_run_at = at  # try again tomorrow, not every 15 minutes
                await session.commit()
                continue
            await session.commit()
            ran += 1
        except Exception:  # one bad campaign must not stop the others
            logger.exception("Automatic campaign %s failed", c.id)
            await session.rollback()
    return ran
