import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Literal, Optional

import phonenumbers
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth import current_user
from db import get_session
import models

router = APIRouter(tags=["crm"])

DEFAULT_PHONE_REGION = "SG"
# Segment thresholds, measured from a customer's last visit (or sign-up, if they have no visits)
ACTIVE_DAYS = 30
LOST_DAYS = 90
VIP_VISITS = 10
SEGMENTS = ("New", "Regular", "VIP", "At Risk", "Lost")

AcquisitionChannel = Literal[models.ACQUISITION_CHANNELS]  # type: ignore[valid-type]
ConsentChannel = Literal["whatsapp", "sms", "email"]


# --- Helpers -----------------------------------------------------------------

def normalize_phone(raw: str) -> str:
    """Return the number in E.164 (+6591234567). Local numbers are read as Singapore."""
    try:
        parsed = phonenumbers.parse(raw, DEFAULT_PHONE_REGION)
    except phonenumbers.NumberParseException:
        raise ValueError("Enter a valid phone number")
    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Enter a valid phone number")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def _blank_to_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _clean_tags(v: List[str]) -> List[str]:
    out = [t.strip() for t in v if t and t.strip()]
    if any(len(t) > 60 for t in out):
        raise ValueError("Tags must be 60 characters or fewer")
    return out


async def _get_customer(session: AsyncSession, business_id: uuid.UUID, customer_id: uuid.UUID) -> models.Customer:
    customer = await session.scalar(
        select(models.Customer).where(
            models.Customer.id == customer_id, models.Customer.business_id == business_id
        )
    )
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


async def _ensure_unique_contact(session, business_id, phone, email, exclude_id=None):
    for column, value, label in ((models.Customer.phone, phone, "phone number"), (models.Customer.email, email, "email")):
        if value is None:
            continue
        q = select(models.Customer.id).where(models.Customer.business_id == business_id, column == value)
        if exclude_id is not None:
            q = q.where(models.Customer.id != exclude_id)
        if await session.scalar(q):
            raise HTTPException(status_code=409, detail=f"A customer with this {label} already exists")


async def _set_tags(session, business_id, customer_id, names: List[str]) -> None:
    # De-duplicate case-insensitively, keeping the first spelling given
    wanted = {}
    for n in names:
        wanted.setdefault(n.lower(), n)
    existing = {}
    if wanted:
        rows = await session.scalars(
            select(models.Tag).where(
                models.Tag.business_id == business_id, func.lower(models.Tag.name).in_(list(wanted))
            )
        )
        existing = {t.name.lower(): t for t in rows}
    tags = []
    for key, name in wanted.items():
        tag = existing.get(key)
        if tag is None:
            tag = models.Tag(business_id=business_id, name=name)
            session.add(tag)
        tags.append(tag)
    await session.flush()
    await session.execute(delete(models.CustomerTag).where(models.CustomerTag.customer_id == customer_id))
    session.add_all(
        models.CustomerTag(business_id=business_id, customer_id=customer_id, tag_id=t.id) for t in tags
    )


def _customer_rows(business_id: uuid.UUID):
    """Customers with visit stats and segment, as a subquery."""
    v = models.Visit
    stats = (
        select(
            v.customer_id.label("customer_id"),
            func.count().label("visit_count"),
            func.coalesce(func.sum(v.amount), 0).label("total_spent"),
            func.max(v.visited_at).label("last_visit_at"),
        )
        .where(v.business_id == business_id, v.customer_id.is_not(None))
        .group_by(v.customer_id)
        .subquery()
    )
    c = models.Customer
    visit_count = func.coalesce(stats.c.visit_count, 0)
    last_activity = func.coalesce(stats.c.last_visit_at, c.created_at)
    now = datetime.now(timezone.utc)
    segment = case(
        (last_activity < now - timedelta(days=LOST_DAYS), "Lost"),
        (last_activity < now - timedelta(days=ACTIVE_DAYS), "At Risk"),
        (visit_count <= 1, "New"),
        (visit_count >= VIP_VISITS, "VIP"),
        else_="Regular",
    )
    return (
        select(
            c.id, c.full_name, c.phone, c.email, c.pos_customer_ref, c.acquisition_channel, c.created_at,
            visit_count.label("visit_count"),
            func.coalesce(stats.c.total_spent, 0).label("total_spent"),
            stats.c.last_visit_at,
            segment.label("segment"),
        )
        .outerjoin(stats, stats.c.customer_id == c.id)
        .where(c.business_id == business_id)
        .subquery()
    )


