"""Customer capture: public pages behind QR codes, the stamp card, receipt claims, feedback,
WhatsApp opt-in, and the workspace settings that control them.

Public endpoints live under /api/public/<slug> and need no login. They are rate limited by IP
and by phone/email, and only ever create or update customers of that one business.
"""
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import auth
from auth import client_ip, current_user, now, require_role
from crm import normalize_phone
from db import SessionLocal, get_session
import messaging
import models
import offers

logger = logging.getLogger(__name__)
SG = ZoneInfo("Asia/Singapore")

router = APIRouter(tags=["capture"])
manager_only = require_role("owner", "manager")

DEFAULT_SETTINGS = {
    "welcome_offer": {"enabled": True, "title": "10% off your next visit", "discount_type": "percent",
                      "discount_value": 10, "item_text": None, "min_spend": None, "expiry_days": 30},
    "consent_text": "Yes, send me offers and news from {business}. I can opt out at any time.",
    "stamps": {"enabled": True, "target": 6, "claim_gives_stamp": True,
               "reward": {"title": "Free drink", "discount_type": "item", "discount_value": None,
                          "item_text": "One free drink", "min_spend": None, "expiry_days": 30}},
    "feedback_reward": {"enabled": True, "title": "S$5 off your next visit", "discount_type": "amount",
                        "discount_value": 5, "item_text": None, "min_spend": 20, "expiry_days": 30},
    "whatsapp": {"number": None, "keyword": "VOUCHER", "phone_number_id": None},
}

PLACEMENT_CHANNEL = {"wifi": "wifi", "receipt": "receipt", "feedback": "feedback", "whatsapp": "whatsapp",
                     "delivery": "delivery", "staff": "walk_in", "counter": "walk_in"}
PLACEMENT_SOURCE = {"wifi": "wifi", "whatsapp": "whatsapp", "feedback": "feedback", "receipt": "claim"}

PUBLIC_PER_IP_PER_HOUR = int(os.environ.get("PUBLIC_MAX_PER_IP_PER_HOUR", "60"))
PUBLIC_PER_CONTACT_PER_DAY = 10


# --- Settings ----------------------------------------------------------------

def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def settings_of(business: models.Business) -> dict:
    return _merge(DEFAULT_SETTINGS, business.settings or {})


def consent_text(business: models.Business) -> str:
    return settings_of(business)["consent_text"].replace("{business}", business.name)


def stamp_code(business_id: uuid.UUID, day: date) -> str:
    """Today's 4-digit stamp code, shown at the counter. Changes every day; can't be guessed ahead."""
    digest = hmac.new(auth.JWT_SECRET.encode(), f"stamp:{business_id}:{day.isoformat()}".encode(), hashlib.sha256).hexdigest()
    return f"{int(digest[:8], 16) % 10000:04d}"


def today_sg() -> date:
    return datetime.now(SG).date()


# --- Shared customer helpers -------------------------------------------------

async def find_or_create_customer(session: AsyncSession, business: models.Business, *, phone=None, email=None,
                                  name=None, birthday=None, placement="table", ref=None, pos_ref=None) -> tuple[models.Customer, bool]:
    """Find a customer by phone, then email; create one if new. Fills in missing details. Caller commits."""
    c = models.Customer
    customer = None
    for column, value in ((c.phone, phone), (c.email, email)):
        if value and customer is None:
            customer = await session.scalar(select(c).where(c.business_id == business.id, column == value))
    if customer:
        customer.full_name = customer.full_name or name
        customer.birthday = customer.birthday or birthday
        if email and not customer.email:
            taken = await session.scalar(select(c.id).where(c.business_id == business.id, c.email == email))
            customer.email = None if taken else email
        if phone and not customer.phone:
            taken = await session.scalar(select(c.id).where(c.business_id == business.id, c.phone == phone))
            customer.phone = None if taken else phone
        return customer, False
    customer = models.Customer(
        id=uuid.uuid4(), business_id=business.id, phone=phone, email=email, full_name=name, birthday=birthday,
        acquisition_channel=PLACEMENT_CHANNEL.get(placement, "qr"), signup_placement=placement,
        signup_ref=(ref or None) and ref[:80], pos_customer_ref=pos_ref,
    )
    session.add(customer)
    await session.flush()
    return customer, True


