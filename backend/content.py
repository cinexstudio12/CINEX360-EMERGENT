"""Instagram content (F11): drafts written by AI (or templates), approved by the owner, then published.

Until the Instagram connection is approved by Meta (F4), approved posts are posted by the owner: the app
gives them the caption and photo, and they mark the post as posted. Nothing is published without approval
unless the owner allowed Co-pilot to approve festival posts."""
import uuid
from datetime import datetime, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from autonomy import audit
import ai_text
from capture import SG
from db import get_session
import market
import models
from onboarding import profile_of

router = APIRouter(tags=["content"])
manager_only = require_role("owner", "manager")


def instagram_connected(b: models.Business) -> bool:
    """True once the restaurant connects Instagram (needs Meta's approval first)."""
    return bool(((b.settings or {}).get("connections", {}).get("instagram") or {}).get("connected"))


def find_occasion(key: Optional[str]) -> Optional[dict]:
    if not key:
        return None
    today = now().astimezone(SG).date()
    return next((o for o in market.occasions(today - timedelta(days=30), today + timedelta(days=400)) if o["key"] == key), None)


def post_out(p: models.ContentPost, media: dict) -> dict:
    return {"id": p.id, "status": p.status, "channel": p.channel, "caption": p.caption, "hashtags": p.hashtags,
            "media": [media[str(m)] for m in p.media_ids if str(m) in media], "media_ids": p.media_ids, "occasion": p.occasion,
            "idea": p.idea, "source": p.source, "scheduled_for": p.scheduled_for, "published_at": p.published_at,
            "published_via": p.published_via, "approved_at": p.approved_at, "created_at": p.created_at,
            "full_text": p.caption + ("\n\n" + " ".join("#" + h for h in p.hashtags) if p.hashtags else "")}


async def _media_map(session, business_id, posts) -> dict:
    from media import asset_out
    ids = {uuid.UUID(str(m)) for p in posts for m in p.media_ids}
    if not ids:
        return {}
    rows = await session.scalars(select(models.MediaAsset).where(models.MediaAsset.business_id == business_id, models.MediaAsset.id.in_(ids)))
    return {str(a.id): asset_out(a) for a in rows}


async def _check_media(session, business_id, media_ids) -> list[str]:
    ids = [uuid.UUID(str(m)) for m in media_ids]
    if ids:
        found = set(await session.scalars(select(models.MediaAsset.id).where(models.MediaAsset.business_id == business_id,
                                                                            models.MediaAsset.id.in_(ids))))
        if len(found) != len(set(ids)):
            raise HTTPException(status_code=422, detail="Unknown photo")
    return [str(i) for i in ids]


async def draft_posts(session, b: models.Business, *, occasion_key=None, idea=None, count=3, media_ids=()) -> list[models.ContentPost]:
    """Write `count` drafts and save them. Caller commits."""
    occasion = find_occasion(occasion_key)
    if occasion_key and occasion is None:
        raise HTTPException(status_code=422, detail="Unknown occasion")
    drafts, source = await ai_text.captions(b.name, profile_of(b), occasion, idea, count)
    posts = []
    for d in drafts:
        p = models.ContentPost(id=uuid.uuid4(), business_id=b.id, caption=d["caption"], hashtags=d["hashtags"], media_ids=list(media_ids),
                               occasion=occasion_key, idea=idea or d.get("photo_idea"), source=source)
        session.add(p)
        posts.append(p)
    return posts


async def approve_post(session, b: models.Business, p: models.ContentPost, *, user=None, actor=None,
                       scheduled_for: Optional[datetime] = None) -> None:
    if p.status not in ("draft", "approved", "scheduled"):
        raise HTTPException(status_code=409, detail=f"This post is already {p.status}")
    p.approved_at, p.approved_by_user_id = now(), user.id if user else None
    p.scheduled_for = scheduled_for or p.scheduled_for
    p.status = "scheduled" if instagram_connected(b) else "approved"
    await audit(session, b.id, "content.approved", f"Approved a post: {p.caption[:80]}", user=user, actor=actor,
                target_type="content", target_id=p.id)


# --- Routes ---------------------------------------------------------------------------------

class DraftIn(BaseModel):
    occasion: Optional[str] = Field(default=None, max_length=80)
    idea: Optional[str] = Field(default=None, max_length=500)
    count: int = Field(default=3, ge=1, le=3)
    media_ids: List[uuid.UUID] = Field(default_factory=list, max_length=10)


