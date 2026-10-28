"""Turn a POS export into bills.

The owner confirms the column mapping once. We save it on the outlet and
reuse it. Re-uploading the same bills is a no-op because each bill gets a
dedupe key. Customer phone numbers are hashed always; the raw number is
stored only when the owner sets a consent basis.

Decimal amounts are strings so a total cannot pick up binary float noise.
Dates are interpreted with the outlet's date_order. ISO dates always work.
Slash dates fail closed when date_order is not set, rather than guessing
a country's convention in code.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo

MAX_ROWS = 20_000

MONEY_QUANTUM = Decimal("0.01")


@dataclass
class RowFailure:
    row: int
    error: str


@dataclass
class ImportPlan:
    bills: list[dict] = field(default_factory=list)
    skipped_duplicates: int = 0
    failures: list[RowFailure] = field(default_factory=list)


def parse_csv_text(text: str) -> tuple[list[str], list[dict]]:
    if not text.strip():
        raise ValueError("The file is empty.")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("The first row should be the column names from the POS export.")
    headers = []
    seen = set()
    for name in reader.fieldnames:
        if name is None:
            continue
        clean = name.strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        headers.append(clean)
    if not headers:
        raise ValueError("The first row should be the column names from the POS export.")
    rows: list[dict] = []
    for raw in reader:
        if raw is None:
            continue
        row = {}
        blank = True
        for header in headers:
            value = (raw.get(header) or "").strip()
            row[header] = value
            if value:
                blank = False
        if not blank:
            rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError(f"This file has more than {MAX_ROWS} data rows. Split it and upload the parts.")
    if not rows:
        raise ValueError("The file has column names but no data rows.")
    return headers, rows


def decode_csv_bytes(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _norm_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def suggest_mapping(headers: list[str], synonyms: dict[str, list[str]]) -> dict[str, str]:
    """Pick at most one column per field. Longer synonym matches win."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    scored: list[tuple[int, str, str]] = []
    for header in headers:
        normalised = _norm_header(header)
        if not normalised:
            continue
        for field_name, words in synonyms.items():
            best = 0
            for word in words:
                if normalised == word or f" {word} " in f" {normalised} ":
                    best = max(best, len(word))
            if best:
                scored.append((best, field_name, header))
    scored.sort(key=lambda item: item[0], reverse=True)
    used_fields: set[str] = set()
    for _score, field_name, header in scored:
        if field_name in used_fields or header in used:
            continue
        mapping[field_name] = header
        used_fields.add(field_name)
        used.add(header)
    return mapping


def parse_money(value: str) -> Decimal:
    raw = value.strip()
    if not raw:
        raise ValueError("amount is empty")
    negative = raw.startswith("-") or (raw.startswith("(") and raw.endswith(")"))
    cleaned = re.sub(r"[^0-9.]", "", raw)
    if cleaned.count(".") > 1 or not cleaned:
        raise ValueError("amount is not a number")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("amount is not a number") from exc
    if negative:
        amount = -amount
    return amount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def parse_bill_datetime(value: str, date_order: str | None) -> datetime:
    """Return a naive datetime in the outlet's wall clock."""
    text = value.strip()
    if not text:
        raise ValueError("date is empty")
    iso_formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    )
    for fmt in iso_formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    ordered = {
        "DMY": (
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%d-%m-%Y",
            "%d %b %Y %H:%M",
            "%d %b %Y",
        ),
        "MDY": (
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %H:%M",
            "%m/%d/%Y",
            "%m-%d-%Y %H:%M:%S",
            "%m-%d-%Y %H:%M",
            "%m-%d-%Y",
            "%b %d %Y %H:%M",
            "%b %d %Y",
        ),
        "YMD": (
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%Y/%m/%d",
        ),
    }
    if date_order not in ordered:
        raise ValueError(
            "this date is not ISO (YYYY-MM-DD). Set date order on the outlet before importing it."
        )
    for fmt in ordered[date_order]:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError("date could not be read")


def to_utc_iso(naive: datetime, timezone_name: str | None) -> str | None:
    if not timezone_name:
        return None
    aware = naive.replace(tzinfo=ZoneInfo(timezone_name))
    return aware.astimezone(timezone.utc).isoformat()


def hash_phone(phone: str, pepper: str) -> str:
    normalised = re.sub(r"\D", "", phone)
    return hashlib.sha256(f"{pepper}:{normalised}".encode("utf-8")).hexdigest()