async def record_consents(session, business, customer, channels: List[str], placement: str, user_id=None, evidence=None):
    """Grant marketing consent for each channel the customer has contact details for. Caller commits."""
    usable = {"whatsapp": customer.phone, "sms": customer.phone, "email": customer.email}
    for ch in dict.fromkeys(channels):
        if usable.get(ch):
            session.add(models.CustomerConsent(
                business_id=business.id, customer_id=customer.id, channel=ch, status="granted",
                source=PLACEMENT_SOURCE.get(placement, "qr"), captured_by_user_id=user_id,
                evidence=evidence or f'"{consent_text(business)}" (signed up via {placement})',
            ))


async def has_consent(session, customer_id, channel) -> bool:
    cc = models.CustomerConsent
    latest = await session.scalar(select(cc.status).where(cc.customer_id == customer_id, cc.channel == channel)
                                  .order_by(cc.captured_at.desc()).limit(1))
    return latest == "granted"


async def deliver_voucher(session, business, customer, voucher, intro: str, channels_ok: List[str]) -> Optional[str]:
    """Send the voucher by the first channel the customer agreed to. Returns the channel used, if any."""
    link = f"{os.environ.get('APP_URL', 'http://localhost:3000').rstrip('/')}/v/{voucher.token}"
    body = f"{intro}\n\n{voucher.title}. Show code {voucher.code} at {business.name}, or open {link}"
    for ch, to in (("whatsapp", customer.phone), ("email", customer.email), ("sms", customer.phone)):
        if ch in channels_ok and to:
            await messaging.send(session, business.id, ch, to, body, subject=f"Your voucher from {business.name}",
                                 customer_id=customer.id, voucher_id=voucher.id)
            return ch
    return None


async def add_stamp(session, business, customer, source: str, day: Optional[date] = None) -> dict:
    """Add today's stamp (once per day) and issue the reward when the card is full. Caller commits."""
    cfg = settings_of(business)["stamps"]
    day = day or today_sg()
    s = models.Stamp
    exists = await session.scalar(select(s.id).where(s.customer_id == customer.id, s.stamp_date == day))
    if exists:
        raise HTTPException(status_code=409, detail="You've already collected a stamp today. See you next time!")
    card = await session.scalar(select(func.max(s.card_number)).where(s.customer_id == customer.id)) or 1
    on_card = await session.scalar(select(func.count()).where(s.customer_id == customer.id, s.card_number == card))
    if on_card >= cfg["target"]:  # the previous card is full; start a new one
        card, on_card = card + 1, 0
    stamp = models.Stamp(business_id=business.id, customer_id=customer.id, card_number=card, stamp_date=day, source=source)
    session.add(stamp)
    on_card += 1
    reward = None
    if on_card >= cfg["target"]:
        reward = await offers.issue(session, business.id, customer.id, cfg["reward"], "stamp_reward")
        await session.flush()
        stamp.reward_voucher_id = reward.id
    return {"stamps": on_card, "target": cfg["target"], "card": card, "reward": offers.voucher_out(reward) if reward else None}


async def stamp_progress(session, customer_id, target) -> dict:
    s = models.Stamp
    card = await session.scalar(select(func.max(s.card_number)).where(s.customer_id == customer_id)) or 1
    on_card = await session.scalar(select(func.count()).where(s.customer_id == customer_id, s.card_number == card))
    if on_card >= target:
        card, on_card = card + 1, 0
    return {"stamps": on_card, "target": target, "card": card}


