"""Reviews (F13): public reviews with AI-drafted replies the owner approves.

Until the Google Business Profile API is approved (F5), owners paste reviews in, and post approved replies
on Google themselves ("mark as posted"). Private feedback from the feedback QR stays in Capture."""
import uuid
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from autonomy import audit
import ai_text
from db import get_session
import models
from onboarding import profile_of

router = APIRouter(tags=["reviews"])
manager_only = require_role("owner", "manager")


def google_connected(b: models.Business) -> bool:
    return bool(((b.settings or {}).get("connections", {}).get("google") or {}).get("connected"))


def review_out(r: models.Review) -> dict:
    return {"id": r.id, "source": r.source, "author": r.author, "rating": r.rating, "text": r.text, "reviewed_at": r.reviewed_at,
            "reply_text": r.reply_text, "reply_status": r.reply_status, "reply_source": r.reply_source, "replied_at": r.replied_at}


async def draft_reply(session, b: models.Business, r: models.Review) -> None:
    """Write a reply draft. Caller commits."""
    r.reply_text, r.reply_source = await ai_text.review_reply(b.name, profile_of(b), r.rating, r.author, r.text)
    r.reply_status = "draft"


async def approve_reply(session, b: models.Business, r: models.Review, *, user=None, actor=None) -> None:
    if not (r.reply_text or "").strip():
        raise HTTPException(status_code=422, detail="Write or draft a reply first")
    if r.reply_status == "posted":
        raise HTTPException(status_code=409, detail="This reply is already posted")
    r.reply_status = "approved"
    await audit(session, b.id, "review.reply_approved", f"Approved a reply to a {r.rating}-star review", user=user, actor=actor,
                target_type="review", target_id=r.id)


class ReviewIn(BaseModel):
    author: Optional[str] = Field(default=None, max_length=120)
    rating: int = Field(ge=1, le=5)
    text: Optional[str] = Field(default=None, max_length=5000)
    reviewed_at: Optional[datetime] = None


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


async def _review(session, user, review_id) -> models.Review:
    r = await session.get(models.Review, review_id)
    if r is None or r.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Review not found")
    return r


@router.get("/reviews")
async def list_reviews(status: Optional[Literal["unanswered", "draft", "approved", "posted"]] = None,
                       limit: int = Query(100, ge=1, le=500), user: models.User = Depends(manager_only),
                       session: AsyncSession = Depends(get_session)):
    rv = models.Review
    q = select(rv).where(rv.business_id == user.business_id)
    if status == "unanswered":
        q = q.where(rv.reply_status.in_(("none", "draft")))
    elif status:
        q = q.where(rv.reply_status == status)
    rows = (await session.scalars(q.order_by(rv.reviewed_at.desc()).limit(limit))).all()
    stats = (await session.execute(select(func.count(), func.avg(rv.rating), func.count().filter(rv.reply_status == "posted"))
                                   .where(rv.business_id == user.business_id))).one()
    return {"items": [review_out(r) for r in rows], "google_connected": google_connected(user.business), "ai": ai_text.available(),
            "summary": {"count": stats[0], "average": round(float(stats[1]), 2) if stats[1] is not None else None,
                        "replied": stats[2]}}


@router.post("/reviews", status_code=201)
async def add_review(payload: ReviewIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Paste in a review (until Google is connected)."""
    r = models.Review(id=uuid.uuid4(), business_id=user.business_id, source="manual", author=(payload.author or "").strip() or None,
                      rating=payload.rating, text=(payload.text or "").strip() or None, reviewed_at=payload.reviewed_at or now())
    session.add(r)
    await draft_reply(session, user.business, r)
    await session.commit()
    return review_out(r)


@router.post("/reviews/{review_id}/draft")
async def redraft(review_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    r = await _review(session, user, review_id)
    if r.reply_status == "posted":
        raise HTTPException(status_code=409, detail="This reply is already posted")
    await draft_reply(session, user.business, r)
    await session.commit()
    return review_out(r)


@router.put("/reviews/{review_id}/reply")
async def edit_reply(review_id: uuid.UUID, payload: ReplyIn, user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    r = await _review(session, user, review_id)
    if r.reply_status == "posted":
        raise HTTPException(status_code=409, detail="This reply is already posted")
    r.reply_text, r.reply_source = payload.text.strip(), "owner"
    r.reply_status = "draft"
    await session.commit()
    return review_out(r)


@router.post("/reviews/{review_id}/approve")
async def approve(review_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    r = await _review(session, user, review_id)
    await approve_reply(session, user.business, r, user=user)
    await session.commit()
    return review_out(r)


@router.post("/reviews/{review_id}/mark-posted")
async def mark_posted(review_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    r = await _review(session, user, review_id)
    if r.reply_status != "approved":
        raise HTTPException(status_code=409, detail="Approve the reply first")
    r.reply_status, r.replied_at = "posted", now()
    await audit(session, user.business_id, "review.reply_posted", f"Posted a reply to a {r.rating}-star review", user=user,
                target_type="review", target_id=r.id, details={"via": "manual"})
    await session.commit()
    return review_out(r)


@router.delete("/reviews/{review_id}", status_code=204)
async def delete_review(review_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    await session.delete(await _review(session, user, review_id))
    await session.commit()