def dedupe_key(outlet_id: str, *, bill_id: str, bill_datetime: str, bill_total: str, covers: int | None) -> str:
    """Same bill twice -> same key. A bill number wins over the fallback fingerprint."""
    if bill_id:
        raw = f"{outlet_id}|bill|{bill_id.strip().lower()}"
    else:
        raw = f"{outlet_id}|{bill_datetime}|{bill_total}|{covers if covers is not None else ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cell(row: dict, mapping: dict, field_name: str) -> str:
    header = mapping.get(field_name)
    if not header:
        return ""
    return (row.get(header) or "").strip()


def _parse_covers(value: str) -> int | None:
    if not value:
        return None
    cleaned = re.sub(r"[^0-9]", "", value)
    if not cleaned:
        raise ValueError("covers is not a number")
    return int(cleaned)


def _parse_items(value: str) -> list[dict]:
    if not value:
        return []
    parts = re.split(r"[;|]", value)
    items = []
    for part in parts:
        name = part.strip()
        if name:
            items.append({"name": name})
    return items


def build_bill(
    row: dict,
    mapping: dict,
    *,
    outlet_id: str,
    date_order: str | None,
    timezone_name: str | None,
    outlet_currency: str | None,
    consent_basis: str | None,
    pepper: str,
    import_id: str,
    row_number: int,
) -> dict:
    """Build one bill document or raise ValueError with a short reason."""
    raw_when = _cell(row, mapping, "bill_datetime")
    raw_total = _cell(row, mapping, "bill_total")
    if not raw_when or not raw_total:
        raise ValueError("date and bill total are required")
    when = parse_bill_datetime(raw_when, date_order)
    total = parse_money(raw_total)
    covers = _parse_covers(_cell(row, mapping, "covers"))
    bill_id = _cell(row, mapping, "bill_id")
    phone = _cell(row, mapping, "phone")
    currency = _cell(row, mapping, "currency").upper() or outlet_currency
    if currency and not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("currency must be a 3-letter code")
    local_iso = when.strftime("%Y-%m-%dT%H:%M:%S")
    document = {
        "outlet_id": outlet_id,
        "bill_id": bill_id or None,
        "bill_datetime": local_iso,
        "timezone": timezone_name,
        "bill_datetime_utc": to_utc_iso(when, timezone_name),
        "bill_total": f"{total:.2f}",
        "currency": currency,
        "covers": covers,
        "items": _parse_items(_cell(row, mapping, "items")),
        "customer_phone_hash": hash_phone(phone, pepper) if phone else None,
        "customer_phone_raw": phone if phone and consent_basis else None,
        "consent_basis": consent_basis if phone and consent_basis else None,
        "dedupe_key": dedupe_key(
            outlet_id,
            bill_id=bill_id,
            bill_datetime=local_iso,
            bill_total=f"{total:.2f}",
            covers=covers,
        ),
        "source": "csv",
        "import_id": import_id,
        "source_row": row_number,
        "time_missing": when.hour == 0 and when.minute == 0 and when.second == 0 and ":" not in raw_when,
    }
    return document


def plan_import(
    rows: list[dict],
    mapping: dict,
    *,
    outlet_id: str,
    existing_keys: set[str],
    date_order: str | None,
    timezone_name: str | None,
    outlet_currency: str | None,
    consent_basis: str | None,
    pepper: str,
    import_id: str,
) -> ImportPlan:
    if "bill_datetime" not in mapping or "bill_total" not in mapping:
        raise ValueError("Map a column to the date and a column to the bill total before importing.")
    plan = ImportPlan()
    seen = set(existing_keys)
    for index, row in enumerate(rows, start=2):
        try:
            bill = build_bill(
                row,
                mapping,
                outlet_id=outlet_id,
                date_order=date_order,
                timezone_name=timezone_name,
                outlet_currency=outlet_currency,
                consent_basis=consent_basis,
                pepper=pepper,
                import_id=import_id,
                row_number=index,
            )
        except ValueError as exc:
            plan.failures.append(RowFailure(row=index, error=str(exc)))
            continue
        if bill["dedupe_key"] in seen:
            plan.skipped_duplicates += 1
            continue
        seen.add(bill["dedupe_key"])
        plan.bills.append(bill)
    return plan
