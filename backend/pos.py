import csv
import io
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth import current_user, require_role
from db import get_session
import models
import pos_ai_map
import capture
import pos_photo
import pos_profile

# Importing sales data is for owners and managers; staff work with customers only
router = APIRouter(prefix="/pos", tags=["pos"], dependencies=[Depends(require_role("owner", "manager"))])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000
MAX_REPORTED = 100  # errors/warnings returned to the client

FIELDS = ("date", "time", "bill_no", "amount", "phone", "name", "party_size")
# Header words that suggest which column holds which field (best match first)
HEADER_HINTS = {
    "date": ("date", "business date", "transaction date", "order date", "day"),
    "time": ("time", "order time", "close time", "closed"),
    "bill_no": ("bill no", "bill", "receipt no", "receipt", "invoice", "order no", "order id", "transaction id", "check", "ref"),
    "amount": ("total", "grand total", "amount", "net sales", "net", "paid", "sales"),
    "phone": ("phone", "mobile", "contact", "tel", "hp"),
    "name": ("customer name", "customer", "name", "member"),
    "party_size": ("pax", "covers", "guests", "party size"),
}

PROVIDERS = [
    ("qashier", "Qashier", "Has an API, but it isn't public. We're asking Qashier for access to sales data."),
    ("vivipos", "VIVIPOS", "No public API. Until then, use a CSV export or a photo of the end-of-day report."),
    ("storehub", "StoreHub", "Not connected yet. Request it so we know to prioritise it."),
    ("eats365", "Eats365", "Not connected yet. Request it so we know to prioritise it."),
    ("raptor", "Raptor POS", "Not connected yet. Request it so we know to prioritise it."),
    ("square", "Square", "Has a public API. Planned."),
    ("xero", "Xero (daily sales)", "Many POS systems sync daily sales to Xero, which has a public API. Planned."),
]
PROVIDER_IDS = {p[0] for p in PROVIDERS}


# --- Parsing helpers ---------------------------------------------------------

def suggest_mapping(headers: List[str]) -> dict:
    lowered = [h.strip().lower() for h in headers]
    used, mapping = set(), {}
    for field in FIELDS:
        choice = None
        for hint in HEADER_HINTS[field]:
            exact = [i for i, h in enumerate(lowered) if h == hint and i not in used]
            contains = [i for i, h in enumerate(lowered) if hint in h and i not in used]
            if exact or contains:
                choice = (exact or contains)[0]
                break
        if choice is not None:
            used.add(choice)
            mapping[field] = headers[choice]
    return mapping


def read_csv(data: bytes) -> List[List[str]]:
    # latin-1 never fails, so one of these always decodes
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    return [r for r in rows if any(r)]


async def _outlet(session, business_id, outlet_id) -> models.Outlet:
    q = select(models.Outlet).where(models.Outlet.business_id == business_id, models.Outlet.archived_at.is_(None))
    if outlet_id:
        outlet = await session.scalar(q.where(models.Outlet.id == outlet_id))
        if outlet is None:
            raise HTTPException(status_code=422, detail="Unknown outlet")
    else:
        outlet = await session.scalar(q.order_by(models.Outlet.created_at).limit(1))
        if outlet is None:
            raise HTTPException(status_code=422, detail="Add an outlet first")
    return outlet


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 10 MB")
    if not data:
        raise HTTPException(status_code=422, detail="The file is empty")
    return data


# --- Schemas -----------------------------------------------------------------

class ImportRow(BaseModel):
    date: Optional[str] = None
    time: Optional[str] = None
    bill_no: Optional[str] = None
    amount: Optional[str] = None
    phone: Optional[str] = None
    name: Optional[str] = None
    party_size: Optional[str] = None

    @field_validator("*", mode="before")
    @classmethod
    def to_text(cls, v):
        return None if v is None else str(v)


class ImportIn(BaseModel):
    kind: Literal["csv", "photo"]
    filename: Optional[str] = Field(default=None, max_length=255)
    outlet_id: Optional[uuid.UUID] = None
    # Used for rows without a date (e.g. a CSV with only times, or a photo of one day's bills)
    default_date: Optional[date] = None
    day_first: bool = True
    create_customers: bool = True
    rows: List[ImportRow] = Field(min_length=1, max_length=MAX_ROWS)