async def match_claims(session, business_id) -> int:
    """Link imported bills to customers who claimed them before the import arrived. Caller commits."""
    rc, v = models.ReceiptClaim, models.Visit
    rows = await session.execute(
        select(rc, v).join(v, (v.business_id == rc.business_id) & (func.lower(v.external_ref) == func.lower(rc.bill_ref)))
        .where(rc.business_id == business_id, rc.matched_visit_id.is_(None), v.customer_id.is_(None))
    )
    count = 0
    for claim, visit in rows:
        visit.customer_id = claim.customer_id
        claim.matched_visit_id, claim.matched_at = visit.id, now()
        count += 1
    return count


# --- Rate limiting for public endpoints --------------------------------------

async def _limit(business: models.Business, request: Request, kind: str, contact: Optional[str]) -> None:
    """Counts every attempt, including ones that fail later (a wrong stamp code), in its own transaction."""
    la = models.LoginAttempt
    ip = client_ip(request)
    key = f"{business.id}:{contact or '-'}"
    hour_ago, day_ago = now() - timedelta(hours=1), now() - timedelta(days=1)
    async with SessionLocal() as db:
        per_ip = await db.scalar(select(func.count()).where(la.kind.like("public_%"), la.ip == ip, la.created_at > hour_ago))
        if per_ip >= PUBLIC_PER_IP_PER_HOUR:
            raise HTTPException(status_code=429, detail="Too many attempts from this network. Please try again later.")
        if contact:
            per_contact = await db.scalar(select(func.count()).where(la.kind == kind, la.email == key, la.created_at > day_ago))
            if per_contact >= PUBLIC_PER_CONTACT_PER_DAY:
                raise HTTPException(status_code=429, detail="Too many attempts for this number today. Please try again tomorrow.")
        db.add(la(kind=kind, email=key, ip=ip))
        await db.commit()


# --- Public schemas ----------------------------------------------------------

class ContactIn(BaseModel):
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    name: Optional[str] = Field(default=None, max_length=120)
    consents: List[Literal["whatsapp", "sms", "email"]] = Field(default_factory=list)

    @field_validator("phone", "name", mode="before")
    @classmethod
    def blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("email", mode="before")
    @classmethod
    def blank_email(cls, v):
        return (v.strip().lower() or None) if isinstance(v, str) else v

    @field_validator("phone")
    @classmethod
    def phone_e164(cls, v):
        return normalize_phone(v) if v else v


class JoinIn(ContactIn):
    birthday: Optional[date] = None
    placement: Literal[models.SIGNUP_PLACEMENTS] = "table"  # type: ignore[valid-type]
    ref: Optional[str] = Field(default=None, max_length=80)


class StampIn(ContactIn):
    code: str = Field(min_length=4, max_length=4)


class ClaimIn(ContactIn):
    bill_ref: str = Field(min_length=1, max_length=100)


class FeedbackIn(ContactIn):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=2000)
    outlet_id: Optional[uuid.UUID] = None


async def _business(session, slug: str) -> models.Business:
    b = await session.scalar(select(models.Business).where(models.Business.public_slug == slug))
    if b is None:
        raise HTTPException(status_code=404, detail="This link isn't valid")
    return b


def _need_contact(p: ContactIn, phone_required=False):
    if phone_required and not p.phone:
        raise HTTPException(status_code=422, detail="Enter your mobile number")
    if not p.phone and not p.email:
        raise HTTPException(status_code=422, detail="Enter your mobile number or email")


# --- Public routes -----------------------------------------------------------

@router.get("/public/{slug}")
async def public_info(slug: str, session: AsyncSession = Depends(get_session)):
    b = await _business(session, slug)
    cfg = settings_of(b)
    outlets = await session.scalars(select(models.Outlet).where(models.Outlet.business_id == b.id, models.Outlet.archived_at.is_(None)))
    wa = cfg["whatsapp"]
    number = re.sub(r"\D", "", wa["number"] or "")
    return {
        "business_name": b.name,
        "outlets": [{"id": o.id, "name": o.name} for o in outlets],
        "consent_text": consent_text(b),
        "welcome_offer": cfg["welcome_offer"] if cfg["welcome_offer"]["enabled"] else None,
        "stamps": {"enabled": cfg["stamps"]["enabled"], "target": cfg["stamps"]["target"], "reward_title": cfg["stamps"]["reward"]["title"]},
        "feedback_reward": cfg["feedback_reward"]["title"] if cfg["feedback_reward"]["enabled"] else None,
        "whatsapp_link": f"https://wa.me/{number}?text={wa['keyword']}" if number else None,
    }


