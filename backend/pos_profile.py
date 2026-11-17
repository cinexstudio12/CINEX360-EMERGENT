"""Understand any POS export: read it, profile its columns, propose a mapping, turn rows into bills.

Pure functions only (no database), so the importer's behaviour is easy to reason about and test.
"""
import csv
import hashlib
import io
import re
from collections import Counter
from datetime import date, datetime, time as dtime
from decimal import Decimal, InvalidOperation
from typing import Optional

import phonenumbers
from dateutil import parser as dateparser

from crm import normalize_phone

MAX_ROWS = 10000

# Canonical fields Cinex360 understands: key -> (label, required)
FIELDS = {
    "date": ("Date (or date & time)", True),
    "time": ("Time", False),
    "bill_ref": ("Bill / receipt no.", False),
    "amount": ("Amount paid", True),
    "quantity": ("Quantity", False),
    "unit_price": ("Price per item", False),
    "phone": ("Customer phone", False),
    "email": ("Customer email", False),
    "customer_ref": ("Customer / member ID", False),
    "customer_name": ("Customer name", False),
    "party_size": ("Party size / pax", False),
    "payment_method": ("Payment method", False),
    "item_name": ("Item", False),
    "item_category": ("Item category", False),
}

# Normalised header phrases that suggest each field (see norm_header)
SYNONYMS = {
    "date": ["date", "timestamp", "datetime", "date time", "created at", "created", "transaction date", "txn date",
             "order date", "business date", "sale date", "sales date", "closed at", "paid at", "day", "trans date"],
    "time": ["time", "order time", "close time", "closed time", "transaction time", "txn time", "paid time"],
    "bill_ref": ["receipt no", "receipt number", "receipt", "bill no", "bill number", "bill", "order no", "order number",
                 "order id", "invoice no", "invoice number", "invoice", "transaction id", "txn id", "transaction no",
                 "check no", "check", "docket", "ref", "reference", "order"],
    "amount": ["total", "grand total", "net total", "total amount", "amount", "net sales", "net amount", "total price",
               "amount paid", "paid", "sales", "nett", "nett total", "total sgd", "total s", "bill total", "line total"],
    "quantity": ["quantity", "qty", "units", "count"],
    "unit_price": ["price per item", "unit price", "price", "item price", "rate"],
    "phone": ["mobile", "phone", "phone number", "phone no", "mobile number", "mobile no", "contact", "contact no",
              "contact number", "tel", "hp", "handphone", "customer mobile", "customer phone", "member mobile"],
    "email": ["email", "e mail", "email address", "customer email"],
    "customer_ref": ["customer id", "member id", "member no", "membership no", "membership id", "customer no",
                     "customer code", "customer number", "loyalty id", "card no", "member code"],
    "customer_name": ["customer name", "name", "customer", "member name", "guest", "guest name", "member"],
    "party_size": ["pax", "covers", "guests", "party size", "no of pax", "persons", "guest count"],
    "payment_method": ["payment method", "payment", "payment type", "payment mode", "tender", "paid by", "mode of payment"],
    "item_name": ["item name", "item", "product", "product name", "menu item", "dish", "description", "item description"],
    "item_category": ["item category", "category", "group", "department", "menu category", "item group"],
}
# Words that rule a header out as the bill total
NOT_AMOUNT = ("sub", "tax", "gst", "service", "discount", "per", "unit", "cost", "tip", "change", "rounding", "svc")

_DATE_RE = re.compile(
    r"^\s*(\d{1,4})[/\-.](\d{1,2})[/\-.](\d{1,4})"
    r"(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AaPp]\.?[Mm]\.?)?)?\s*(?:Z|[+-]\d{2}:?\d{2})?\s*$"
)
_TIME_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp]\.?[Mm]\.?)?\s*$")
_MONTH_RE = re.compile(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_NUM_RE = re.compile(r"^\(?-?(?:s\$|sgd|\$)?\s*-?\d[\d,]*(?:\.\d+)?\)?$", re.I)
_TOTAL_ROW_RE = re.compile(r"(?i)^\s*(grand\s*total|sub\s*total|total|totals|summary|net\s*total)\b")


# --- Reading files -----------------------------------------------------------

def _cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M") if (v.hour or v.minute) else v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dtime):
        return v.strftime("%H:%M")
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v).strip()