async def _tags_for(session, customer_ids) -> dict:
    if not customer_ids:
        return {}
    rows = await session.execute(
        select(models.CustomerTag.customer_id, models.Tag.name)
        .join(models.Tag, models.Tag.id == models.CustomerTag.tag_id)
        .where(models.CustomerTag.customer_id.in_(customer_ids))
        .order_by(models.Tag.name)
    )
    out = {}
    for cid, name in rows:
        out.setdefault(cid, []).append(name)
    return out


def _row_out(r, tags) -> dict:
    total = float(r.total_spent or 0)
    return {
        "id": r.id, "full_name": r.full_name, "phone": r.phone, "email": r.email, "pos_customer_ref": r.pos_customer_ref,
        "acquisition_channel": r.acquisition_channel, "created_at": r.created_at,
        "visit_count": r.visit_count, "total_spent": total,
        "avg_spent": round(total / r.visit_count, 2) if r.visit_count else None,
        "last_visit_at": r.last_visit_at, "segment": r.segment, "tags": tags,
    }


# --- Schemas -----------------------------------------------------------------

class CustomerIn(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    birthday: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    acquisition_channel: Optional[AcquisitionChannel] = None
    tags: List[str] = Field(default_factory=list, max_length=20)
    # Channels the customer agreed to receive marketing on, recorded at creation
    consents: List[ConsentChannel] = Field(default_factory=list)

    @field_validator("full_name", "phone", "email", "notes", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        return _blank_to_none(v)

    @field_validator("phone")
    @classmethod
    def phone_e164(cls, v):
        return normalize_phone(v) if v else v

    @field_validator("email")
    @classmethod
    def email_lower(cls, v):
        return v.lower() if v else v

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v):
        return _clean_tags(v)

    @model_validator(mode="after")
    def has_contact(self):
        if not self.phone and not self.email:
            raise ValueError("Add a phone number or an email")
        return self


class CustomerUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    birthday: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    acquisition_channel: Optional[AcquisitionChannel] = None
    tags: Optional[List[str]] = Field(default=None, max_length=20)

    @field_validator("full_name", "phone", "email", "notes", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        return _blank_to_none(v)

    @field_validator("phone")
    @classmethod
    def phone_e164(cls, v):
        return normalize_phone(v) if v else v

    @field_validator("email")
    @classmethod
    def email_lower(cls, v):
        return v.lower() if v else v

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v):
        return _clean_tags(v) if v is not None else v


class VisitIn(BaseModel):
    visited_at: Optional[datetime] = None
    amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    party_size: Optional[int] = Field(default=None, ge=1, le=500)
    outlet_id: Optional[uuid.UUID] = None
    external_ref: Optional[str] = Field(default=None, max_length=100)

    @field_validator("external_ref", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        return _blank_to_none(v)


class ConsentIn(BaseModel):
    channel: ConsentChannel
    status: Literal["granted", "withdrawn"]
    evidence: Optional[str] = Field(default=None, max_length=1000)


class CustomerRow(BaseModel):
    id: uuid.UUID
    full_name: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    pos_customer_ref: Optional[str]
    acquisition_channel: Optional[str]
    created_at: datetime
    visit_count: int
    total_spent: float
    avg_spent: Optional[float]
    last_visit_at: Optional[datetime]
    segment: str
    tags: List[str]


class CustomerPage(BaseModel):
    items: List[CustomerRow]
    total: int


class ConsentState(BaseModel):
    status: str
    source: str
    captured_at: datetime


class VisitOut(BaseModel):
    id: uuid.UUID
    outlet_id: uuid.UUID
    outlet_name: str
    visited_at: datetime
    amount: Optional[float]
    currency: str
    party_size: Optional[int]
    source: str
    external_ref: Optional[str]


class CustomerDetail(CustomerRow):
    birthday: Optional[date]
    notes: Optional[str]
    consents: dict[str, ConsentState]
    visits: List[VisitOut]


class CustomerSummary(BaseModel):
    total: int
    returning_rate: Optional[float]
    avg_lifetime_spend: Optional[float]
    at_risk: int
    segments: dict[str, int]


class OutletOut(BaseModel):
    id: uuid.UUID
    name: str


# --- Detail loader -----------------------------------------------------------

async def _detail(session, business_id, customer_id) -> dict:
    rows = _customer_rows(business_id)
    r = (await session.execute(select(rows).where(rows.c.id == customer_id))).one_or_none()
    if r is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer = await _get_customer(session, business_id, customer_id)
    tags = await _tags_for(session, [customer_id])

    cc = models.CustomerConsent
    consents = await session.scalars(
        select(cc).where(cc.customer_id == customer_id)
        .order_by(cc.channel, cc.captured_at.desc()).distinct(cc.channel)
    )
    visits = await session.execute(
        select(models.Visit, models.Outlet.name)
        .join(models.Outlet, models.Outlet.id == models.Visit.outlet_id)
        .where(models.Visit.customer_id == customer_id, models.Visit.business_id == business_id)
        .order_by(models.Visit.visited_at.desc())
        .limit(50)
    )
    return {
        **_row_out(r, tags.get(customer_id, [])),
        "birthday": customer.birthday,
        "notes": customer.notes,
        "consents": {c.channel: {"status": c.status, "source": c.source, "captured_at": c.captured_at} for c in consents},
        "visits": [
            {
                "id": v.id, "outlet_id": v.outlet_id, "outlet_name": name, "visited_at": v.visited_at,
                "amount": float(v.amount) if v.amount is not None else None, "currency": v.currency,
                "party_size": v.party_size, "source": v.source, "external_ref": v.external_ref,
            }
            for v, name in visits
        ],
    }


# --- Routes ------------------------------------------------------------------

@router.get("/outlets", response_model=List[OutletOut])
async def list_outlets(user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = await session.scalars(
        select(models.Outlet).where(models.Outlet.business_id == user.business_id).order_by(models.Outlet.created_at)
    )
    return [{"id": o.id, "name": o.name} for o in rows]


@router.get("/tags", response_model=List[str])
async def list_tags(user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = await session.scalars(
        select(models.Tag.name).where(models.Tag.business_id == user.business_id).order_by(models.Tag.name)
    )
    return list(rows)


@router.get("/customers/summary", response_model=CustomerSummary)
async def customer_summary(user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = _customer_rows(user.business_id)
    visited = rows.c.visit_count >= 1
    r = (await session.execute(select(
        func.count().label("total"),
        func.count().filter(visited).label("visited"),
        func.count().filter(rows.c.visit_count >= 2).label("returning"),
        func.avg(rows.c.total_spent).filter(visited).label("avg_spend"),
    ))).one()
    seg_counts = dict((await session.execute(select(rows.c.segment, func.count()).group_by(rows.c.segment))).all())
    return {
        "total": r.total,
        "returning_rate": round(r.returning / r.visited * 100, 1) if r.visited else None,
        "avg_lifetime_spend": round(float(r.avg_spend), 2) if r.avg_spend is not None else None,
        "at_risk": seg_counts.get("At Risk", 0),
        "segments": {s: seg_counts.get(s, 0) for s in SEGMENTS},
    }


@router.get("/customers", response_model=CustomerPage)
async def list_customers(
    q: Optional[str] = None,
    segment: Optional[Literal[SEGMENTS]] = None,  # type: ignore[valid-type]
    limit: int = 50,
    offset: int = 0,
    user: models.User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if limit < 1 or limit > 200 or offset < 0:
        raise HTTPException(status_code=400, detail="limit must be 1-200 and offset 0 or more")
    rows = _customer_rows(user.business_id)
    query = select(rows)
    if segment:
        query = query.where(rows.c.segment == segment)
    if q and q.strip():
        term = f"%{q.strip()}%"
        conds = [rows.c.full_name.ilike(term), rows.c.email.ilike(term), rows.c.pos_customer_ref.ilike(term)]
        digits = "".join(ch for ch in q if ch.isdigit())
        if digits:
            conds.append(rows.c.phone.like(f"%{digits}%"))
        query = query.where(or_(*conds))

    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    result = await session.execute(
        query.order_by(rows.c.last_visit_at.desc().nulls_last(), rows.c.created_at.desc()).limit(limit).offset(offset)
    )
    page = result.all()
    tags = await _tags_for(session, [r.id for r in page])
    return {"items": [_row_out(r, tags.get(r.id, [])) for r in page], "total": total}


@router.post("/customers", response_model=CustomerDetail, status_code=201)
async def create_customer(payload: CustomerIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    bid = user.business_id
    await _ensure_unique_contact(session, bid, payload.phone, payload.email)
    customer = models.Customer(
        business_id=bid,
        **payload.model_dump(include={"full_name", "phone", "email", "birthday", "notes", "acquisition_channel"}),
    )
    session.add(customer)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A customer with this phone number or email already exists")
    await _set_tags(session, bid, customer.id, payload.tags)
    session.add_all(
        models.CustomerConsent(
            business_id=bid, customer_id=customer.id, channel=ch, status="granted",
            source="staff_entry", captured_by_user_id=user.id,
        )
        for ch in dict.fromkeys(payload.consents)
    )
    await session.commit()
    return await _detail(session, bid, customer.id)


@router.get("/customers/{customer_id}", response_model=CustomerDetail)
async def get_customer(customer_id: uuid.UUID, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    return await _detail(session, user.business_id, customer_id)


@router.patch("/customers/{customer_id}", response_model=CustomerDetail)
async def update_customer(customer_id: uuid.UUID, payload: CustomerUpdate, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    bid = user.business_id
    customer = await _get_customer(session, bid, customer_id)
    changes = payload.model_dump(exclude_unset=True)
    tags = changes.pop("tags", None)

    phone = changes.get("phone", customer.phone)
    email = changes.get("email", customer.email)
    if not phone and not email and not customer.pos_customer_ref:
        raise HTTPException(status_code=422, detail="Add a phone number or an email")
    await _ensure_unique_contact(session, bid, changes.get("phone"), changes.get("email"), exclude_id=customer_id)

    for key, value in changes.items():
        setattr(customer, key, value)
    if tags is not None:
        await _set_tags(session, bid, customer_id, tags)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A customer with this phone number or email already exists")
    return await _detail(session, bid, customer_id)


@router.delete("/customers/{customer_id}", status_code=204)
async def delete_customer(customer_id: uuid.UUID, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """PDPA erasure: visits are kept (for revenue history) but unlinked from the customer."""
    if user.role not in ("owner", "manager"):
        raise HTTPException(status_code=403, detail="Only owners and managers can delete customers")
    customer = await _get_customer(session, user.business_id, customer_id)
    await session.execute(
        update(models.Visit)
        .where(models.Visit.business_id == user.business_id, models.Visit.customer_id == customer_id)
        .values(customer_id=None)
    )
    await session.delete(customer)
    await session.commit()


@router.post("/customers/{customer_id}/visits", response_model=CustomerDetail, status_code=201)
async def record_visit(customer_id: uuid.UUID, payload: VisitIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    bid = user.business_id
    await _get_customer(session, bid, customer_id)

    now = datetime.now(timezone.utc)
    visited_at = payload.visited_at or now
    if visited_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="visited_at must include a timezone")
    if visited_at > now + timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="Visit time can't be in the future")

    outlet_q = select(models.Outlet.id).where(models.Outlet.business_id == bid)
    if payload.outlet_id:
        outlet_id = await session.scalar(outlet_q.where(models.Outlet.id == payload.outlet_id))
        if outlet_id is None:
            raise HTTPException(status_code=422, detail="Unknown outlet")
    else:
        outlet_id = await session.scalar(outlet_q.order_by(models.Outlet.created_at).limit(1))
        if outlet_id is None:
            raise HTTPException(status_code=422, detail="Add an outlet first")

    session.add(models.Visit(
        business_id=bid, outlet_id=outlet_id, customer_id=customer_id, visited_at=visited_at,
        amount=payload.amount, party_size=payload.party_size, source="staff_entry",
        external_ref=payload.external_ref, recorded_by_user_id=user.id,
    ))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A visit with this bill number is already recorded")
    return await _detail(session, bid, customer_id)


@router.post("/customers/{customer_id}/consents", response_model=CustomerDetail, status_code=201)
async def record_consent(customer_id: uuid.UUID, payload: ConsentIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    bid = user.business_id
    await _get_customer(session, bid, customer_id)
    session.add(models.CustomerConsent(
        business_id=bid, customer_id=customer_id, channel=payload.channel, status=payload.status,
        source="staff_entry", evidence=payload.evidence, captured_by_user_id=user.id,
    ))
    await session.commit()
    return await _detail(session, bid, customer_id)