@router.post("/public/{slug}/join", status_code=201)
async def join(slug: str, payload: JoinIn, request: Request, session: AsyncSession = Depends(get_session)):
    """The "10% off your next visit" sign-up behind table cards, receipts and delivery inserts."""
    b = await _business(session, slug)
    _need_contact(payload)
    await _limit(b, request, "public_join", payload.phone or payload.email)
    customer, created = await find_or_create_customer(session, b, phone=payload.phone, email=payload.email, name=payload.name,
                                                      birthday=payload.birthday, placement=payload.placement, ref=payload.ref)
    await record_consents(session, b, customer, payload.consents, payload.placement)
    cfg = settings_of(b)["welcome_offer"]
    voucher = None
    if cfg["enabled"]:
        had = await session.scalar(select(models.Voucher.id).where(models.Voucher.customer_id == customer.id, models.Voucher.kind == "welcome"))
        if not had:
            voucher = await offers.issue(session, b.id, customer.id, cfg, "welcome")
            await session.flush()
            await deliver_voucher(session, b, customer, voucher, f"Thanks for joining {b.name}!", payload.consents)
    await session.commit()
    return {"first_name": (customer.full_name or "").split(" ")[0] or None, "new_member": created,
            "voucher": offers.voucher_out(voucher) if voucher else None,
            "message": None if voucher else ("Welcome back! You've already received your welcome offer." if not created else None)}


@router.post("/public/{slug}/stamp")
async def collect_stamp(slug: str, payload: StampIn, request: Request, session: AsyncSession = Depends(get_session)):
    b = await _business(session, slug)
    if not settings_of(b)["stamps"]["enabled"]:
        raise HTTPException(status_code=404, detail="This business doesn't have a stamp card")
    _need_contact(payload, phone_required=True)
    await _limit(b, request, "public_stamp", payload.phone)
    if not hmac.compare_digest(payload.code, stamp_code(b.id, today_sg())):
        await session.commit()  # keep the attempt for rate limiting
        raise HTTPException(status_code=400, detail="That code isn't right. Ask the staff for today's code.")
    customer, created = await find_or_create_customer(session, b, phone=payload.phone, name=payload.name, placement="counter")
    await record_consents(session, b, customer, payload.consents, "counter")
    result = await add_stamp(session, b, customer, "code")
    await session.commit()
    return {**result, "new_member": created}


@router.post("/public/{slug}/claim")
async def claim_receipt(slug: str, payload: ClaimIn, request: Request, session: AsyncSession = Depends(get_session)):
    """Receipt QR: the customer enters the bill number, which links the POS bill to them."""
    b = await _business(session, slug)
    _need_contact(payload, phone_required=True)
    await _limit(b, request, "public_claim", payload.phone)
    bill = payload.bill_ref.strip()
    customer, created = await find_or_create_customer(session, b, phone=payload.phone, email=payload.email, name=payload.name, placement="receipt")
    await record_consents(session, b, customer, payload.consents, "receipt")

    rc, v = models.ReceiptClaim, models.Visit
    existing = await session.scalar(select(rc).where(rc.business_id == b.id, func.lower(rc.bill_ref) == bill.lower()))
    if existing and existing.customer_id != customer.id:
        await session.commit()
        raise HTTPException(status_code=409, detail="This bill has already been claimed")
    visit = await session.scalar(select(v).where(v.business_id == b.id, func.lower(v.external_ref) == bill.lower())
                                 .order_by(v.visited_at.desc()).limit(1))
    if visit and visit.customer_id and visit.customer_id != customer.id:
        await session.commit()
        raise HTTPException(status_code=409, detail="This bill has already been claimed")
    claim = existing or models.ReceiptClaim(business_id=b.id, customer_id=customer.id, bill_ref=bill)
    session.add(claim)
    stamp = None
    if visit:
        visit.customer_id = customer.id
        claim.matched_visit_id, claim.matched_at = visit.id, now()
        cfg = settings_of(b)["stamps"]
        if cfg["enabled"] and cfg["claim_gives_stamp"]:
            try:
                stamp = await add_stamp(session, b, customer, "claim", visit.visited_at.astimezone(SG).date())
            except HTTPException:
                stamp = None  # already stamped that day
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="This bill has already been claimed")
    return {
        "status": "matched" if visit else "pending", "new_member": created, "stamp": stamp,
        "bill": {"amount": float(visit.amount) if visit and visit.amount is not None else None,
                 "visited_at": visit.visited_at if visit else None},
    }