class RowIssue(BaseModel):
    row: int
    message: str


class ImportResult(BaseModel):
    import_id: Optional[uuid.UUID]
    rows_total: int
    imported: int
    duplicates: int
    error_count: int
    errors: List[RowIssue]
    warnings: List[RowIssue]
    customers_matched: int
    customers_created: int
    revenue: float


class ImportOut(BaseModel):
    id: uuid.UUID
    kind: str
    filename: Optional[str]
    outlet_name: str
    rows_total: int
    imported_count: int
    duplicate_count: int
    error_count: int
    customers_matched: int
    customers_created: int
    revenue: float
    first_visit_at: Optional[datetime]
    last_visit_at: Optional[datetime]
    created_at: datetime


class SummaryIn(BaseModel):
    business_date: date
    outlet_id: Optional[uuid.UUID] = None
    gross_sales: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    bill_count: Optional[int] = Field(default=None, ge=0)
    covers: Optional[int] = Field(default=None, ge=0)
    source: Literal["photo", "manual"] = "manual"
    notes: Optional[str] = Field(default=None, max_length=500)


class SummaryOut(BaseModel):
    id: uuid.UUID
    business_date: date
    outlet_id: uuid.UUID
    outlet_name: str
    gross_sales: float
    bill_count: Optional[int]
    covers: Optional[int]
    source: str
    notes: Optional[str]
    updated_at: datetime


class IntegrationOut(BaseModel):
    id: str
    name: str
    description: str
    requested_at: Optional[datetime]


