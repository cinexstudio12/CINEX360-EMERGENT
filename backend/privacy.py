"""PDPA requests about one diner: export everything held about them (access), and erase them (deletion).

Erasure keeps the restaurant's business records without the person:
- visits stay (revenue history), unlinked from the customer;
- sent-message logs, WiFi sign-ins and feedback stay as counts, with the contact details, names, device
  identifiers, message text and comments removed;
- staged POS upload rows that mention their phone, email or POS customer ID have those cells (and their name
  in the same row) blanked;
- rate-limit records keyed on their phone or email are deleted.
The customer row then goes, which deletes their consents, tags, vouchers, stamps, receipt claims and campaign
membership with it (database cascades). Campaign results already reported are not recalculated.

Limits: a POS import or sign-up that brings the same phone or email again later creates a new customer.
Photos in the photo library aren't linked to diners, so they are reviewed by hand.
"""
import json
import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from autonomy import audit
from db import get_session
import models

router = APIRouter(tags=["privacy"])
manager_only = require_role("owner", "manager")

ERASED = "[erased]"


def _plain(obj) -> dict:
    """A model row as JSON-friendly data."""
    out = {}
    for col in inspect(obj).mapper.column_attrs:
        v = getattr(obj, col.key)
        if isinstance(v, (uuid.UUID, Decimal)):
            v = str(v)
        elif isinstance(v, (datetime, date)):
            v = v.isoformat()
        out[col.key] = v
    out.pop("business_id", None)
    out.pop("code_hash", None)  # WiFi one-time code check: not the person's data, and must stay secret
    return out


async def _customer(session, business_id, customer_id) -> models.Customer:
    c = await session.get(models.Customer, customer_id)
    if c is None or c.business_id != business_id:
        raise HTTPException(status_code=404, detail="Customer not found")
    return c


def _digits(s: Optional[str]) -> str:
    return re.sub(r"\D", "", s or "")


def _cell_matcher(c: models.Customer):
    """True for a staged POS cell holding this customer's phone, email or POS customer ID."""
    phone = _digits(c.phone)
    local = phone[-8:] if len(phone) >= 8 else None  # Singapore numbers are 8 digits; exports often drop +65
    email = (c.email or "").lower()
    ref = c.pos_customer_ref

    def match(cell) -> bool:
        if not isinstance(cell, str) or not cell.strip():
            return False
        text = cell.strip()
        if email and text.lower() == email:
            return True
        if ref and text == ref:
            return True
        d = _digits(text)
        return bool(local and d and (d == phone or d == local or (len(d) >= 8 and d.endswith(local) and len(d) <= 12)))
    return match


def _staged_rows(files, c: models.Customer):
    """(file, row index, row) for staged upload rows that mention this customer."""
    match = _cell_matcher(c)
    for f in files:
        for i, row in enumerate(f.rows or []):
            if isinstance(row, list) and any(match(cell) for cell in row):
                yield f, i, row


async def _rows(session, model, business_id, customer_id):
    return (await session.scalars(select(model).where(model.business_id == business_id, model.customer_id == customer_id))).all()


async def collect(session, business_id, customer_id) -> dict:
    """Everything held about one customer."""
    c = await _customer(session, business_id, customer_id)
    tags = (await session.scalars(
        select(models.Tag.name).join(models.CustomerTag, models.CustomerTag.tag_id == models.Tag.id)
        .where(models.CustomerTag.customer_id == customer_id, models.CustomerTag.business_id == business_id))).all()
    files = (await session.scalars(select(models.PosImportFile).where(models.PosImportFile.business_id == business_id))).all()
    staged = [{"file": f.filename, "uploaded_at": f.created_at.isoformat(), "headers": f.headers, "row": row}
              for f, _, row in _staged_rows(files, c)]
    business = await session.get(models.Business, business_id)
    data = {
        "exported_at": now().isoformat(),
        "business": business.name,
        "customer": _plain(c),
        "tags": list(tags),
        "consents": [_plain(x) for x in await _rows(session, models.CustomerConsent, business_id, customer_id)],
        "visits": [_plain(x) for x in await _rows(session, models.Visit, business_id, customer_id)],
        "vouchers": [_plain(x) for x in await _rows(session, models.Voucher, business_id, customer_id)],
        "stamps": [_plain(x) for x in await _rows(session, models.Stamp, business_id, customer_id)],
        "receipt_claims": [_plain(x) for x in await _rows(session, models.ReceiptClaim, business_id, customer_id)],
        "feedback": [_plain(x) for x in await _rows(session, models.Feedback, business_id, customer_id)],
        "messages_sent": [_plain(x) for x in await _rows(session, models.OutboundMessage, business_id, customer_id)],
        "campaigns_included_in": [_plain(x) for x in await _rows(session, models.CampaignRecipient, business_id, customer_id)],
        "wifi_sign_ins": [_plain(x) for x in await _rows(session, models.WifiLogin, business_id, customer_id)],
        "pos_upload_rows": staged,
    }
    return data


