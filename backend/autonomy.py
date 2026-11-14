"""Advisor and Co-pilot modes, guardrails, the audit log and in-app notifications (F16, F19).

  advisor   Cinex360 suggests; nothing is sent or published until someone approves it.
  copilot   Actions the owner switched on run by themselves, but only within the guardrails.

Guardrails apply in both modes, even to actions a person approves: an offer above the discount limit,
or more messages than the weekly limit, is refused until the owner changes the limit."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import _merge
from db import get_session
import models

router = APIRouter(tags=["autonomy"])
manager_only = require_role("owner", "manager")
owner_only = require_role("owner")

# Actions Co-pilot may take without asking, each switched on separately by the owner
AUTO_ACTIONS = {
    "winback": "Switch on the win-back campaign when customers start drifting away",
    "positive_review_replies": "Approve replies to 4- and 5-star reviews",
    "festival_posts": "Approve festival posts drafted for the calendar",
}
DEFAULTS = {
    "mode": "advisor",
    "auto": {k: False for k in AUTO_ACTIONS},
    "max_discount_pct": 20,
    "max_discount_amount": 10,
    "max_messages_per_week": 300,
    "email_digest": True,
}


def settings_of(b: models.Business) -> dict:
    return _merge(DEFAULTS, (b.settings or {}).get("autonomy", {}))


def can_auto(b: models.Business, action: str) -> bool:
    cfg = settings_of(b)
    return cfg["mode"] == "copilot" and bool(cfg["auto"].get(action))


def offer_problems(b: models.Business, offer: Optional[dict]) -> list[str]:
    """Why an offer breaks the guardrails (empty when it's fine)."""
    if not offer:
        return []
    cfg = settings_of(b)
    out = []
    value = float(offer.get("discount_value") or 0)
    if offer.get("discount_type") == "percent" and value > cfg["max_discount_pct"]:
        out.append(f"{value:g}% off is above your limit of {cfg['max_discount_pct']}%")
    if offer.get("discount_type") == "amount" and value > cfg["max_discount_amount"]:
        out.append(f"S${value:g} off is above your limit of S${cfg['max_discount_amount']}")
    return out


async def messages_this_week(session, business_id) -> int:
    m = models.OutboundMessage
    return await session.scalar(select(func.count()).where(
        m.business_id == business_id, m.campaign_id.is_not(None), m.created_at > now() - timedelta(days=7)))


async def send_problems(session, b: models.Business, count: int) -> list[str]:
    cap = settings_of(b)["max_messages_per_week"]
    sent = await messages_this_week(session, b.id)
    if count and sent + count > cap:
        return [f"This would send {count} messages; {sent} were sent in the last 7 days and your weekly limit is {cap}"]
    return []


async def audit(session, business_id, action: str, summary: str, *, user: Optional[models.User] = None, actor: Optional[str] = None,
                target_type: Optional[str] = None, target_id=None, details: Optional[dict] = None) -> None:
    """Record something that happened. Caller commits."""
    session.add(models.AuditEvent(
        business_id=business_id, actor=actor or ("user" if user else "system"), user_id=user.id if user else None,
        action=action, summary=summary[:300], target_type=target_type, target_id=str(target_id) if target_id else None,
        details=details or {}, created_at=datetime.now(timezone.utc)))  # own clock time keeps events in order


async def notify(session, business_id, kind: str, title: str, body: Optional[str] = None, *, module: Optional[str] = None,
                 tab: Optional[str] = None, dedupe_key: Optional[str] = None) -> None:
    """Add an in-app notification for the owners and managers; a repeated dedupe_key is ignored. Caller commits."""
    stmt = insert(models.Notification).values(
        business_id=business_id, kind=kind, title=title[:200], body=body, dedupe_key=dedupe_key,
        link={k: v for k, v in (("module", module), ("tab", tab)) if v})
    if dedupe_key:
        stmt = stmt.on_conflict_do_nothing(index_elements=["business_id", "dedupe_key"],
                                           index_where=models.Notification.dedupe_key.is_not(None))
    await session.execute(stmt)


# --- Routes ---------------------------------------------------------------------------

class AutonomyIn(BaseModel):
    mode: Literal["advisor", "copilot"]
    auto: dict[str, bool] = Field(default_factory=dict)
    max_discount_pct: int = Field(ge=0, le=90)
    max_discount_amount: float = Field(ge=0, le=500)
    max_messages_per_week: int = Field(ge=0, le=100000)
    email_digest: bool = True


@router.get("/autonomy")
async def get_autonomy(user: models.User = Depends(manager_only)):
    return settings_of(user.business) | {"actions": AUTO_ACTIONS}


@router.put("/autonomy")
async def put_autonomy(payload: AutonomyIn, user: models.User = Depends(owner_only), session: AsyncSession = Depends(get_session)):
    unknown = set(payload.auto) - set(AUTO_ACTIONS)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown action: {', '.join(sorted(unknown))}")
    b = await session.get(models.Business, user.business_id)
    before = settings_of(b)
    new = payload.model_dump()
    new["auto"] = {k: bool(new["auto"].get(k, before["auto"].get(k, False))) for k in AUTO_ACTIONS}
    b.settings = {**(b.settings or {}), "autonomy": new}
    changes = {k: {"from": before[k], "to": new[k]} for k in new if before.get(k) != new[k]}
    if changes:
        await audit(session, b.id, "settings.autonomy", "Changed modes and guardrails: " + ", ".join(changes), user=user, details=changes)
    await session.commit()
    return settings_of(b) | {"actions": AUTO_ACTIONS}


@router.get("/audit")
async def list_audit(limit: int = Query(100, ge=1, le=500), action: Optional[str] = None,
                     user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    a, u = models.AuditEvent, models.User
    q = select(a, u.full_name).outerjoin(u, u.id == a.user_id).where(a.business_id == user.business_id)
    if action:
        q = q.where(a.action.startswith(action))
    rows = await session.execute(q.order_by(a.created_at.desc()).limit(limit))
    return [{"id": e.id, "actor": e.actor, "user": name, "action": e.action, "summary": e.summary, "target_type": e.target_type,
             "target_id": e.target_id, "details": e.details, "created_at": e.created_at} for e, name in rows]


@router.get("/notifications")
async def list_notifications(limit: int = Query(30, ge=1, le=200), user: models.User = Depends(manager_only),
                             session: AsyncSession = Depends(get_session)):
    n = models.Notification
    rows = (await session.scalars(select(n).where(n.business_id == user.business_id).order_by(n.created_at.desc()).limit(limit))).all()
    unread = await session.scalar(select(func.count()).where(n.business_id == user.business_id, n.read_at.is_(None)))
    return {"unread": unread, "items": [{"id": x.id, "kind": x.kind, "title": x.title, "body": x.body, "link": x.link,
                                          "read": x.read_at is not None, "created_at": x.created_at} for x in rows]}


class ReadIn(BaseModel):
    ids: Optional[list[uuid.UUID]] = None  # none = all


@router.post("/notifications/read")
async def mark_read(payload: ReadIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    n = models.Notification
    q = update(n).where(n.business_id == user.business_id, n.read_at.is_(None)).values(read_at=now())
    if payload.ids is not None:
        q = q.where(n.id.in_(payload.ids))
    res = await session.execute(q)
    await session.commit()
    return {"marked": res.rowcount}