class IntegrationRequestIn(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


# --- Routes: CSV and photo ---------------------------------------------------

@router.post("/csv")
async def parse_csv(file: UploadFile = File(...), user: models.User = Depends(current_user)):
    """Read a CSV export and return its rows plus a suggested column mapping. Nothing is saved yet."""
    if file.filename and not file.filename.lower().endswith((".csv", ".txt")):
        raise HTTPException(status_code=422, detail="Upload a .csv file. In Excel, use File → Save As → CSV.")
    rows = read_csv(await _read_upload(file))
    if len(rows) < 2:
        raise HTTPException(status_code=422, detail="The file needs a header row and at least one data row")
    headers, body = rows[0], rows[1:]
    if len(body) > MAX_ROWS:
        raise HTTPException(status_code=422, detail=f"The file has {len(body):,} rows; split it into files of up to {MAX_ROWS:,}")
    width = len(headers)
    body = [(r + [""] * width)[:width] for r in body]
    return {"filename": file.filename, "headers": headers, "rows": body, "suggested_mapping": suggest_mapping(headers)}


@router.post("/photo")
async def read_photo(file: UploadFile = File(...), user: models.User = Depends(current_user)):
    """Read a photographed POS report or receipt. Nothing is saved until the user confirms."""
    data = await _read_upload(file)
    await pos_photo.check_quota(user.business_id)
    try:
        result = await pos_photo.extract(data)
    except pos_photo.PhotoError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    return result.model_dump()


# --- Routes: imports ---------------------------------------------------------

async def commit_bills(session, user, outlet, bills, *, kind, filename, rows_total, errors, warnings,
                       create_customers, dry_run=False) -> dict:
    """Save interpreted bills as visits (or, with dry_run, only count what would happen).

    Customers are matched by phone, then email, then the POS's own customer ID, and created for
    unknown identities when create_customers is set. Bills already imported are skipped."""
    bid = user.business_id
    c = models.Customer
    keys = {b["dedupe_key"] for b in bills}
    existing = set(await session.scalars(
        select(models.Visit.dedupe_key).where(models.Visit.business_id == bid, models.Visit.dedupe_key.in_(keys))
    )) if keys else set()
    lookups = {}
    for field, column in (("phone", c.phone), ("email", c.email), ("customer_ref", c.pos_customer_ref)):
        values = {b[field] for b in bills if b.get(field)}
        lookups[field] = dict((await session.execute(
            select(column, c.id).where(c.business_id == bid, column.in_(values))
        )).all()) if values else {}

    import_id = uuid.uuid4()
    seen, duplicates, matched = set(), 0, set()
    new_customers, visits, sample = [], [], []
    revenue = Decimal("0")
    for b in bills:
        if b["dedupe_key"] in existing or b["dedupe_key"] in seen:
            duplicates += 1
            continue
        seen.add(b["dedupe_key"])
        customer_id = next((lookups[f][b[f]] for f in ("phone", "email", "customer_ref") if b.get(f) and b[f] in lookups[f]), None)
        if customer_id:
            matched.add(customer_id)
        elif create_customers and (b.get("phone") or b.get("email") or b.get("customer_ref")):
            customer_id = uuid.uuid4()
            for f in ("phone", "email", "customer_ref"):
                if b.get(f):
                    lookups[f][b[f]] = customer_id
            new_customers.append(models.Customer(
                id=customer_id, business_id=bid, phone=b.get("phone"), email=b.get("email"),
                pos_customer_ref=b.get("customer_ref"), full_name=b.get("customer_name"), acquisition_channel="import",
            ))
        revenue += b["amount"] or 0
        if len(sample) < 15:
            sample.append({
                "rows": b["rows"], "visited_at": b["visited_at"], "amount": float(b["amount"]) if b["amount"] is not None else None,
                "bill_ref": b.get("bill_ref"), "customer": b.get("customer_name") or b.get("phone") or b.get("email") or b.get("customer_ref"),
                "items": len(b["items"] or []), "payment_method": b.get("payment_method"),
            })
        visits.append(models.Visit(
            business_id=bid, outlet_id=outlet.id, customer_id=customer_id, visited_at=b["visited_at"],
            amount=b["amount"], party_size=b.get("party_size"), source="import", external_ref=b.get("bill_ref"),
            dedupe_key=b["dedupe_key"], payment_method=b.get("payment_method"), items=b.get("items"),
            recorded_by_user_id=user.id, import_id=import_id,
        ))

    result = {
        "import_id": import_id if visits and not dry_run else None,
        "rows_total": rows_total, "bills_total": len(bills), "imported": len(visits), "duplicates": duplicates,
        "error_count": len(errors), "errors": [RowIssue(row=r, message=m) for r, m in errors[:MAX_REPORTED]],
        "warnings": [RowIssue(row=r, message=m) for r, m in warnings[:MAX_REPORTED]],
        "customers_matched": len(matched), "customers_created": len(new_customers), "revenue": float(revenue),
        "sample": sample,
    }
    if dry_run or not visits:
        return result
    session.add(models.PosImport(
        id=import_id, business_id=bid, outlet_id=outlet.id, kind=kind, filename=filename,
        rows_total=rows_total, imported_count=len(visits), duplicate_count=duplicates,
        error_count=len(errors), customers_matched=len(matched), customers_created=len(new_customers),
        created_by_user_id=user.id,
    ))
    session.add_all(new_customers)
    session.add_all(visits)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="These bills were imported at the same moment by someone else. Try again.")
    # Customers may have claimed some of these bills (receipt QR) before they were imported
    result["claims_matched"] = await capture.match_claims(session, bid)
    # Item-level sales use up ingredients, for restaurants that keep recipes and stock
    if any(b.get("items") for b in bills):
        import inventory
        result["stock_usage"] = await inventory.deduct_for_import(session, bid, import_id)
    return result


def _latest_allowed() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=1)