def read_table(data: bytes, filename: str = "") -> tuple[str, list[list[str]]]:
    """Return (format, rows of cell text) for a CSV or Excel file."""
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise ValueError("That Excel file couldn't be opened. Try saving it again, or export as CSV.")
        # The sheet with the most rows is almost always the data
        best = []
        for ws in wb.worksheets:
            rows = [[_cell_text(c) for c in r] for r in ws.iter_rows(values_only=True)]
            rows = [r for r in rows if any(r)]
            if len(rows) > len(best):
                best = rows
        return "xlsx", best
    if name.endswith(".xls"):
        raise ValueError("Old .xls files aren't supported. In Excel, save it as .xlsx or CSV.")
    text = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):  # latin-1 never fails
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    return "csv", [r for r in rows if any(r)]


def _looks_like_value(cell: str) -> bool:
    return bool(_DATE_RE.match(cell) or _NUM_RE.match(cell.replace(" ", "")) or _TIME_RE.match(cell))


def split_table(rows: list[list[str]]) -> tuple[list[str], list[list[str]], dict]:
    """Find the header row (skipping report titles above it) and drop total/summary rows at the end."""
    if not rows:
        raise ValueError("The file is empty")
    width = max(len(r) for r in rows[:50])
    header_idx = 0
    for i, r in enumerate(rows[:15]):
        filled = [c for c in r if c]
        if len(filled) >= max(2, int(width * 0.6)) and sum(not _looks_like_value(c) for c in filled) >= len(filled) * 0.8:
            header_idx = i
            break
    headers = [h or f"Column {j + 1}" for j, h in enumerate((rows[header_idx] + [""] * width)[:width])]
    # Make duplicate header names unique so mappings stay unambiguous
    seen = Counter()
    for j, h in enumerate(headers):
        seen[h] += 1
        if seen[h] > 1:
            headers[j] = f"{h} ({seen[h]})"
    body = [(r + [""] * width)[:width] for r in rows[header_idx + 1:]]
    footer = 0
    while body:
        last = body[-1]
        filled = sum(1 for c in last if c)
        if any(_TOTAL_ROW_RE.match(c) for c in last[:3] if c) or filled < max(2, width * 0.3):
            body.pop()
            footer += 1
        else:
            break
    return headers, body, {"title_rows": header_idx, "footer_rows": footer}


def fingerprint(headers: list[str]) -> str:
    return hashlib.sha256("|".join(norm_header(h) for h in headers).encode()).hexdigest()[:32]


def norm_header(h: str) -> str:
    h = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", h)  # CustomerName -> Customer Name
    return re.sub(r"\s+", " ", re.sub(r"[_\-./#():\[\]]+", " ", h)).strip().lower()


# --- Value parsing -----------------------------------------------------------

def parse_amount(s) -> Optional[Decimal]:
    if s is None or not str(s).strip():
        return None
    raw = str(s).strip()
    negative = (raw.startswith("(") and raw.endswith(")")) or raw.startswith("-")
    cleaned = re.sub(r"(?i)s\$|sgd|\$|,|\s|\(|\)|-", "", raw)
    try:
        value = Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"Couldn't read the amount \u201c{raw}\u201d")
    return -value if negative else value


def _is_number(s: str) -> bool:
    return bool(_NUM_RE.match(s.replace(" ", "")))


def _hour(h: str, ampm: Optional[str]) -> int:
    h = int(h)
    if ampm:
        pm = ampm.lower().startswith("p")
        h = (h % 12) + (12 if pm else 0)
    return h