class PostIn(BaseModel):
    caption: str = Field(min_length=1, max_length=2200)  # Instagram's caption limit
    hashtags: List[str] = Field(default_factory=list, max_length=30)
    media_ids: List[uuid.UUID] = Field(default_factory=list, max_length=10)
    scheduled_for: Optional[datetime] = None

    @field_validator("hashtags")
    @classmethod
    def tags(cls, v):
        return [t.strip().lstrip("#").replace(" ", "") for t in v if t.strip().lstrip("#")]


class ApproveIn(BaseModel):
    scheduled_for: Optional[datetime] = None


async def _post(session, user, post_id) -> models.ContentPost:
    p = await session.get(models.ContentPost, post_id)
    if p is None or p.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Post not found")
    return p


@router.get("/content")
async def list_posts(status: Optional[Literal["draft", "approved", "scheduled", "published", "skipped"]] = None,
                     limit: int = Query(100, ge=1, le=500), user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    c = models.ContentPost
    q = select(c).where(c.business_id == user.business_id)
    q = q.where(c.status == status) if status else q.where(c.status != "skipped")
    posts = (await session.scalars(q.order_by(c.created_at.desc()).limit(limit))).all()
    media = await _media_map(session, user.business_id, posts)
    b = user.business
    return {"items": [post_out(p, media) for p in posts], "instagram_connected": instagram_connected(b), "ai": ai_text.available()}


@router.post("/content/drafts", status_code=201)
async def create_drafts(payload: DraftIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = user.business
    media_ids = await _check_media(session, b.id, payload.media_ids)
    posts = await draft_posts(session, b, occasion_key=payload.occasion, idea=payload.idea, count=payload.count, media_ids=media_ids)
    await audit(session, b.id, "content.drafted", f"Drafted {len(posts)} post{'s' if len(posts) != 1 else ''}", user=user,
                details={"source": posts[0].source if posts else None, "occasion": payload.occasion})
    await session.commit()
    media = await _media_map(session, b.id, posts)
    return {"items": [post_out(p, media) for p in posts]}


@router.put("/content/{post_id}")
async def update_post(post_id: uuid.UUID, payload: PostIn, user: models.User = Depends(manager_only),
                      session: AsyncSession = Depends(get_session)):
    p = await _post(session, user, post_id)
    if p.status in ("published", "skipped"):
        raise HTTPException(status_code=409, detail=f"This post is {p.status} and can't be edited")
    p.caption, p.hashtags = payload.caption.strip(), payload.hashtags
    p.media_ids = await _check_media(session, user.business_id, payload.media_ids)
    p.scheduled_for = payload.scheduled_for
    await session.commit()
    media = await _media_map(session, user.business_id, [p])
    return post_out(p, media)


@router.post("/content/{post_id}/approve")
async def approve(post_id: uuid.UUID, payload: ApproveIn, user: models.User = Depends(manager_only),
                  session: AsyncSession = Depends(get_session)):
    p = await _post(session, user, post_id)
    await approve_post(session, user.business, p, user=user, scheduled_for=payload.scheduled_for)
    await session.commit()
    media = await _media_map(session, user.business_id, [p])
    return post_out(p, media)


@router.post("/content/{post_id}/mark-posted")
async def mark_posted(post_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """The owner posted it on Instagram themselves."""
    p = await _post(session, user, post_id)
    if p.status not in ("approved", "scheduled"):
        raise HTTPException(status_code=409, detail="Approve the post first")
    p.status, p.published_at, p.published_via = "published", now(), "manual"
    await audit(session, user.business_id, "content.published", f"Posted on Instagram: {p.caption[:80]}", user=user,
                target_type="content", target_id=p.id, details={"via": "manual"})
    await session.commit()
    media = await _media_map(session, user.business_id, [p])
    return post_out(p, media)


@router.post("/content/{post_id}/skip")
async def skip(post_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    p = await _post(session, user, post_id)
    if p.status == "published":
        raise HTTPException(status_code=409, detail="This post is already published")
    p.status = "skipped"
    await audit(session, user.business_id, "content.skipped", f"Skipped a post: {p.caption[:80]}", user=user,
                target_type="content", target_id=p.id)
    await session.commit()
    return {"status": p.status}
