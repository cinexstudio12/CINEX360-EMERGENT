"""Ask Claude to map an unfamiliar POS export layout. Personal data is masked before sending.

Only used when the rule-based mapping in pos_profile is unsure, and only when an Anthropic
API key is configured (set POS_AI_MAPPING=off to disable it entirely).
"""
import json
import logging
import os
import re
from typing import Optional

import anthropic

import pos_photo
from pos_profile import FIELDS, norm_header

logger = logging.getLogger(__name__)

MODEL = os.environ.get("POS_AI_MODEL", "claude-opus-5-5")
SAMPLE_ROWS = 15
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
_LONG_DIGITS = re.compile(r"\d[\d\s\-]{6,}\d")
_PERSONAL_HEADER = re.compile(r"name|customer|member|guest|contact|mobile|phone|email|address")


def available() -> bool:
    if os.environ.get("POS_AI_MAPPING", "on").lower() == "off":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def mask(headers: list[str], rows: list[list[str]]) -> list[list[str]]:
    """Replace emails, phone-like numbers and values in personal columns with placeholders.
    The shape of each value (length, digit pattern) is kept so the column can still be recognised."""
    personal = [bool(_PERSONAL_HEADER.search(norm_header(h))) for h in headers]
    aliases: dict[str, str] = {}
    out = []
    for r in rows:
        masked = []
        for j, v in enumerate(r):
            if _EMAIL.search(v):
                v = _EMAIL.sub("person@example.com", v)
            elif _LONG_DIGITS.search(v) and not re.search(r"[:/.]", v):  # leave dates, times and decimals alone
                v = re.sub(r"\d", "9", v)
            elif personal[j] and re.search(r"[A-Za-z]", v):
                v = aliases.setdefault(v, f"Person {len(aliases) + 1}")
            masked.append(v)
        out.append(masked)
    return out


def _schema(headers: list[str]) -> dict:
    column = {"anyOf": [{"type": "string", "enum": headers}, {"type": "null"}]}
    return {
        "type": "object",
        "properties": {
            "mapping": {
                "type": "object",
                "properties": {f: column for f in FIELDS},
                "required": list(FIELDS),
                "additionalProperties": False,
            },
            "date_order": {"type": "string", "enum": ["dmy", "mdy", "ymd"]},
            "row_shape": {"type": "string", "enum": ["bills", "items"]},
            "notes": {"type": ["string", "null"]},
        },
        "required": ["mapping", "date_order", "row_shape", "notes"],
        "additionalProperties": False,
    }


async def suggest(headers: list[str], rows: list[list[str]]) -> Optional[dict]:
    """Return {"mapping", "options", "notes"} or None if unavailable or anything goes wrong."""
    if not available():
        return None
    fields = "\n".join(f"- {k}: {label}" for k, (label, _) in FIELDS.items())
    table = "\n".join([" | ".join(headers)] + [" | ".join(r) for r in mask(headers, rows[:SAMPLE_ROWS])])
    prompt = (
        "This is the start of a sales export from a restaurant's point-of-sale system in Singapore. "
        "Personal details have been replaced with placeholders.\n\n"
        f"{table}\n\n"
        "Map each of these fields to the column that holds it, or null if no column does:\n"
        f"{fields}\n\n"
        "'amount' is what the customer paid for the bill (or for the line, if each row is one item), "
        "not a subtotal, tax, service charge or unit price. If one column holds both date and time, map it to "
        "'date' and set 'time' to null. Use each column at most once.\n"
        "date_order: how the dates are written (dmy = day first, mdy = month first, ymd = year first).\n"
        "row_shape: 'items' if each row is one item of a bill, 'bills' if each row is a whole bill.\n"
        "notes: one short sentence on anything uncertain, or null."
    )
    try:
        client = pos_photo._get_client()
        response = await client.beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": _schema(headers)}},
            messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            return None
        data = json.loads(next(b.text for b in response.content if b.type == "text"))
    except (anthropic.AnthropicError, TypeError, StopIteration, json.JSONDecodeError) as e:
        logger.warning("AI column mapping unavailable: %s", e)
        return None
    mapping = {f: h for f, h in data["mapping"].items() if h in headers}
    return {
        "mapping": mapping,
        "options": {"date_order": data["date_order"], "row_shape": data["row_shape"]},
        "notes": data.get("notes"),
    }
