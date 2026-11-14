"""Credits (F21): a balance per restaurant for paid AI work, kept as a ledger that is never edited.

Each business gets a monthly allowance (CREDITS_MONTHLY_ALLOWANCE, added on the 1st or the first use in
a month). Cinex360 admins (ADMIN_EMAILS) can grant extra credits until online top-ups exist. Using credits
holds them first; if the paid call fails, they're refunded."""
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role, signed_in_user
from autonomy import audit, notify
from capture import SG
from db import get_session
import models

router = APIRouter(tags=["credits"])
manager_only = require_role("owner", "manager")

# What each AI action costs; text drafting is included in the plan
PRICES = {"image.enhance": 1, "image.generate": 3, "content.draft": 0, "review.draft": 0}
LABELS = {"image.enhance": "AI photo enhancement", "image.generate": "AI image", "content.draft": "Post drafts",
          "review.draft": "Review reply draft"}
LOW_BALANCE = 5


def monthly_allowance() -> int:
    return int(os.environ.get("CREDITS_MONTHLY_ALLOWANCE", "20"))


class InsufficientCredits(Exception):
    def __init__(self, needed: int, balance: int):
        super().__init__(f"This needs {needed} credit{'s' if needed != 1 else ''}; you have {balance}")
        self.needed, self.balance = needed, balance


async def balance(session, business_id) -> int:
    return int(await session.scalar(select(func.coalesce(func.sum(models.CreditEntry.delta), 0)).where(
        models.CreditEntry.business_id == business_id)))


async def _lock(session, business_id) -> None:
    """Serialise credit changes for one business (row lock on the business)."""
    await session.execute(select(models.Business.id).where(models.Business.id == business_id).with_for_update())


async def _add(session, business_id, kind: str, delta: int, *, reference=None, note=None, user_id=None) -> models.CreditEntry:
    await _lock(session, business_id)
    bal = await balance(session, business_id)
    # Each entry gets its own clock time (now() in Postgres is the same for a whole transaction),
    # so the ledger lists a hold before its refund
    entry = models.CreditEntry(business_id=business_id, kind=kind, delta=delta, balance_after=bal + delta,
                               reference=reference, note=note, user_id=user_id, created_at=datetime.now(timezone.utc))
    session.add(entry)
    await session.flush()
    return entry


async def ensure_allowance(session, business_id, month: Optional[str] = None) -> bool:
    """Add this month's allowance if it hasn't been added yet. Caller commits."""
    month = month or f"{now().astimezone(SG):%Y-%m}"
    amount = monthly_allowance()
    if amount <= 0:
        return False
    await _lock(session, business_id)
    if await session.scalar(select(models.CreditEntry.id).where(
            models.CreditEntry.business_id == business_id, models.CreditEntry.kind == "allowance",
            models.CreditEntry.reference == month)):
        return False
    bal = await balance(session, business_id)
    stmt = insert(models.CreditEntry).values(business_id=business_id, kind="allowance", delta=amount, balance_after=bal + amount,
                                             reference=month, note=f"Monthly allowance for {month}",
                                             created_at=datetime.now(timezone.utc))
    res = await session.execute(stmt.on_conflict_do_nothing(index_elements=["business_id", "reference"],
                                                            index_where=models.CreditEntry.kind == "allowance"))
    return bool(res.rowcount)


async def spend(session, business_id, action: str, *, user_id=None, note=None) -> Optional[models.CreditEntry]:
    """Hold the credits for an action, or raise InsufficientCredits. Free actions return None. Caller commits."""
    cost = PRICES[action]
    if cost <= 0:
        return None
    await ensure_allowance(session, business_id)
    await _lock(session, business_id)
    bal = await balance(session, business_id)
    if bal < cost:
        raise InsufficientCredits(cost, bal)
    entry = await _add(session, business_id, "use", -cost, reference=action, note=note or LABELS.get(action), user_id=user_id)
    if entry.balance_after < LOW_BALANCE:
        await notify(session, business_id, "credits.low", f"{entry.balance_after} credits left",
                     "AI photos and images use credits. Ask Cinex360 for more if you need them.",
                     module="settings", tab="credits", dedupe_key=f"credits-low:{now().astimezone(SG):%Y-%m}")
    return entry


async def refund(session, entry: Optional[models.CreditEntry], reason: str) -> None:
    """Give back credits held for an action that failed. Caller commits."""
    if entry is None:
        return
    await _add(session, entry.business_id, "refund", -entry.delta, reference=entry.reference, note=f"Refund: {reason}"[:300],
               user_id=entry.user_id)


def http_error(e: InsufficientCredits) -> HTTPException:
    return HTTPException(status_code=402, detail=str(e))


async def grant_monthly(session, at=None, business_ids: Optional[list] = None) -> int:
    """Job: add this month's allowance to every business that doesn't have it yet."""
    month = f"{(at or now()).astimezone(SG):%Y-%m}"
    q = select(models.Business.id)
    if business_ids is not None:
        q = q.where(models.Business.id.in_(business_ids))
    added = 0
    for bid in (await session.scalars(q)).all():
        added += await ensure_allowance(session, bid, month)
        await session.commit()
    return added


# --- Routes ------------------------------------------------------------------------------

@router.get("/credits")
async def get_credits(limit: int = Query(50, ge=1, le=500), user: models.User = Depends(manager_only),
                      session: AsyncSession = Depends(get_session)):
    if await ensure_allowance(session, user.business_id):
        await session.commit()
    e = models.CreditEntry
    rows = (await session.scalars(select(e).where(e.business_id == user.business_id).order_by(e.created_at.desc()).limit(limit))).all()
    return {"balance": await balance(session, user.business_id), "monthly_allowance": monthly_allowance(),
            "prices": [{"action": k, "label": LABELS[k], "credits": v} for k, v in PRICES.items()],
            "entries": [{"id": x.id, "kind": x.kind, "delta": x.delta, "balance_after": x.balance_after, "reference": x.reference,
                         "note": x.note, "created_at": x.created_at} for x in rows]}


class GrantIn(BaseModel):
    business_id: uuid.UUID
    amount: int = Field(ge=-10000, le=10000)
    note: str = Field(min_length=1, max_length=300)


def _admin(user: models.User = Depends(signed_in_user)) -> models.User:
    admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
    if user.email.lower() not in admins:
        raise HTTPException(status_code=403, detail="Not allowed")
    return user


@router.post("/credits/grant")
async def grant(payload: GrantIn, admin: models.User = Depends(_admin), session: AsyncSession = Depends(get_session)):
    """Cinex360 admins add (or, with a negative amount, remove) credits for a business."""
    b = await session.get(models.Business, payload.business_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Business not found")
    entry = await _add(session, b.id, "grant" if payload.amount >= 0 else "adjustment", payload.amount, note=payload.note,
                       user_id=admin.id)
    await audit(session, b.id, "credits.granted", f"{payload.amount:+d} credits from Cinex360: {payload.note}", actor="system",
                details={"by": admin.email, "amount": payload.amount})
    await session.commit()
    return {"balance": entry.balance_after}
