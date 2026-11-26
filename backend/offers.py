"""Vouchers: codes, issuing, redemption rules and the value of the discount given."""
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models

# No 0/O, 1/I/L: codes are read aloud and typed at a busy counter
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
SG = ZoneInfo("Asia/Singapore")
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class Offer(BaseModel):
    """What a voucher gives: a percentage off, an amount off, or a free item."""
    title: str = Field(min_length=1, max_length=160)
    discount_type: Literal["percent", "amount", "item"]
    discount_value: Optional[Decimal] = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    item_text: Optional[str] = Field(default=None, max_length=120)
    min_spend: Optional[Decimal] = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    expiry_days: int = Field(default=30, ge=1, le=365)
    outlet_id: Optional[uuid.UUID] = None
    # Quiet-hours offers: only on these weekdays (0 = Monday) and/or between these times, Singapore time
    valid_days: Optional[List[int]] = Field(default=None, max_length=7)
    valid_from: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    valid_to: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @model_validator(mode="after")
    def check_value(self):
        if self.valid_days is not None and (not self.valid_days or any(d not in range(7) for d in self.valid_days)):
            raise ValueError("Pick at least one day")
        if (self.valid_from is None) != (self.valid_to is None):
            raise ValueError("Set both the start and end time, or neither")
        if self.valid_from and self.valid_from >= self.valid_to:
            raise ValueError("The end time must be after the start time")
        if self.discount_type == "percent" and not (self.discount_value and 0 < self.discount_value < 100):
            raise ValueError("A percentage discount needs a value between 1 and 99")
        if self.discount_type == "amount" and not (self.discount_value and self.discount_value > 0):
            raise ValueError("An amount discount needs a value above 0")
        return self


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def now() -> datetime:
    return datetime.now(timezone.utc)


def status(v: models.Voucher, at: Optional[datetime] = None) -> str:
    if v.redeemed_at:
        return "redeemed"
    return "expired" if v.expires_at <= (at or now()) else "active"


def discount_given(v: models.Voucher, amount_paid: Optional[Decimal]) -> Optional[Decimal]:
    """Value of the discount, given the amount the customer actually paid after it.

    10% off and S$90 paid means the bill was S$100, so the discount was S$10.
    Free items have no known value, so they count as None.
    """
    if v.discount_type == "amount":
        return Decimal(v.discount_value)
    if v.discount_type == "percent" and amount_paid is not None:
        pct = Decimal(v.discount_value)
        return (Decimal(amount_paid) * pct / (100 - pct)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return None


def valid_times_of(o: "Offer") -> Optional[dict]:
    if o.valid_days is None and o.valid_from is None:
        return None
    return {"days": sorted(set(o.valid_days)) if o.valid_days is not None else None, "from": o.valid_from, "to": o.valid_to}


def describe_times(t: Optional[dict]) -> str:
    """e.g. 'Mon-Thu 14:00-17:00'"""
    if not t:
        return ""
    days = t.get("days")
    if days and days == list(range(days[0], days[-1] + 1)) and len(days) > 2:
        d = f"{DAY_NAMES[days[0]]}-{DAY_NAMES[days[-1]]}"
    else:
        d = ", ".join(DAY_NAMES[x] for x in days) if days else ""
    h = f"{t['from']}-{t['to']}" if t.get("from") else ""
    return " ".join(x for x in (d, h) if x)


def check_times(t: Optional[dict], at: datetime) -> None:
    if not t:
        return
    local = at.astimezone(SG)
    ok_day = t.get("days") is None or local.weekday() in t["days"]
    ok_time = not t.get("from") or t["from"] <= local.strftime("%H:%M") < t["to"]
    if not (ok_day and ok_time):
        raise ValueError(f"This voucher is only valid {describe_times(t)}")


def check_redeemable(v: models.Voucher, amount_paid: Optional[Decimal], outlet_id: Optional[uuid.UUID], at: Optional[datetime] = None) -> None:
    """Raise ValueError with a counter-friendly message if the voucher can't be used now."""
    s = status(v, at)
    if s == "redeemed":
        raise ValueError("This voucher has already been used")
    if s == "expired":
        raise ValueError("This voucher has expired")
    if v.outlet_id and outlet_id and v.outlet_id != outlet_id:
        raise ValueError("This voucher isn't valid at this outlet")
    check_times(getattr(v, "valid_times", None), at or now())
    if v.min_spend is not None:
        if amount_paid is None:
            raise ValueError(f"Enter the bill amount: this voucher needs a minimum spend of S${v.min_spend}")
        # The minimum spend applies to the bill before the discount
        before = Decimal(amount_paid) + (discount_given(v, amount_paid) or 0)
        if before < Decimal(v.min_spend):
            raise ValueError(f"The bill must be at least S${v.min_spend} for this voucher")


def describe(offer: dict) -> str:
    """Short wording for messages, e.g. '10% off your next visit (valid 30 days)'."""
    extra = f", min spend S${offer['min_spend']}" if offer.get("min_spend") else ""
    if offer.get("valid_days") is not None or offer.get("valid_from"):
        extra += ", " + describe_times({"days": offer.get("valid_days"), "from": offer.get("valid_from"), "to": offer.get("valid_to")})
    return f"{offer['title']} (valid {offer.get('expiry_days', 30)} days{extra})"


async def check_outlets(session: AsyncSession, business_id: uuid.UUID, *offers_: Optional[dict]) -> None:
    """An offer limited to one outlet must name one of this business's own outlets."""
    for o in offers_:
        outlet_id = (o or {}).get("outlet_id")
        if outlet_id and not await session.scalar(select(models.Outlet.id).where(
                models.Outlet.id == uuid.UUID(str(outlet_id)), models.Outlet.business_id == business_id)):
            raise HTTPException(status_code=422, detail="Unknown outlet")


async def issue(session: AsyncSession, business_id: uuid.UUID, customer_id: uuid.UUID, offer: dict, kind: str,
                campaign_id: Optional[uuid.UUID] = None) -> models.Voucher:
    """Create a voucher with a code that is unique within the business. Caller commits."""
    o = Offer.model_validate(offer)
    for _ in range(10):
        code = new_code()
        taken = await session.scalar(select(models.Voucher.id).where(
            models.Voucher.business_id == business_id, models.Voucher.code == code))
        if not taken:
            break
    else:  # pragma: no cover - 31^6 codes make this practically impossible
        raise RuntimeError("Couldn't generate a unique voucher code")
    v = models.Voucher(
        id=uuid.uuid4(), business_id=business_id, customer_id=customer_id, campaign_id=campaign_id,
        code=code, token=secrets.token_urlsafe(24), kind=kind, title=o.title,
        discount_type=o.discount_type, discount_value=o.discount_value, min_spend=o.min_spend,
        outlet_id=o.outlet_id, expires_at=now() + timedelta(days=o.expiry_days), valid_times=valid_times_of(o),
    )
    session.add(v)
    return v


def voucher_out(v: models.Voucher) -> dict:
    return {
        "id": v.id, "code": v.code, "token": v.token, "kind": v.kind, "title": v.title,
        "discount_type": v.discount_type, "discount_value": float(v.discount_value) if v.discount_value is not None else None,
        "min_spend": float(v.min_spend) if v.min_spend is not None else None,
        "expires_at": v.expires_at, "redeemed_at": v.redeemed_at, "status": status(v),
        "discount_given": float(v.discount_given) if v.discount_given is not None else None,
        "valid_times": v.valid_times, "valid_times_text": describe_times(v.valid_times) or None,
        "customer_id": v.customer_id, "campaign_id": v.campaign_id, "created_at": v.created_at,
    }