@router.post("/public/{slug}/feedback", status_code=201)
async def leave_feedback(slug: str, payload: FeedbackIn, request: Request, session: AsyncSession = Depends(get_session)):
    """Private feedback. Leaving contact details can earn a reward; reviews on Google are never rewarded."""
    b = await _business(session, slug)
    await _limit(b, request, "public_feedback", payload.phone or payload.email)
    customer = None
    if payload.phone or payload.email:
        customer, _ = await find_or_create_customer(session, b, phone=payload.phone, email=payload.email, name=payload.name, placement="feedback")
        await record_consents(session, b, customer, payload.consents, "feedback")
    outlet_id = payload.outlet_id
    if outlet_id and not await session.scalar(select(models.Outlet.id).where(models.Outlet.id == outlet_id, models.Outlet.business_id == b.id)):
        outlet_id = None
    session.add(models.Feedback(business_id=b.id, outlet_id=outlet_id, customer_id=customer.id if customer else None,
                                rating=payload.rating, comment=(payload.comment or "").strip() or None))
    voucher = None
    cfg = settings_of(b)["feedback_reward"]
    if customer and cfg["enabled"]:
        recent = await session.scalar(select(models.Voucher.id).where(
            models.Voucher.customer_id == customer.id, models.Voucher.kind == "feedback",
            models.Voucher.created_at > now() - timedelta(days=30)))
        if not recent:
            voucher = await offers.issue(session, b.id, customer.id, cfg, "feedback")
            await session.flush()
            await deliver_voucher(session, b, customer, voucher, f"Thanks for your feedback, from {b.name}!", payload.consents)
    await session.commit()
    return {"thanks": True, "voucher": offers.voucher_out(voucher) if voucher else None}


@router.get("/public/voucher/{token}")
async def public_voucher(token: str, session: AsyncSession = Depends(get_session)):
    v = await session.scalar(select(models.Voucher).where(models.Voucher.token == token))
    if v is None:
        raise HTTPException(status_code=404, detail="Voucher not found")
    b = await session.get(models.Business, v.business_id)
    out = offers.voucher_out(v)
    return {k: out[k] for k in ("code", "title", "status", "expires_at", "min_spend", "redeemed_at")} | {"business_name": b.name}


# --- WhatsApp opt-in (Meta webhook) ------------------------------------------

@router.get("/webhooks/whatsapp")
async def whatsapp_verify(hub_mode: str = Query(None, alias="hub.mode"), hub_token: str = Query(None, alias="hub.verify_token"),
                          hub_challenge: str = Query(None, alias="hub.challenge")):
    expected = os.environ.get("WHATSAPP_VERIFY_TOKEN")
    if hub_mode == "subscribe" and expected and hmac.compare_digest(hub_token or "", expected):
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verification failed")


def valid_signature(secret: str, body: bytes, header: Optional[str]) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), expected)