@router.post("/imports", response_model=ImportResult, status_code=201)
async def create_import(payload: ImportIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Import rows that are already split into fields (used by the photo flow)."""
    outlet = await _outlet(session, user.business_id, payload.outlet_id)
    headers = ["date", "time", "bill_ref", "amount", "phone", "customer_name", "party_size"]
    rows = [[r.date or "", r.time or "", r.bill_no or "", r.amount or "", r.phone or "", r.name or "", r.party_size or ""]
            for r in payload.rows]
    options = {"date_order": "dmy" if payload.day_first else "mdy", "row_shape": "bills"}
    try:
        bills, errors, warnings = pos_profile.interpret(
            headers, rows, {h: h for h in headers}, options, ZoneInfo(outlet.timezone), payload.default_date, _latest_allowed(),
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = await commit_bills(
        session, user, outlet, bills, kind=payload.kind, filename=payload.filename, rows_total=len(payload.rows),
        errors=errors, warnings=warnings, create_customers=payload.create_customers,
    )
    await session.commit()
    return result


# --- Routes: adaptive file import --------------------------------------------
# Upload any CSV/Excel export -> we propose a mapping -> preview (nothing saved) -> import.

class FileMappingIn(BaseModel):
    mapping: dict[str, str]
    date_order: Literal["dmy", "mdy", "ymd"] = "dmy"
    row_shape: Literal["bills", "items"] = "bills"
    default_date: Optional[date] = None
    outlet_id: Optional[uuid.UUID] = None
    create_customers: bool = True
    remember_layout: bool = True


class PreviewBill(BaseModel):
    rows: List[int]
    visited_at: datetime
    amount: Optional[float]
    bill_ref: Optional[str]
    customer: Optional[str]
    items: int
    payment_method: Optional[str]


class PreviewOut(ImportResult):
    bills_total: int
    sample: List[PreviewBill]


async def _staged_file(session, user, file_id) -> models.PosImportFile:
    f = await session.scalar(select(models.PosImportFile).where(
        models.PosImportFile.id == file_id, models.PosImportFile.business_id == user.business_id))
    if f is None:
        raise HTTPException(status_code=404, detail="Upload not found. Upload the file again.")
    return f


def _check_mapping(payload: FileMappingIn, headers: list) -> dict:
    unknown = [k for k in payload.mapping if k not in pos_profile.FIELDS]
    missing = [h for h in payload.mapping.values() if h not in headers]
    if unknown or missing:
        raise HTTPException(status_code=422, detail=f"Unknown field or column: {', '.join(unknown + missing)}")
    if "amount" not in payload.mapping and "unit_price" not in payload.mapping:
        raise HTTPException(status_code=422, detail="Choose the column with the amount paid")
    return {k: v for k, v in payload.mapping.items() if v}


async def _interpret_file(session, user, f, payload: FileMappingIn):
    mapping = _check_mapping(payload, f.headers)
    outlet = await _outlet(session, user.business_id, payload.outlet_id)
    options = {"date_order": payload.date_order, "row_shape": payload.row_shape}
    try:
        bills, errors, warnings = pos_profile.interpret(
            f.headers, f.rows, mapping, options, ZoneInfo(outlet.timezone), payload.default_date, _latest_allowed(),
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return outlet, mapping, bills, errors, warnings


@router.post("/files", status_code=201)
async def upload_file(file: UploadFile = File(...), user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Stage an export (CSV or Excel) and propose how its columns map to Cinex360 fields."""
    data = await _read_upload(file)
    try:
        file_format, table = pos_profile.read_table(data, file.filename or "")
        headers, rows, skipped = pos_profile.split_table(table)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not rows:
        raise HTTPException(status_code=422, detail="The file needs a header row and at least one data row")
    if len(rows) > pos_profile.MAX_ROWS:
        raise HTTPException(status_code=422, detail=f"The file has {len(rows):,} rows; split it into files of up to {pos_profile.MAX_ROWS:,}")

    fp = pos_profile.fingerprint(headers)
    proposal = pos_profile.propose(headers, rows)
    source, notes = "auto", None
    layout = await session.scalar(select(models.PosImportLayout).where(
        models.PosImportLayout.business_id == user.business_id, models.PosImportLayout.fingerprint == fp))
    if layout:
        saved = layout.mapping
        proposal["mapping"] = {k: v for k, v in saved.get("mapping", {}).items() if v in headers}
        proposal["confidence"] = {k: "saved" for k in proposal["mapping"]}
        proposal["options"] = {**proposal["options"], **saved.get("options", {})}
        proposal["date_order_certain"] = True
        source = "saved"
    else:
        required_unsure = any(proposal["confidence"].get(f) != "high" for f in ("date", "amount"))
        if required_unsure and pos_ai_map.available():
            ai = await pos_ai_map.suggest(headers, rows)
            if ai:
                keep = {f: h for f, h in proposal["mapping"].items() if proposal["confidence"].get(f) == "high"}
                taken = set(keep.values())
                for f, h in ai["mapping"].items():
                    if f not in keep and h not in taken:
                        keep[f] = h
                        taken.add(h)
                        proposal["confidence"][f] = "ai"
                proposal["mapping"] = keep
                if not proposal["date_order_certain"]:
                    proposal["options"]["date_order"] = ai["options"]["date_order"]
                proposal["options"]["row_shape"] = ai["options"]["row_shape"]
                source, notes = "ai", ai["notes"]

    staged = models.PosImportFile(
        business_id=user.business_id, filename=file.filename, file_format=file_format, fingerprint=fp,
        headers=headers, rows=rows, skipped=skipped, created_by_user_id=user.id,
    )
    session.add(staged)
    await session.commit()
    return {
        "file_id": staged.id, "filename": file.filename, "file_format": file_format, "row_count": len(rows),
        "headers": headers, "skipped": skipped, "columns": proposal["columns"],
        "proposal": {
            "mapping": proposal["mapping"], "confidence": proposal["confidence"], "options": proposal["options"],
            "date_order_certain": proposal["date_order_certain"], "source": source, "notes": notes,
        },
        "fields": [{"key": k, "label": label, "required": req} for k, (label, req) in pos_profile.FIELDS.items()],
        "ai_available": pos_ai_map.available(),
    }


@router.post("/files/{file_id}/preview", response_model=PreviewOut)
async def preview_file(file_id: uuid.UUID, payload: FileMappingIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Interpret the whole file with this mapping and report what an import would do. Nothing is saved."""
    f = await _staged_file(session, user, file_id)
    outlet, _, bills, errors, warnings = await _interpret_file(session, user, f, payload)
    return await commit_bills(
        session, user, outlet, bills, kind="csv", filename=f.filename, rows_total=len(f.rows),
        errors=errors, warnings=warnings, create_customers=payload.create_customers, dry_run=True,
    )


@router.post("/files/{file_id}/import", response_model=PreviewOut, status_code=201)
async def import_file(file_id: uuid.UUID, payload: FileMappingIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    f = await _staged_file(session, user, file_id)
    outlet, mapping, bills, errors, warnings = await _interpret_file(session, user, f, payload)
    result = await commit_bills(
        session, user, outlet, bills, kind="csv", filename=f.filename, rows_total=len(f.rows),
        errors=errors, warnings=warnings, create_customers=payload.create_customers,
    )
    saved = {"mapping": mapping, "options": {"date_order": payload.date_order, "row_shape": payload.row_shape}}
    f.mapping = saved
    f.import_id = result["import_id"]
    if payload.remember_layout:
        stmt = pg_insert(models.PosImportLayout).values(
            business_id=user.business_id, fingerprint=f.fingerprint, headers=f.headers, mapping=saved,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_pos_import_layouts_fingerprint",
            set_={"mapping": stmt.excluded.mapping, "headers": stmt.excluded.headers,
                  "use_count": models.PosImportLayout.use_count + 1, "last_used_at": func.now()},
        )
        await session.execute(stmt)
    await session.commit()
    return result


@router.get("/imports", response_model=List[ImportOut])
async def list_imports(user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    v = models.Visit
    stats = (
        select(
            v.import_id.label("import_id"),
            func.coalesce(func.sum(v.amount), 0).label("revenue"),
            func.min(v.visited_at).label("first_visit_at"),
            func.max(v.visited_at).label("last_visit_at"),
        )
        .where(v.business_id == user.business_id, v.import_id.is_not(None))
        .group_by(v.import_id)
        .subquery()
    )
    pi = models.PosImport
    rows = await session.execute(
        select(pi, models.Outlet.name, stats.c.revenue, stats.c.first_visit_at, stats.c.last_visit_at)
        .join(models.Outlet, models.Outlet.id == pi.outlet_id)
        .outerjoin(stats, stats.c.import_id == pi.id)
        .where(pi.business_id == user.business_id)
        .order_by(pi.created_at.desc())
        .limit(50)
    )
    return [
        {
            "id": imp.id, "kind": imp.kind, "filename": imp.filename, "outlet_name": outlet_name,
            "rows_total": imp.rows_total, "imported_count": imp.imported_count, "duplicate_count": imp.duplicate_count,
            "error_count": imp.error_count, "customers_matched": imp.customers_matched,
            "customers_created": imp.customers_created, "revenue": float(revenue or 0),
            "first_visit_at": first, "last_visit_at": last, "created_at": imp.created_at,
        }
        for imp, outlet_name, revenue, first, last in rows
    ]


@router.delete("/imports/{import_id}", status_code=204)
async def undo_import(import_id: uuid.UUID, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Delete an import and every visit it created. Customers it created are kept."""
    if user.role not in ("owner", "manager"):
        raise HTTPException(status_code=403, detail="Only owners and managers can undo imports")
    imp = await session.scalar(
        select(models.PosImport).where(models.PosImport.id == import_id, models.PosImport.business_id == user.business_id)
    )
    if imp is None:
        raise HTTPException(status_code=404, detail="Import not found")
    await session.delete(imp)
    await session.commit()


# --- Routes: daily summaries -------------------------------------------------

def _summary_out(s: models.PosDailySummary, outlet_name: str) -> dict:
    return {
        "id": s.id, "business_date": s.business_date, "outlet_id": s.outlet_id, "outlet_name": outlet_name,
        "gross_sales": float(s.gross_sales), "bill_count": s.bill_count, "covers": s.covers,
        "source": s.source, "notes": s.notes, "updated_at": s.updated_at,
    }


@router.put("/daily-summaries", response_model=SummaryOut)
async def save_daily_summary(payload: SummaryIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Save a day's totals for an outlet, replacing any earlier figures for that day."""
    outlet = await _outlet(session, user.business_id, payload.outlet_id)
    if payload.business_date > datetime.now(ZoneInfo(outlet.timezone)).date():
        raise HTTPException(status_code=422, detail="Date can't be in the future")
    values = {
        "business_id": user.business_id, "outlet_id": outlet.id, "business_date": payload.business_date,
        "gross_sales": payload.gross_sales, "bill_count": payload.bill_count, "covers": payload.covers,
        "source": payload.source, "notes": payload.notes, "recorded_by_user_id": user.id,
    }
    stmt = pg_insert(models.PosDailySummary).values(**values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_pos_daily_summaries_outlet_date",
        set_={k: stmt.excluded[k] for k in ("gross_sales", "bill_count", "covers", "source", "notes", "recorded_by_user_id")}
        | {"updated_at": func.now()},
    ).returning(models.PosDailySummary)
    summary = (await session.execute(stmt)).scalar_one()
    await session.commit()
    return _summary_out(summary, outlet.name)


@router.get("/daily-summaries", response_model=List[SummaryOut])
async def list_daily_summaries(limit: int = 60, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if limit < 1 or limit > 366:
        raise HTTPException(status_code=400, detail="limit must be 1-366")
    rows = await session.execute(
        select(models.PosDailySummary, models.Outlet.name)
        .join(models.Outlet, models.Outlet.id == models.PosDailySummary.outlet_id)
        .where(models.PosDailySummary.business_id == user.business_id)
        .order_by(models.PosDailySummary.business_date.desc())
        .limit(limit)
    )
    return [_summary_out(s, name) for s, name in rows]


# --- Routes: integrations ----------------------------------------------------

@router.get("/integrations", response_model=List[IntegrationOut])
async def list_integrations(user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    requested = dict((await session.execute(
        select(models.IntegrationRequest.provider, models.IntegrationRequest.created_at)
        .where(models.IntegrationRequest.business_id == user.business_id)
    )).all())
    return [
        {"id": pid, "name": name, "description": desc, "requested_at": requested.get(pid)}
        for pid, name, desc in PROVIDERS
    ]


@router.post("/integrations/{provider}/request", response_model=IntegrationOut, status_code=201)
async def request_integration(provider: str, payload: IntegrationRequestIn, user: models.User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if provider not in PROVIDER_IDS:
        raise HTTPException(status_code=404, detail="Unknown provider")
    stmt = pg_insert(models.IntegrationRequest).values(
        business_id=user.business_id, provider=provider, note=payload.note, requested_by_user_id=user.id,
    ).on_conflict_do_nothing(constraint="uq_integration_requests_provider")
    await session.execute(stmt)
    await session.commit()
    requested_at = await session.scalar(
        select(models.IntegrationRequest.created_at).where(
            models.IntegrationRequest.business_id == user.business_id, models.IntegrationRequest.provider == provider
        )
    )
    name, desc = next((n, d) for p, n, d in PROVIDERS if p == provider)
    return {"id": provider, "name": name, "description": desc, "requested_at": requested_at}
