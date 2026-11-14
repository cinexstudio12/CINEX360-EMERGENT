"""The 5-minute onboarding interview (F3): what the restaurant is, who it serves and what it wants.

The answers drive the calendar (which festivals matter), AI drafts (voice, dishes, audience) and Today."""
import uuid
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from auth import now, require_role
from autonomy import audit
from db import get_session
import models
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["onboarding"])
manager_only = require_role("owner", "manager")

CUISINES = ("chinese", "malay", "indian", "western", "japanese", "korean", "thai", "vietnamese", "italian", "fusion",
            "cafe", "bakery", "dessert", "hawker", "bar", "seafood", "vegetarian", "halal", "other")
CONCEPTS = ("hawker", "coffee_shop", "cafe", "casual", "family", "fine_dining", "bar", "takeaway", "cloud_kitchen")
AUDIENCES = ("office_workers", "families", "students", "residents", "tourists", "couples", "groups", "delivery")
GOALS = ("more_regulars", "fill_quiet_times", "new_customers", "more_reviews", "grow_instagram", "higher_spend")
VOICES = ("warm", "playful", "premium", "traditional", "straightforward")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PERIODS = ("breakfast", "lunch", "afternoon", "dinner", "late_night")


class QuietTime(BaseModel):
    day: Literal[DAYS]  # type: ignore[valid-type]
    period: Literal[PERIODS]  # type: ignore[valid-type]


class ProfileIn(BaseModel):
    cuisine_tags: List[Literal[CUISINES]] = Field(default_factory=list, max_length=6)  # type: ignore[valid-type]
    concept: Optional[Literal[CONCEPTS]] = None  # type: ignore[valid-type]
    description: Optional[str] = Field(default=None, max_length=500)
    signature_dishes: List[str] = Field(default_factory=list, max_length=8)
    price_band: Optional[Literal["$", "$$", "$$$", "$$$$"]] = None
    avg_spend: Optional[float] = Field(default=None, ge=0, le=1000)
    audience: List[Literal[AUDIENCES]] = Field(default_factory=list)  # type: ignore[valid-type]
    goals: List[Literal[GOALS]] = Field(default_factory=list, max_length=3)  # type: ignore[valid-type]
    quiet_times: List[QuietTime] = Field(default_factory=list, max_length=14)
    brand_voice: Optional[Literal[VOICES]] = None  # type: ignore[valid-type]
    languages: List[Literal["en", "zh", "ms", "ta"]] = Field(default_factory=lambda: ["en"])
    instagram_handle: Optional[str] = Field(default=None, max_length=60)
    google_maps_url: Optional[str] = Field(default=None, max_length=500)
    step: Optional[int] = Field(default=None, ge=0, le=10)

    @field_validator("signature_dishes")
    @classmethod
    def tidy_dishes(cls, v):
        return [d.strip()[:80] for d in v if d and d.strip()]

    @field_validator("instagram_handle")
    @classmethod
    def handle(cls, v):
        return v.strip().lstrip("@")[:60] or None if v else None


def profile_of(b: models.Business) -> dict:
    return (b.settings or {}).get("profile", {})


def is_complete(b: models.Business) -> bool:
    return bool(profile_of(b).get("completed_at"))


def missing(p: dict) -> list[str]:
    """Answers that matter most for good suggestions."""
    need = {"cuisine_tags": "cuisine", "signature_dishes": "signature dishes", "audience": "who your customers are",
            "goals": "your goals", "brand_voice": "how you sound"}
    return [label for k, label in need.items() if not p.get(k)]


def _out(b: models.Business) -> dict:
    p = profile_of(b)
    return {"profile": p, "completed": bool(p.get("completed_at")), "missing": missing(p),
            "options": {"cuisines": CUISINES, "concepts": CONCEPTS, "audiences": AUDIENCES, "goals": GOALS, "voices": VOICES,
                        "days": DAYS, "periods": PERIODS}}


@router.get("/onboarding")
async def get_profile(user: models.User = Depends(manager_only)):
    return _out(user.business)


@router.put("/onboarding")
async def save_profile(payload: ProfileIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Save answers so far (each step saves, so a half-finished interview isn't lost)."""
    b = await session.get(models.Business, user.business_id)
    current = profile_of(b)
    data = payload.model_dump(mode="json")
    b.settings = {**(b.settings or {}), "profile": {**current, **data}}
    await session.commit()
    return _out(b)


@router.post("/onboarding/complete")
async def complete(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    p = {**profile_of(b), "completed_at": now().isoformat()}
    b.settings = {**(b.settings or {}), "profile": p}
    await audit(session, b.id, "onboarding.completed", "Finished the onboarding interview", user=user)
    await _refresh_drafts(session, b)
    await session.commit()
    return _out(b)


async def _refresh_drafts(session, b: models.Business) -> None:
    """Rewrite today's pending post drafts, which were written before Cinex360 knew the restaurant."""
    import ai_text
    import content
    from capture import SG
    from sqlalchemy import select
    t = models.TodayAction
    pending = await session.scalars(select(t).where(t.business_id == b.id, t.day == now().astimezone(SG).date(), t.status == "pending",
                                                    t.kind.in_(("festival_post", "content_post"))))
    for a in pending:
        post = await session.get(models.ContentPost, uuid.UUID(a.payload["post_id"])) if a.payload.get("post_id") else None
        if post is None or post.status != "draft":
            continue
        drafts, source = await ai_text.captions(b.name, profile_of(b), content.find_occasion(post.occasion), a.payload.get("idea"), 1)
        post.caption, post.hashtags, post.source = drafts[0]["caption"], drafts[0]["hashtags"], source
        a.payload = {**a.payload, "preview": post.caption}
