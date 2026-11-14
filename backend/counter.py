"""The counter screen: staff record a visit with the bill amount, redeem a voucher and add a stamp,
in a few seconds, for any customer. Available to every role, including staff."""
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import current_user, now
from capture import add_stamp, find_or_create_customer, settings_of, stamp_code, stamp_progress, today_sg
from crm import normalize_phone
from db import get_session
import models
import offers

router = APIRouter(prefix="/counter", tags=["counter"])


class VisitIn(BaseModel):
    phone: Optional[str] = Field(default=None, max_length=40)
    name: Optional[str] = Field(default=None, max_length=120)
    amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    party_size: Optional[int] = Field(default=None, ge=1, le=500)
    bill_ref: Optional[str] = Field(default=None, max_length=100)
    voucher_code: Optional[str] = Field(default=None, max_length=20)
    add_stamp: bool = False
    outlet_id: Optional[uuid.UUID] = None

    @field_validator("phone", "name", "bill_ref", "voucher_code", mode="before")
    @classmethod
    def blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("phone")
    @classmethod
    def phone_e164(cls, v):
        return normalize_phone(v) if v else v


async def _voucher(session, business_id, code) -> models.Voucher:
    v = await session.scalar(select(models.Voucher).where(
        models.Voucher.business_id == business_id, models.Voucher.code == offers.normalize_code(code)))
    if v is None:
        raise HTTPException(status_code=404, detail="No voucher with this code")
    return v


async def _outlet_id(session, business_id, outlet_id) -> uuid.UUID:
    q = select(models.Outlet.id).where(models.Outlet.business_id == business_id, models.Outlet.archived_at.is_(None))
    found = await session.scalar(q.where(models.Outlet.id == outlet_id) if outlet_id else q.order_by(models.Outlet.created_at).limit(1))
    if found is None:
        raise HTTPException(status_code=422, detail="Unknown outlet" if outlet_id else "Add an outlet first")
    return found


@router.get("/today")
async def today(user: models.User = Depends(current_user)):
    cfg = settings_of(user.business)["stamps"]
    return {"stamp_code": stamp_code(user.business_id, today_sg()) if cfg["enabled"] else None,
            "stamps_enabled": cfg["enabled"], "stamp_target": cfg["target"], "public_slug": user.business.public_slug}


@router.get("/lookup")
async def lookup(phone: str, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    try:
        phone = normalize_phone(phone)
    except ValueError:
        raise HTTPException(status_code=422, detail="Enter a valid phone number")
    c = await session.scalar(select(models.Customer).where(models.Customer.business_id == user.business_id, models.Customer.phone == phone))
    if c is None:
        return {"found": False, "phone": phone}
    t = now()
    vouchers = await session.scalars(select(models.Voucher).where(
        models.Voucher.customer_id == c.id, models.Voucher.redeemed_at.is_(None), models.Voucher.expires_at > t)
        .order_by(models.Voucher.expires_at))
    visit_count = await session.scalar(select(func.count()).where(models.Visit.customer_id == c.id))
    cfg = settings_of(user.business)["stamps"]
    return {"found": True, "phone": phone, "customer": {"id": c.id, "name": c.full_name, "visit_count": visit_count},
            "vouchers": [offers.voucher_out(v) for v in vouchers],
            "stamps": await stamp_progress(session, c.id, cfg["target"]) if cfg["enabled"] else None}


@router.get("/vouchers/{code}")
async def check_voucher(code: str, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    v = await _voucher(session, user.business_id, code)
    c = await session.get(models.Customer, v.customer_id)
    return offers.voucher_out(v) | {"customer": {"id": c.id, "name": c.full_name, "phone": c.phone}}


@router.post("/visit", status_code=201)
async def record(payload: VisitIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    b = user.business
    voucher = await _voucher(session, b.id, payload.voucher_code) if payload.voucher_code else None
    outlet_id = await _outlet_id(session, b.id, payload.outlet_id)

    # Who is this? The voucher's owner, or the phone number entered
    customer = None
    if voucher:
        customer = await session.get(models.Customer, voucher.customer_id)
        if payload.phone and customer.phone and customer.phone != payload.phone:
            raise HTTPException(status_code=422, detail="This voucher belongs to a different customer")
    elif payload.phone:
        customer, _ = await find_or_create_customer(session, b, phone=payload.phone, name=payload.name, placement="staff")
    if customer is None and (payload.add_stamp or payload.voucher_code):
        raise HTTPException(status_code=422, detail="Enter the customer's mobile number")

    if voucher:
        try:
            offers.check_redeemable(voucher, payload.amount, outlet_id)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    visit = models.Visit(
        id=uuid.uuid4(), business_id=b.id, outlet_id=outlet_id, customer_id=customer.id if customer else None,
        visited_at=now(), amount=payload.amount, party_size=payload.party_size, source="staff_entry",
        external_ref=payload.bill_ref, dedupe_key=None, recorded_by_user_id=user.id,
    )
    session.add(visit)
    await session.flush()
    if voucher:
        voucher.redeemed_at, voucher.redeemed_visit_id, voucher.redeemed_by_user_id = now(), visit.id, user.id
        voucher.discount_given = offers.discount_given(voucher, payload.amount)

    stamp = None
    if payload.add_stamp and settings_of(b)["stamps"]["enabled"]:
        try:
            stamp = await add_stamp(session, b, customer, "staff")
        except HTTPException:
            stamp = {"already_today": True}
    await session.commit()
    return {
        "visit_id": visit.id,
        "customer": {"id": customer.id, "name": customer.full_name, "phone": customer.phone} if customer else None,
        "voucher": offers.voucher_out(voucher) if voucher else None,
        "stamp": stamp,
    }
