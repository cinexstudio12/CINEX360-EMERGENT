"""CSV upload for POS bills.

Preview stores the file for one hour so the owner can fix the mapping
without choosing the file twice. Import writes bills and saves the mapping
on the outlet. Uploading the same bills again does not double-count.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app import reference
from app.deps import current_user
from app.services.audit import write_audit
from app.services.clock import utcnow
from app.services.csv_import import decode_csv_bytes, parse_csv_text, plan_import, suggest_mapping
router = APIRouter(prefix="/api/outlet", tags=["bills"])

MAX_CSV_BYTES = 8 * 1024 * 1024
CONSENT_OK = "owner_confirmed_pos_consent"
MAPPING_FIELDS = {"bill_datetime", "bill_total", "covers", "bill_id", "phone", "items", "currency"}


class ImportBody(BaseModel):
    token: str = Field(min_length=8, max_length=80)
    mapping: dict[str, str]
    consent_basis: str | None = None


def _upload_path(settings, token: str):
    return settings.data_dir / "uploads" / f"{token}.json"


def _read_preview(settings, token: str, outlet_id: str) -> dict:
    path = _upload_path(settings, token)
    if not path.exists():
        raise HTTPException(status_code=400, detail="That upload expired. Choose the file again.")
    preview = json.loads(path.read_text(encoding="utf-8"))
    if preview.get("outlet_id") != outlet_id:
        raise HTTPException(status_code=404, detail="That upload was not found.")
    created = preview.get("created_at") or ""
    if created < (utcnow() - timedelta(hours=24)).isoformat():
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="That upload expired. Choose the file again.")
    return preview


@router.post("/bills/preview", summary="Read headers and suggest a column mapping")
async def preview_bills(
    request: Request,
    user: dict = Depends(current_user),
    file: UploadFile = File(...),
):
    name = file.filename or "export.csv"
    if not name.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Sprint 1 accepts a CSV file. In your POS, export the report as CSV.",
        )
    data = await file.read()
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(status_code=400, detail="CSV files need to be under 8 MB.")
    try:
        headers, rows = parse_csv_text(decode_csv_bytes(data))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = str(uuid.uuid4())
    preview = {
        "token": token,
        "outlet_id": user["outlet_id"],
        "filename": name,
        "created_at": utcnow().isoformat(),
        "headers": headers,
        "rows": rows,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    path = _upload_path(request.app.state.settings, token)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(preview, ensure_ascii=False), encoding="utf-8")
    saved = await request.app.state.repo.find_one("column_mappings", {"outlet_id": user["outlet_id"]})
    return {
        "token": token,
        "filename": name,
        "headers": headers,
        "row_count": len(rows),
        "sample_rows": rows[:8],
        "suggested_mapping": suggest_mapping(headers, reference.column_synonyms()),
        "saved_mapping": (saved or {}).get("mapping") or {},
    }


@router.post("/bills/import", summary="Import bills with a confirmed mapping")
async def import_bills(body: ImportBody, request: Request, user: dict = Depends(current_user)):
    if body.consent_basis not in (None, CONSENT_OK):
        raise HTTPException(
            status_code=400,
            detail="Consent basis must be empty, or owner_confirmed_pos_consent.",
        )
    unknown_fields = set(body.mapping) - MAPPING_FIELDS
    if unknown_fields:
        raise HTTPException(status_code=400, detail="The mapping contains a field this importer does not store.")
    preview = _read_preview(request.app.state.settings, body.token, user["outlet_id"])
    headers = set(preview["headers"])
    for header in body.mapping.values():
        if header not in headers:
            raise HTTPException(status_code=400, detail=f"“{header}” is not a column in this file.")
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    config = await repo.find_one("outlet_configs", {"outlet_id": outlet_id}) or {}
    existing = await repo.find_many("bills", {"outlet_id": outlet_id}, limit=20000)
    existing_keys = {bill["dedupe_key"] for bill in existing}
    import_id = str(uuid.uuid4())
    try:
        plan = plan_import(
            preview["rows"],
            body.mapping,
            outlet_id=outlet_id,
            existing_keys=existing_keys,
            date_order=config.get("date_order"),
            timezone_name=config.get("timezone"),
            outlet_currency=config.get("currency"),
            consent_basis=body.consent_basis,
            pepper=request.app.state.settings.phone_hash_pepper,
            import_id=import_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    now = utcnow().isoformat()
    for bill in plan.bills:
        bill["id"] = str(uuid.uuid4())
        bill["created_at"] = now
        await repo.insert("bills", bill)
    prior = await repo.find_many("imports", {"outlet_id": outlet_id, "sha256": preview["sha256"]}, limit=5)
    import_doc = {
        "id": import_id,
        "outlet_id": outlet_id,
        "filename": preview["filename"],
        "sha256": preview["sha256"],
        "inserted": len(plan.bills),
        "skipped_duplicates": plan.skipped_duplicates,
        "failed_rows": [{"row": item.row, "error": item.error} for item in plan.failures],
        "created_at": now,
        "actor_user_id": user["id"],
    }
    await repo.insert("imports", import_doc)
    await repo.replace_one(
        "column_mappings",
        {"outlet_id": outlet_id},
        {"outlet_id": outlet_id, "mapping": body.mapping, "updated_at": now},
        upsert=True,
    )
    if plan.bills or existing:
        from app.routers.onboarding import save_answer

        await save_answer(repo, outlet_id, "pos_csv", {"status": "answered", "value": {"import_id": import_id}})
    _upload_path(request.app.state.settings, body.token).unlink(missing_ok=True)
    await write_audit(
        repo,
        outlet_id=outlet_id,
        user=user,
        action="import_bills",
        entity_type="import",
        entity_id=import_id,
        detail={
            "inserted": len(plan.bills),
            "skipped_duplicates": plan.skipped_duplicates,
            "failed": len(plan.failures),
            "consent_basis": body.consent_basis,
        },
        outcome="recorded",
    )
    return {
        "import_id": import_id,
        "inserted": len(plan.bills),
        "skipped_duplicates": plan.skipped_duplicates,
        "failed_rows": import_doc["failed_rows"],
        "file_seen_before": bool(prior),
        "mapping_saved": True,
    }


@router.get("/bills", summary="Recent bills for this outlet")
async def list_bills(request: Request, user: dict = Depends(current_user), limit: int = 50):
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="limit must be 1-200")
    docs = await request.app.state.repo.find_many(
        "bills",
        {"outlet_id": user["outlet_id"]},
        limit=limit,
        sort_key="bill_datetime",
        descending=True,
    )
    return {"bills": [_public_bill(bill) for bill in docs]}


@router.get("/bills/summary", summary="Counts and totals grouped by currency")
async def bills_summary(request: Request, user: dict = Depends(current_user)):
    from decimal import Decimal

    docs = await request.app.state.repo.find_many(
        "bills", {"outlet_id": user["outlet_id"]}, limit=20000
    )
    totals: dict[str, Decimal] = {}
    for bill in docs:
        currency = bill.get("currency") or "unset"
        totals[currency] = totals.get(currency, Decimal("0")) + Decimal(bill["bill_total"])
    return {
        "count": len(docs),
        "totals_by_currency": {key: f"{value:.2f}" for key, value in sorted(totals.items())},
    }


@router.get("/imports", summary="Past CSV imports")
async def list_imports(request: Request, user: dict = Depends(current_user)):
    docs = await request.app.state.repo.find_many(
        "imports",
        {"outlet_id": user["outlet_id"]},
        limit=20,
        sort_key="created_at",
        descending=True,
    )
    return {"imports": docs}


def _public_bill(bill: dict) -> dict:
    """Never used as a dump of the source row. Raw phone only if consent was stored."""
    return {
        "id": bill.get("id"),
        "bill_id": bill.get("bill_id"),
        "bill_datetime": bill.get("bill_datetime"),
        "timezone": bill.get("timezone"),
        "bill_datetime_utc": bill.get("bill_datetime_utc"),
        "bill_total": bill.get("bill_total"),
        "currency": bill.get("currency"),
        "covers": bill.get("covers"),
        "items": bill.get("items") or [],
        "has_phone": bool(bill.get("customer_phone_hash")),
        "customer_phone_raw": bill.get("customer_phone_raw"),
        "consent_basis": bill.get("consent_basis"),
        "source": bill.get("source"),
        "import_id": bill.get("import_id"),
    }


def cleanup_old_uploads(settings, max_age_hours: int = 24) -> None:
    folder = settings.data_dir / "uploads"
    if not folder.exists():
        return
    cutoff = (utcnow() - timedelta(hours=max_age_hours)).isoformat()
    for path in folder.glob("*.json"):
        try:
            created = json.loads(path.read_text(encoding="utf-8")).get("created_at") or ""
        except (OSError, json.JSONDecodeError):
            path.unlink(missing_ok=True)
            continue
        if created < cutoff:
            path.unlink(missing_ok=True)
