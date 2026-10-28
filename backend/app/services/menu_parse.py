"""Turn an uploaded menu into suggested items.

Text and CSV are parsed with a small heuristic so the owner can confirm
them. Photos go to the stub: there is no OCR and no LLM in Sprint 1.
PDFs use text extraction only. Anything we cannot read comes back as an
empty suggestion with parser = "stub". Items are not saved until the owner
confirms them on a separate call.
"""

from __future__ import annotations

import csv
import io
import re

PRICE = r"(?:₹|rs\.?|inr|sgd|s\$|\$)?\s*(\d+(?:[.,]\d{1,2})?)"
LINE = re.compile(rf"^\s*(.+?)(?:\s[-–—|:]\s*|\s*,\s*|\s+){PRICE}\s*$", re.IGNORECASE)

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".heif")


def _price(raw: str) -> str | None:
    cleaned = raw.replace(",", ".")
    if cleaned.count(".") > 1:
        return None
    whole, _, frac = cleaned.partition(".")
    if not whole.isdigit():
        return None
    if frac and (len(frac) > 2 or not frac.isdigit()):
        return None
    return f"{int(whole)}.{(frac + '00')[:2]}"


def parse_menu_text(text: str) -> list[dict]:
    stripped = text.strip()
    if not stripped:
        return []
    items = _parse_menu_csv(stripped)
    if items:
        return items
    found = []
    for line in stripped.splitlines():
        match = LINE.match(line.strip())
        if not match:
            continue
        name = match.group(1).strip(" -–—|:")
        price = _price(match.group(2))
        if len(name) < 2 or price is None:
            continue
        found.append({"name": name, "price": price})
    return found


def _parse_menu_csv(text: str) -> list[dict]:
    """Use the CSV path only when the header actually names items and prices."""
    try:
        reader = csv.DictReader(io.StringIO(text))
    except csv.Error:
        return []
    if not reader.fieldnames:
        return []
    fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    name_key = next((fields[key] for key in ("name", "item", "item name", "dish") if key in fields), None)
    price_key = next((fields[key] for key in ("price", "rate", "amount") if key in fields), None)
    if not name_key or not price_key:
        return []
    items = []
    for row in reader:
        name = (row.get(name_key) or "").strip()
        price = _price(re.sub(r"[^0-9.,]", "", row.get(price_key) or ""))
        if len(name) < 2 or price is None:
            continue
        items.append({"name": name, "price": price})
    return items


def extract_upload_text(filename: str, data: bytes) -> tuple[str, str]:
    """Return (text, how_it_was_read). how is 'text', 'pdf-text' or 'stub'."""
    name = (filename or "menu").lower()
    if name.endswith(IMAGE_SUFFIXES):
        return "", "stub"
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError:
            return "", "stub"
        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:
            return "", "stub"
        return text, "pdf-text" if text.strip() else "stub"
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(encoding), "text"
        except UnicodeDecodeError:
            continue
    return "", "stub"


def suggest_menu(filename: str, data: bytes) -> dict:
    text, how = extract_upload_text(filename, data)
    if how == "stub" or not text.strip():
        return {
            "parser": "stub",
            "items": [],
            "note": (
                "No language model is connected, and photos are not read in this build. "
                "Type the items below, or upload a CSV or text menu (one dish per line: name, price). "
                "Nothing is saved until you confirm."
            ),
        }
    items = parse_menu_text(text)
    if how == "pdf-text" and not items:
        return {
            "parser": "stub",
            "items": [],
            "note": "The PDF had no text we could turn into dishes. Type the items, then confirm.",
        }
    return {
        "parser": "heuristic",
        "items": items,
        "note": "Check every row. Prices and names are a guess from the file, not a model. Nothing is saved until you confirm.",
    }