def parse_when(date_s: Optional[str], time_s: Optional[str], date_order: str, default_date: Optional[date], tz) -> datetime:
    """Parse a date (optionally with time) plus an optional separate time, using an explicit date order."""
    date_s = (date_s or "").strip()
    time_s = (time_s or "").strip()
    if not date_s:
        if not default_date:
            raise ValueError("Missing date")
        date_s = default_date.isoformat()
    shown = f"{date_s} {time_s}".strip()
    m = _DATE_RE.match(date_s)
    try:
        if m:
            a, b, c, hh, mm, ss, ampm = m.groups()
            if len(a) == 4:
                y, mo, d = int(a), int(b), int(c)
            elif date_order == "mdy":
                mo, d, y = int(a), int(b), int(c)
            else:  # dmy, and the fallback for ambiguous files
                d, mo, y = int(a), int(b), int(c)
            if y < 100:
                y += 2000
            dt = datetime(y, mo, d, _hour(hh, ampm) if hh else 0, int(mm or 0), int(ss or 0))
        else:
            dt = dateparser.parse(date_s, dayfirst=date_order == "dmy", yearfirst=date_order == "ymd")
        if time_s:
            t = _TIME_RE.match(time_s)
            if not t:
                raise ValueError
            dt = dt.replace(hour=_hour(t.group(1), t.group(3)), minute=int(t.group(2)), second=0)
    except (ValueError, OverflowError, TypeError):
        raise ValueError(f"Couldn't read the date/time \u201c{shown}\u201d")
    return dt.replace(tzinfo=tz) if dt.tzinfo is None else dt


# --- Profiling and mapping ---------------------------------------------------

def profile_column(values: list[str]) -> dict:
    vals = [v for v in values if v][:300]
    n = len(vals) or 1
    dmy = mdy = ymd = 0
    dates = datetimes = 0
    for v in vals:
        m = _DATE_RE.match(v)
        if m:
            dates += 1
            if m.group(4):
                datetimes += 1
            a, b = m.group(1), m.group(2)
            if len(a) == 4:
                ymd += 1
            elif int(a) > 12:
                dmy += 1
            elif int(b) > 12:
                mdy += 1
        elif _MONTH_RE.search(v) and re.search(r"\d", v):
            dates += 1
            if re.search(r"\d:\d\d", v):
                datetimes += 1
    nums = [v for v in vals if _is_number(v)]
    ints = []
    for v in nums:
        try:
            f = float(re.sub(r"(?i)s\$|sgd|\$|,|\(|\)", "", v))
            if f.is_integer():
                ints.append(f)
        except ValueError:
            pass
    phones = 0
    for v in vals[:100]:
        digits = re.sub(r"\D", "", v)
        if 8 <= len(digits) <= 13:
            try:
                if phonenumbers.is_valid_number(phonenumbers.parse(v, "SG")):
                    phones += 1
            except phonenumbers.NumberParseException:
                pass
    return {
        "fill": round(len([v for v in values if v]) / (len(values) or 1), 2),
        "date": dates / n, "datetime": datetimes / n,
        "time": sum(1 for v in vals if _TIME_RE.match(v)) / n,
        "number": len(nums) / n,
        "integer": len(ints) / n,
        "max_int": max(ints) if ints else None,
        "phone": phones / min(n, 100),
        "email": sum(1 for v in vals if _EMAIL_RE.match(v)) / n,
        "letters": sum(1 for v in vals if re.search(r"[A-Za-z]{2}", v)) / n,
        "distinct": len(set(vals)) / n,
        "order_votes": {"dmy": dmy, "mdy": mdy, "ymd": ymd},
    }


def _header_score(field: str, h: str) -> int:
    best = 0
    for syn in SYNONYMS[field]:
        if h == syn:
            best = max(best, 4 if " " in syn else 3)
        elif re.search(rf"(^| ){re.escape(syn)}( |$)", h):
            best = max(best, 2)
    if field == "amount" and best and any(w in h.split() or h.startswith(w) for w in NOT_AMOUNT):
        return 0
    return best


