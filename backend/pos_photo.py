"""Read a photographed POS report or receipt with Claude and return structured sales data."""
import base64
import io
import json
import logging
import os
from typing import List, Literal, Optional

import anthropic
from PIL import Image, ImageOps
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

MODEL = os.environ.get("POS_PHOTO_MODEL", "claude-opus-5-5")
# Each photo read is a paid Claude call: a per-restaurant cap (POS reports and menus together)
PHOTOS_PER_HOUR = int(os.environ.get("AI_PHOTOS_PER_HOUR", "10"))
PHOTOS_PER_DAY = int(os.environ.get("AI_PHOTOS_PER_DAY", "40"))
# Keep uploads well under the API's per-image limit; long edge in pixels
MAX_EDGE = 2000

async def check_quota(business_id) -> None:
    """Count this photo read against the restaurant's hourly and daily caps; 429 when over."""
    from datetime import timedelta

    from fastapi import HTTPException
    from sqlalchemy import func, select

    import models
    from auth import now
    from db import SessionLocal

    la, key = models.LoginAttempt, str(business_id)
    async with SessionLocal() as db:
        since = lambda **kw: select(func.count()).where(la.kind == "ai_photo", la.email == key, la.created_at > now() - timedelta(**kw))  # noqa: E731
        if await db.scalar(since(hours=1)) >= PHOTOS_PER_HOUR:
            raise HTTPException(status_code=429, detail="That's a lot of photos in an hour. Please try again a little later.")
        if await db.scalar(since(days=1)) >= PHOTOS_PER_DAY:
            raise HTTPException(status_code=429, detail="You've reached today's limit for reading photos. Please try again tomorrow.")
        db.add(la(kind="ai_photo", email=key))
        await db.commit()


SYSTEM = (
    "You read photos of restaurant point-of-sale paperwork from Singapore: end-of-day (Z) reports, "
    "sales or bill listings, and individual receipts. Transcribe exactly what is printed. "
    "Never invent or estimate a value: if a field is not visible or not legible, use null. "
    "Amounts are the final amount the customer paid for that bill (after discounts, including GST "
    "and service charge), as plain numbers without currency symbols. Dates are YYYY-MM-DD; times are HH:MM "
    "in 24-hour format. Ignore voided or refunded bills."
)

INSTRUCTION = (
    "Extract the sales data from this photo.\n"
    "- document_type: 'bill_list' if it lists several bills, 'receipt' for a single bill, "
    "'daily_summary' for an end-of-day/Z report with totals, or 'unreadable' if it isn't POS paperwork "
    "or can't be read.\n"
    "- business_date: the trading date the paperwork is for, if printed.\n"
    "- bills: one entry per bill or receipt that is visible (empty for a summary-only report).\n"
    "- summary: the day's totals if printed (gross_sales, bill_count, covers/pax); otherwise null.\n"
    "- notes: one short sentence on anything the user should double-check (e.g. a smudged amount); null if none."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "document_type": {"type": "string", "enum": ["bill_list", "receipt", "daily_summary", "unreadable"]},
        "business_date": {"type": ["string", "null"]},
        "bills": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": ["string", "null"]},
                    "time": {"type": ["string", "null"]},
                    "bill_no": {"type": ["string", "null"]},
                    "amount": {"type": ["number", "null"]},
                    "phone": {"type": ["string", "null"]},
                    "party_size": {"type": ["integer", "null"]},
                },
                "required": ["date", "time", "bill_no", "amount", "phone", "party_size"],
                "additionalProperties": False,
            },
        },
        "summary": {
            "type": ["object", "null"],
            "properties": {
                "gross_sales": {"type": ["number", "null"]},
                "bill_count": {"type": ["integer", "null"]},
                "covers": {"type": ["integer", "null"]},
            },
            "required": ["gross_sales", "bill_count", "covers"],
            "additionalProperties": False,
        },
        "notes": {"type": ["string", "null"]},
    },
    "required": ["document_type", "business_date", "bills", "summary", "notes"],
    "additionalProperties": False,
}


class ExtractedBill(BaseModel):
    date: Optional[str]
    time: Optional[str]
    bill_no: Optional[str]
    amount: Optional[float]
    phone: Optional[str]
    party_size: Optional[int]


class ExtractedSummary(BaseModel):
    gross_sales: Optional[float]
    bill_count: Optional[int]
    covers: Optional[int]


class Extraction(BaseModel):
    document_type: Literal["bill_list", "receipt", "daily_summary", "unreadable"]
    business_date: Optional[str]
    bills: List[ExtractedBill]
    summary: Optional[ExtractedSummary]
    notes: Optional[str]


class PhotoError(Exception):
    """A problem to show the user, with the HTTP status to return."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def prepare_image(data: bytes) -> str:
    """Rotate per EXIF, shrink to MAX_EDGE, re-encode as JPEG; return base64."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except Exception:
        raise PhotoError("That file isn't an image we can read. Use a JPG or PNG photo.")
    img = img.convert("RGB")
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return base64.standard_b64encode(out.getvalue()).decode("utf-8")


_client: Optional[anthropic.AsyncAnthropic] = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic()
    return _client


async def extract(data: bytes) -> Extraction:
    image_b64 = prepare_image(data)
    try:
        client = _get_client()  # may raise AnthropicError when no credentials are configured
        response = await client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=SYSTEM,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
                    {"type": "text", "text": INSTRUCTION},
                ],
            }],
        )
    except anthropic.AuthenticationError:
        raise PhotoError("Photo capture isn't set up yet: the server has no valid Anthropic API key.", 503)
    except anthropic.RateLimitError:
        raise PhotoError("Too many photos at once. Try again in a minute.", 429)
    except anthropic.APIStatusError as e:
        logger.error("Photo extraction failed: %s %s", e.status_code, e.message)
        raise PhotoError("Couldn't read the photo right now. Try again shortly.", 502)
    except anthropic.APIConnectionError:
        raise PhotoError("Couldn't reach the photo reader. Check the server's internet connection.", 502)
    except (anthropic.AnthropicError, TypeError) as e:
        # With no credentials configured the SDK raises before sending anything
        # (a TypeError about the authentication method); any other TypeError is a bug.
        if isinstance(e, TypeError) and "authentication method" not in str(e):
            raise
        logger.error("Photo extraction not configured: %s", e)
        raise PhotoError("Photo capture isn't set up yet: the server has no Anthropic API key.", 503)

    if response.stop_reason == "refusal":
        raise PhotoError("This photo couldn't be processed. Try a clearer photo of the POS report.")
    if response.stop_reason == "max_tokens":
        raise PhotoError("That report is too long to read from one photo. Try photographing it in parts.")
    text = next((b.text for b in response.content if b.type == "text"), None)
    try:
        return Extraction.model_validate(json.loads(text or ""))
    except (json.JSONDecodeError, ValidationError):
        logger.error("Unexpected extraction output (request %s)", response._request_id)
        raise PhotoError("Couldn't read the photo. Try a clearer, well-lit photo taken straight on.", 502)
