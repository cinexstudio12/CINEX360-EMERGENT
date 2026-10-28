"""Draft checks and the clock window for posting.

Product phrases come from guardrail_policy.json. The owner's own banned
words and the max discount come from the outlet settings document. A draft
that fails is not approvable. This module does not call a model.
"""

from __future__ import annotations

import re
from datetime import time

PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def parse_hhmm(value: str) -> time:
    match = CLOCK.match(value.strip())
    if not match:
        raise ValueError("Use 24-hour times like 09:00.")
    return time(int(match.group(1)), int(match.group(2)))


def within_posting_hours(now_local: time, start: time, end: time) -> bool:
    if start <= end:
        return start <= now_local <= end
    # A window that crosses midnight, for outlets that post after service.
    return now_local >= start or now_local <= end


def posting_block_reason(hours: dict | None, now_local: time | None) -> str | None:
    if not hours:
        return None
    if now_local is None:
        return "timezone_unset"
    start = parse_hhmm(hours["start"])
    end = parse_hhmm(hours["end"])
    if within_posting_hours(now_local, start, end):
        return None
    return "outside_posting_hours"


def _hits(text: str, phrases: list[str]) -> list[str]:
    folded = text.casefold()
    found = []
    for phrase in phrases:
        cleaned = (phrase or "").strip()
        if cleaned and cleaned.casefold() in folded:
            found.append(cleaned)
    return found


def draft_violations(text: str, settings: dict, policy: dict) -> list[str]:
    """Human-readable reasons. Empty means the draft may be shown for approval."""
    if text is None:
        return []
    body = text.strip()
    if not body:
        return []
    violations = []
    product_hits = _hits(body, policy.get("always_block_phrases") or [])
    for phrase in product_hits:
        violations.append(f"Blocked phrase: “{phrase}”. Drafts cannot promise refunds or bookings.")
    owner_phrases = list(settings.get("banned_words") or []) + list(settings.get("banned_claims") or [])
    for phrase in _hits(body, owner_phrases):
        if phrase.casefold() not in {item.casefold() for item in product_hits}:
            violations.append(f"On this outlet’s blocked list: “{phrase}”.")
    cap = settings.get("max_discount_pct")
    for match in PERCENT.findall(body):
        percent = float(match)
        if cap is None:
            violations.append(
                f"This draft mentions {match}%. Set a max discount in Settings, or take the percentage out."
            )
        elif percent > float(cap):
            violations.append(f"{match}% is above the max discount of {cap}%.")
    return violations