def _value_score(field: str, p: dict) -> Optional[int]:
    """Bonus for values that fit the field; None when the values rule the column out."""
    if field == "date":
        return (4 if p["datetime"] > 0.8 else 3) if p["date"] > 0.8 else None
    if field == "time":
        return 3 if p["time"] > 0.8 else None
    if field in ("amount", "unit_price"):
        return 1 if p["number"] > 0.9 else None
    if field in ("quantity", "party_size"):
        if p["integer"] < 0.9 or p["max_int"] is None:
            return None
        return 1 if p["max_int"] <= (1000 if field == "quantity" else 60) else None
    if field == "phone":
        return 5 if p["phone"] > 0.6 else (1 if p["phone"] > 0.3 else None)
    if field == "email":
        return 5 if p["email"] > 0.6 else None
    if field == "bill_ref":
        return 1 if p["distinct"] > 0.3 and p["date"] < 0.2 else None
    if field == "customer_ref":
        return 1 if p["letters"] < 0.5 and p["date"] < 0.2 and p["phone"] < 0.3 else None
    if field in ("customer_name", "item_name", "item_category", "payment_method"):
        return 1 if p["letters"] > 0.8 and p["email"] < 0.2 else None
    return 0


def detect_date_order(profile: Optional[dict]) -> tuple[str, bool]:
    """Return (order, certain). Singapore convention (day first) when the values can't tell."""
    if not profile:
        return "dmy", False
    v = profile["order_votes"]
    if v["ymd"] and not v["dmy"] and not v["mdy"]:
        return "ymd", True
    if v["mdy"] and not v["dmy"]:
        return "mdy", True
    if v["dmy"] and not v["mdy"]:
        return "dmy", True
    return "dmy", False


def propose(headers: list[str], rows: list[list[str]]) -> dict:
    """Propose a field -> header mapping, with confidence, date order and row shape."""
    profiles = [profile_column([r[j] for r in rows[:500]]) for j in range(len(headers))]
    normed = [norm_header(h) for h in headers]
    scored = []
    for field in FIELDS:
        for j, h in enumerate(normed):
            if profiles[j]["fill"] == 0:
                continue
            hs = _header_score(field, h)
            vs = _value_score(field, profiles[j])
            if vs is None:
                continue
            # Phones and emails are recognisable from values alone; everything else needs a header hint
            if hs == 0 and not (field in ("phone", "email") and vs >= 5) and not (field == "date" and vs >= 4):
                continue
            scored.append((hs + vs, field, j))
    mapping, confidence, used = {}, {}, set()
    for score, field, j in sorted(scored, key=lambda x: -x[0]):
        if field in mapping or j in used:
            continue
        mapping[field] = headers[j]
        confidence[field] = "high" if score >= 5 else "medium" if score >= 3 else "low"
        used.add(j)
    # A date column that already carries the time makes a separate time column unnecessary
    if "date" in mapping and "time" in mapping:
        if profiles[headers.index(mapping["date"])]["datetime"] > 0.8:
            mapping.pop("time"); confidence.pop("time")

    date_profile = profiles[headers.index(mapping["date"])] if "date" in mapping else None
    order, certain = detect_date_order(date_profile)
    items = "item_name" in mapping or "quantity" in mapping or "unit_price" in mapping
    ref_repeats = "bill_ref" in mapping and profiles[headers.index(mapping["bill_ref"])]["distinct"] < 0.95
    return {
        "mapping": mapping,
        "confidence": confidence,
        "options": {"date_order": order, "row_shape": "items" if items and (ref_repeats or "bill_ref" not in mapping) else "bills"},
        "date_order_certain": certain,
        "columns": [
            {"header": h, "samples": [r[j] for r in rows if r[j]][:3], "fill": profiles[j]["fill"]}
            for j, h in enumerate(headers)
        ],
    }


# --- Interpreting rows into bills --------------------------------------------

def _dedupe_key(bill: dict) -> str:
    if bill["bill_ref"]:
        return f"ref:{bill['bill_ref']}"[:80]
    who = bill["phone"] or bill["email"] or bill["customer_ref"] or ""
    raw = f"{bill['visited_at'].isoformat()}|{bill['amount']}|{who}|{len(bill['items'] or [])}"
    return "fp:" + hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:32]  # a dedupe key, not security


