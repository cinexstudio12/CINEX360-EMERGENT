"""Phone numbers.

The market is not decided, so this does not add +91 or +65. The owner types
the country code. We only check the length and strip spacing.
"""

from __future__ import annotations

import re


def normalize_phone(phone: str) -> str:
    raw = (phone or "").strip()
    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 8 or len(digits) > 15:
        raise ValueError("Enter a phone number with 8 to 15 digits. Include the country code.")
    return f"+{digits}" if has_plus else digits
