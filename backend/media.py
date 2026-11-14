"""Photo library (F20): uploads, free quick fixes, AI enhancement and AI-generated images.

Files are stored under MEDIA_DIR (a Docker volume in production) as JPEGs with all metadata removed
(phone photos carry GPS location). Each photo has an unguessable public link, because Instagram's API
fetches images from a URL. Pictures an image model drew or changed are flagged ai_generated."""
import io
import os
import secrets
import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import require_role
from autonomy import audit
import ai_text
import credits
from db import get_session
import image_ai
import models
from onboarding import profile_of

router = APIRouter(tags=["media"])
manager_only = require_role("owner", "manager")

MAX_UPLOAD = 15_000_000
MAX_EDGE = 2048
ASPECTS = {"square": (1, 1), "portrait": (4, 5), "landscape": (1.91, 1)}  # Instagram's feed ratios


def media_dir() -> Path:
    d = Path(os.environ.get("MEDIA_DIR", Path(__file__).parent / "media_store"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def to_jpeg(data: bytes) -> tuple[bytes, int, int]:
    """Any image -> upright RGB JPEG, at most MAX_EDGE px, with no metadata."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=422, detail="That file isn't an image we can read. Use a JPG or PNG photo.")
    img = img.convert("RGB")
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90, optimize=True)  # a fresh save keeps no EXIF/GPS
    return out.getvalue(), img.width, img.height


def crop_to(img: Image.Image, aspect: Optional[str]) -> Image.Image:
    if not aspect or aspect not in ASPECTS:
        return img
    w, h = ASPECTS[aspect]
    width = min(1080, img.width)  # Instagram's feed width
    return ImageOps.fit(img, (width, round(width * h / w)), centering=(0.5, 0.5))


def quick_fix(data: bytes, aspect: Optional[str]) -> bytes:
    """Free, non-AI touch-up: brighter, a little more contrast and colour, sharper, cropped for Instagram.
    It only adjusts the whole picture, so the food itself is never changed."""
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img = ImageOps.autocontrast(img, cutoff=1)
    img = ImageEnhance.Brightness(img).enhance(1.04)
    img = ImageEnhance.Color(img).enhance(1.12)
    img = ImageEnhance.Sharpness(img).enhance(1.3)
    img = crop_to(img, aspect)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue()


def to_png(data: bytes) -> bytes:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


async def save_asset(session, business_id, data: bytes, *, kind: str, user_id=None, parent_id=None, title=None,
                     ai_generated=False, prompt=None) -> models.MediaAsset:
    jpeg, w, h = to_jpeg(data)
    asset_id = uuid.uuid4()
    key = f"{business_id}/{asset_id}.jpg"
    path = media_dir() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(jpeg)
    asset = models.MediaAsset(id=asset_id, business_id=business_id, kind=kind, parent_id=parent_id, title=title,
                              storage_key=key, token=secrets.token_urlsafe(24), width=w, height=h, size_bytes=len(jpeg),
                              ai_generated=ai_generated, prompt=prompt, created_by_user_id=user_id)
    session.add(asset)
    return asset


def asset_out(a: models.MediaAsset) -> dict:
    return {"id": a.id, "kind": a.kind, "title": a.title, "url": f"/api/media/f/{a.token}.jpg", "width": a.width, "height": a.height,
            "ai_generated": a.ai_generated, "parent_id": a.parent_id, "prompt": a.prompt, "created_at": a.created_at}


async def _asset(session, user, asset_id) -> models.MediaAsset:
    a = await session.get(models.MediaAsset, asset_id)
    if a is None or a.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Photo not found")
    return a


def _read(a: models.MediaAsset) -> bytes:
    try:
        return (media_dir() / a.storage_key).read_bytes()
    except FileNotFoundError:
        raise HTTPException(status_code=410, detail="The file for this photo is missing")


# --- Routes ------------------------------------------------------------------------------

@router.get("/media")
async def list_media(limit: int = Query(100, ge=1, le=500), user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    m = models.MediaAsset
    rows = (await session.scalars(select(m).where(m.business_id == user.business_id).order_by(m.created_at.desc()).limit(limit))).all()
    return {"items": [asset_out(a) for a in rows], "ai_images": image_ai.available(),
            "prices": {"enhance": credits.PRICES["image.enhance"], "generate": credits.PRICES["image.generate"]}}


@router.post("/media", status_code=201)
async def upload(file: UploadFile = File(...), title: Optional[str] = Form(None), user: models.User = Depends(manager_only),
                 session: AsyncSession = Depends(get_session)):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="The photo is too large (max 15 MB)")
    a = await save_asset(session, user.business_id, data, kind="upload", user_id=user.id, title=(title or file.filename or "")[:160] or None)
    await session.commit()
    return asset_out(a)


@router.get("/media/f/{token}.jpg", include_in_schema=False)
async def public_file(token: str, session: AsyncSession = Depends(get_session)):
    """Public, unguessable link to a photo (Instagram fetches images by URL)."""
    a = await session.scalar(select(models.MediaAsset).where(models.MediaAsset.token == token))
    path = media_dir() / a.storage_key if a else None
    if a is None or not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


class FixIn(BaseModel):
    aspect: Optional[Literal["square", "portrait", "landscape"]] = None


@router.post("/media/{asset_id}/quick-fix", status_code=201)
async def quick_fix_route(asset_id: uuid.UUID, payload: FixIn, user: models.User = Depends(manager_only),
                          session: AsyncSession = Depends(get_session)):
    src = await _asset(session, user, asset_id)
    a = await save_asset(session, user.business_id, quick_fix(_read(src), payload.aspect), kind="quick_fix", user_id=user.id,
                         parent_id=src.id, title=src.title, ai_generated=src.ai_generated)
    await session.commit()
    return asset_out(a)


class EnhanceIn(BaseModel):
    aspect: Literal["square", "portrait", "landscape"] = "square"


@router.post("/media/{asset_id}/enhance", status_code=201)
async def enhance_route(asset_id: uuid.UUID, payload: EnhanceIn, user: models.User = Depends(manager_only),
                        session: AsyncSession = Depends(get_session)):
    """AI enhancement: better light and colour, same food. Costs credits; refunded if it fails."""
    src = await _asset(session, user, asset_id)
    if not image_ai.available():
        raise HTTPException(status_code=503, detail="AI images aren't set up yet. Quick fix is free and works now.")
    try:
        held = await credits.spend(session, user.business_id, "image.enhance", user_id=user.id, note=f"AI enhance: {src.title or 'photo'}")
    except credits.InsufficientCredits as e:
        raise credits.http_error(e)
    await session.commit()  # the hold is kept even if the request is interrupted; a failure refunds it
    try:
        out = await image_ai.enhance(to_png(_read(src)), payload.aspect)
    except image_ai.ImageAIError as e:
        await credits.refund(session, held, e.message)
        await session.commit()
        raise HTTPException(status_code=e.status, detail=e.message)
    a = await save_asset(session, user.business_id, out, kind="enhanced", user_id=user.id, parent_id=src.id, title=src.title,
                         ai_generated=True, prompt=image_ai.ENHANCE_INSTRUCTION)
    await audit(session, user.business_id, "media.enhanced", f"AI-enhanced a photo ({credits.PRICES['image.enhance']} credit)",
                user=user, target_type="media", target_id=a.id)
    await session.commit()
    return asset_out(a)


class GenerateIn(BaseModel):
    description: str = Field(min_length=5, max_length=600)
    style: Literal["photo", "flatlay", "festive", "poster"] = "photo"
    aspect: Literal["square", "portrait", "landscape"] = "square"


@router.post("/media/generate", status_code=201)
async def generate_route(payload: GenerateIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """An image drawn by AI from the owner's description. Always labelled AI-generated. Costs credits."""
    if not image_ai.available():
        raise HTTPException(status_code=503, detail="AI images aren't set up yet: the server has no image service key.")
    b = user.business
    prompt, _ = await ai_text.image_prompt(b.name, profile_of(b), payload.description, payload.style)
    try:
        held = await credits.spend(session, user.business_id, "image.generate", user_id=user.id, note=f"AI image: {payload.description[:80]}")
    except credits.InsufficientCredits as e:
        raise credits.http_error(e)
    await session.commit()
    try:
        out = await image_ai.generate(prompt, payload.aspect)
    except image_ai.ImageAIError as e:
        await credits.refund(session, held, e.message)
        await session.commit()
        raise HTTPException(status_code=e.status, detail=e.message)
    a = await save_asset(session, user.business_id, out, kind="generated", user_id=user.id, title=payload.description[:160],
                         ai_generated=True, prompt=prompt)
    await audit(session, user.business_id, "media.generated", f"Generated an AI image ({credits.PRICES['image.generate']} credits)",
                user=user, target_type="media", target_id=a.id, details={"description": payload.description})
    await session.commit()
    return asset_out(a)


@router.delete("/media/{asset_id}", status_code=204)
async def delete_media(asset_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    a = await _asset(session, user, asset_id)
    path = media_dir() / a.storage_key
    await session.delete(a)
    await session.commit()
    path.unlink(missing_ok=True)