def interpret(headers, rows, mapping: dict, options: dict, tz, default_date: Optional[date], latest_allowed: datetime):
    """Turn raw rows into bills. Returns (bills, errors, warnings); errors and warnings are (row, message)."""
    col = {f: headers.index(h) for f, h in mapping.items() if h in headers}
    if "date" not in col and not default_date:
        raise ValueError("Choose the date column, or set a date for rows without one")
    get = lambda r, f: (r[col[f]].strip() if f in col else "")  # noqa: E731
    order = options.get("date_order", "dmy")
    by_items = options.get("row_shape") == "items"
    errors, warnings, lines = [], [], []
    for i, r in enumerate(rows, start=1):
        try:
            time_s = get(r, "time") if mapping.get("time") != mapping.get("date") else ""
            when = parse_when(get(r, "date"), time_s, order, default_date, tz)
            if when > latest_allowed:
                raise ValueError("Date is in the future")
            amount = parse_amount(get(r, "amount"))
            qty = parse_amount(get(r, "quantity")) if get(r, "quantity") else None
            unit = parse_amount(get(r, "unit_price")) if get(r, "unit_price") else None
            if amount is None and unit is not None:
                amount = (unit * (qty or 1)).quantize(Decimal("0.01"))
            if amount is not None and amount < 0:
                raise ValueError("Negative amount (refund?), skipped")
            party = None
            if get(r, "party_size"):
                try:
                    party = int(float(get(r, "party_size")))
                except ValueError:
                    raise ValueError(f"Couldn't read the party size \u201c{get(r, 'party_size')}\u201d")
                party = party if 1 <= party <= 500 else None
        except ValueError as e:
            errors.append((i, str(e)))
            continue
        phone = None
        if get(r, "phone"):
            try:
                phone = normalize_phone(get(r, "phone"))
            except ValueError:
                warnings.append((i, f"Phone \u201c{get(r, 'phone')}\u201d isn't valid; bill imported without it"))
        email = get(r, "email").lower() or None
        if email and not _EMAIL_RE.match(email):
            warnings.append((i, f"Email \u201c{email}\u201d isn't valid; bill imported without it"))
            email = None
        item = None
        if get(r, "item_name") or get(r, "item_category"):
            item = {"name": get(r, "item_name")[:120] or None, "category": get(r, "item_category")[:60] or None,
                    "quantity": float(qty) if qty is not None else None,
                    "amount": float(amount) if amount is not None else None}
        lines.append({
            "row": i, "visited_at": when, "amount": amount, "bill_ref": get(r, "bill_ref")[:100] or None,
            "phone": phone, "email": email, "customer_ref": get(r, "customer_ref")[:100] or None,
            "customer_name": get(r, "customer_name")[:120] or None, "party_size": party,
            "payment_method": get(r, "payment_method")[:40] or None, "item": item,
        })

    bills = []
    if by_items:
        groups = {}
        for ln in lines:
            key = ln["bill_ref"] or (ln["visited_at"].isoformat(), ln["phone"] or ln["email"] or ln["customer_ref"] or ln["customer_name"])
            groups.setdefault(key, []).append(ln)
        for group in groups.values():
            first = group[0]
            amounts = [g["amount"] for g in group if g["amount"] is not None]
            bill = {k: next((g[k] for g in group if g[k]), None) for k in
                    ("bill_ref", "phone", "email", "customer_ref", "customer_name", "payment_method")}
            bill.update({
                "rows": [g["row"] for g in group], "visited_at": first["visited_at"],
                "amount": sum(amounts, Decimal("0")) if amounts else None,
                "party_size": max((g["party_size"] for g in group if g["party_size"]), default=None),
                "items": [g["item"] for g in group if g["item"]] or None,
            })
            bills.append(bill)
    else:
        for ln in lines:
            bill = {k: v for k, v in ln.items() if k not in ("row", "item")}
            bill.update({"rows": [ln["row"]], "items": [ln["item"]] if ln["item"] else None})
            bills.append(bill)
    for b in bills:
        b["dedupe_key"] = _dedupe_key(b)
    return bills, errors, warnings