async def erase(session, user: models.User, customer_id) -> dict:
    """Erase one customer (see the module notes). Returns counts of what was changed. Caller commits."""
    bid = user.business_id
    c = await _customer(session, bid, customer_id)
    counts = {}

    r = await session.execute(update(models.Visit).where(models.Visit.business_id == bid, models.Visit.customer_id == customer_id)
                              .values(customer_id=None))
    counts["visits_unlinked"] = r.rowcount
    r = await session.execute(update(models.OutboundMessage)
                              .where(models.OutboundMessage.business_id == bid, models.OutboundMessage.customer_id == customer_id)
                              .values(to=ERASED, body=ERASED, error=None, customer_id=None))
    counts["messages_cleared"] = r.rowcount
    contacts = [x for x in (c.phone, c.email) if x]
    wl = models.WifiLogin
    r = await session.execute(update(wl).where(wl.business_id == bid, (wl.customer_id == customer_id) | wl.contact.in_(contacts or [""]))
                              .values(contact=ERASED, name=None, device={}, client_ip=None, code_hash=None, customer_id=None))
    counts["wifi_sign_ins_cleared"] = r.rowcount
    r = await session.execute(update(models.Feedback)
                              .where(models.Feedback.business_id == bid, models.Feedback.customer_id == customer_id)
                              .values(comment=None, customer_id=None))
    counts["feedback_cleared"] = r.rowcount

    # Staged POS uploads: blank the cells with their contact details or ID, and their name in those rows
    files = (await session.scalars(select(models.PosImportFile).where(models.PosImportFile.business_id == bid))).all()
    match, name = _cell_matcher(c), (c.full_name or "").strip().lower()
    changed_rows, changed_files = 0, set()
    for f, i, row in list(_staged_rows(files, c)):
        new = ["" if match(cell) or (name and isinstance(cell, str) and cell.strip().lower() == name) else cell for cell in row]
        rows = list(f.rows)
        rows[i] = new
        f.rows = rows  # reassign so the JSON change is saved
        changed_rows += 1
        changed_files.add(f.id)
    counts["pos_upload_rows_cleared"] = changed_rows

    # Rate-limit records for public sign-ups are keyed "<business id>:<contact as typed>"
    keys = [f"{bid}:{x}" for x in contacts]
    if c.phone:
        keys.append(f"{bid}:{_digits(c.phone)[-8:]}")
    if keys:
        await session.execute(delete(models.LoginAttempt).where(models.LoginAttempt.email.in_(keys)))

    await session.delete(c)
    # The activity log records that an erasure happened, without the person's details
    await audit(session, bid, "customer.erased", "Customer erased on request (PDPA)", user=user,
                target_type="customer", target_id=customer_id, details=counts)
    return counts


@router.get("/customers/{customer_id}/export")
async def export_customer(customer_id: uuid.UUID, user: models.User = Depends(manager_only),
                          session: AsyncSession = Depends(get_session)):
    """PDPA access request: everything held about one customer, as a JSON file to give them."""
    data = await collect(session, user.business_id, customer_id)
    await audit(session, user.business_id, "customer.exported", "Customer data exported (PDPA access request)", user=user,
                target_type="customer", target_id=customer_id)
    await session.commit()
    name = f"customer-data-{now().strftime('%Y%m%d')}-{str(customer_id)[:8]}.json"
    return Response(json.dumps(data, indent=2, ensure_ascii=False), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