@router.post("/webhooks/whatsapp")
async def whatsapp_incoming(request: Request, session: AsyncSession = Depends(get_session)):
    """A customer messaged the restaurant's WhatsApp, e.g. "VOUCHER" from the table QR code.
    Their number and opt-in arrive with no form: we add them and reply with the voucher."""
    body = await request.body()
    secret = os.environ.get("WHATSAPP_APP_SECRET")
    if secret and not valid_signature(secret, body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status_code=401, detail="Bad signature")
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    handled = 0
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            phone_id = value.get("metadata", {}).get("phone_number_id")
            if not phone_id:
                continue
            b = await session.scalar(select(models.Business).where(
                models.Business.settings["whatsapp"]["phone_number_id"].astext == str(phone_id)))
            if b is None:
                continue
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            keyword = settings_of(b)["whatsapp"]["keyword"].lower()
            for msg in value.get("messages", []):
                text = (msg.get("text") or {}).get("body", "")
                if text.strip().upper() in ("STOP", "UNSUBSCRIBE"):
                    handled += await _opt_out(session, b, msg.get("from"), text)
                    continue
                if keyword not in text.lower():
                    continue
                try:
                    phone = normalize_phone("+" + msg["from"])
                except (ValueError, KeyError):
                    continue
                customer, _ = await find_or_create_customer(session, b, phone=phone, name=names.get(msg.get("from")), placement="whatsapp")
                await record_consents(session, b, customer, ["whatsapp"], "whatsapp",
                                      evidence=f'Messaged "{text[:100]}" to {b.name} on WhatsApp')
                cfg = settings_of(b)["welcome_offer"]
                had = await session.scalar(select(models.Voucher.id).where(models.Voucher.customer_id == customer.id, models.Voucher.kind == "welcome"))
                if cfg["enabled"] and not had:
                    voucher = await offers.issue(session, b.id, customer.id, cfg, "welcome")
                    await session.flush()
                    await deliver_voucher(session, b, customer, voucher, f"Welcome to {b.name}!", ["whatsapp"])
                else:
                    await messaging.send(session, b.id, "whatsapp", phone, f"Thanks for messaging {b.name}! You're on our list.",
                                         customer_id=customer.id)
                handled += 1
    await session.commit()
    return {"handled": handled}


async def _opt_out(session, b, sender, text) -> int:
    """"STOP" on WhatsApp withdraws WhatsApp marketing consent."""
    try:
        phone = normalize_phone("+" + str(sender))
    except ValueError:
        return 0
    c = await session.scalar(select(models.Customer).where(models.Customer.business_id == b.id, models.Customer.phone == phone))
    if c is None:
        return 0
    session.add(models.CustomerConsent(business_id=b.id, customer_id=c.id, channel="whatsapp", status="withdrawn",
                                       source="whatsapp", evidence=f'Replied "{text[:20]}" on WhatsApp'))
    await messaging.send(session, b.id, "whatsapp", phone, f"You won't get offers from {b.name} on WhatsApp any more.", customer_id=c.id)
    return 1


# --- Workspace: settings and activity ----------------------------------------

class OfferSettings(offers.Offer):
    enabled: bool = True


class StampSettings(BaseModel):
    enabled: bool = True
    target: int = Field(ge=2, le=20)
    claim_gives_stamp: bool = True
    reward: offers.Offer


class WhatsAppSettings(BaseModel):
    number: Optional[str] = Field(default=None, max_length=30)
    keyword: str = Field(default="VOUCHER", min_length=2, max_length=30)
    phone_number_id: Optional[str] = Field(default=None, max_length=40)


class SettingsIn(BaseModel):
    welcome_offer: Optional[OfferSettings] = None
    consent_text: Optional[str] = Field(default=None, min_length=10, max_length=500)
    stamps: Optional[StampSettings] = None
    feedback_reward: Optional[OfferSettings] = None
    whatsapp: Optional[WhatsAppSettings] = None


def _settings_out(b: models.Business) -> dict:
    # Only the capture settings: business.settings also holds other modules' data, such as WiFi controller passwords
    cfg = {k: v for k, v in settings_of(b).items() if k in DEFAULT_SETTINGS}
    return {"public_slug": b.public_slug, "settings": cfg, "consent_text_preview": consent_text(b),
            "stamp_code_today": stamp_code(b.id, today_sg())}


@router.get("/capture/settings")
async def get_settings(user: models.User = Depends(manager_only)):
    return _settings_out(user.business)


@router.put("/capture/settings")
async def put_settings(payload: SettingsIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    phone_id = payload.whatsapp and payload.whatsapp.phone_number_id
    if phone_id and await session.scalar(select(models.Business.id).where(
            models.Business.id != b.id, models.Business.settings["whatsapp"]["phone_number_id"].astext == phone_id)):
        raise HTTPException(status_code=409, detail="This WhatsApp number is already connected to another business")
    changes = json.loads(payload.model_dump_json(exclude_none=True))
    await offers.check_outlets(session, b.id, changes.get("welcome_offer"), changes.get("feedback_reward"),
                               (changes.get("stamps") or {}).get("reward"))
    b.settings = _merge(b.settings or {}, changes)
    await session.commit()
    return _settings_out(b)


@router.get("/capture/summary")
async def capture_summary(days: int = 30, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    since = now() - timedelta(days=max(1, min(days, 365)))
    bid = user.business_id
    c, v, s, f = models.Customer, models.Voucher, models.Stamp, models.Feedback
    placement = func.coalesce(c.signup_placement, "other").label("placement")
    by_placement = dict((await session.execute(
        select(placement, func.count()).where(c.business_id == bid, c.created_at > since)
        .group_by(placement))).all())
    vouchers = (await session.execute(select(
        func.count().filter(v.created_at > since), func.count().filter(v.redeemed_at > since))
        .where(v.business_id == bid))).one()
    stamps = await session.scalar(select(func.count()).where(s.business_id == bid, s.created_at > since))
    fb = (await session.execute(select(func.count(), func.avg(f.rating)).where(f.business_id == bid, f.created_at > since))).one()
    return {"days": days, "new_customers_by_placement": by_placement, "new_customers": sum(by_placement.values()),
            "vouchers_issued": vouchers[0], "vouchers_redeemed": vouchers[1], "stamps": stamps,
            "feedback": {"count": fb[0], "average": round(float(fb[1]), 2) if fb[1] is not None else None}}


@router.get("/feedback")
async def list_feedback(limit: int = 100, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    f, c, o = models.Feedback, models.Customer, models.Outlet
    rows = await session.execute(
        select(f, c.full_name, c.phone, o.name).outerjoin(c, c.id == f.customer_id).outerjoin(o, o.id == f.outlet_id)
        .where(f.business_id == user.business_id).order_by(f.created_at.desc()).limit(max(1, min(limit, 500))))
    return [{"id": x.id, "rating": x.rating, "comment": x.comment, "created_at": x.created_at, "customer_id": x.customer_id,
             "customer": name or phone, "outlet": outlet} for x, name, phone, outlet in rows]


@router.get("/vouchers")
async def list_vouchers(status: Optional[Literal["active", "redeemed", "expired"]] = None, limit: int = 100,
                        user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    v, c = models.Voucher, models.Customer
    q = select(v, c.full_name, c.phone).join(c, c.id == v.customer_id).where(v.business_id == user.business_id)
    t = now()
    if status == "redeemed":
        q = q.where(v.redeemed_at.is_not(None))
    elif status == "expired":
        q = q.where(v.redeemed_at.is_(None), v.expires_at <= t)
    elif status == "active":
        q = q.where(v.redeemed_at.is_(None), v.expires_at > t)
    rows = await session.execute(q.order_by(v.created_at.desc()).limit(max(1, min(limit, 500))))
    return [offers.voucher_out(x) | {"customer": name or phone} for x, name, phone in rows]


@router.get("/messages")
async def list_messages(limit: int = 100, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    m, c = models.OutboundMessage, models.Customer
    rows = await session.execute(select(m, c.full_name).outerjoin(c, c.id == m.customer_id)
                                 .where(m.business_id == user.business_id).order_by(m.created_at.desc()).limit(max(1, min(limit, 500))))
    return [{"id": x.id, "channel": x.channel, "to": x.to, "body": x.body, "status": x.status, "provider": x.provider,
             "error": x.error, "cost": float(x.cost), "campaign_id": x.campaign_id, "customer": name, "created_at": x.created_at}
            for x, name in rows]
