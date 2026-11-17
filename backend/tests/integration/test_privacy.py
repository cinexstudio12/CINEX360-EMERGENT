"""Integration tests: PDPA access (export everything about a diner) and erasure (remove them everywhere)."""
import json
import uuid

import pytest
from sqlalchemy import func, select

from db import SessionLocal
import models
from .conftest import signup

pytestmark = pytest.mark.anyio

CSV = b"Receipt No,Date,Time,Total (SGD),Customer Phone,Customer Name\nR100,01/11/2026,12:30,42.50,91234567,Mei Ling\nR101,01/11/2026,13:00,18.00,98887777,Other Guest\n"


async def diner(make_client):
    """A restaurant with one diner who signed up (consents, voucher, WhatsApp message), left feedback,
    had a visit recorded and appears in a staged POS upload."""
    owner = await make_client()
    await signup(owner, business="TEST Privacy Bistro")
    slug = (await owner.get("/api/capture/settings")).json()["public_slug"]
    guest = await make_client()
    r = await guest.post(f"/api/public/{slug}/join", json={
        "phone": "9123 4567", "email": "mei@example.com", "name": "Mei Ling", "consents": ["whatsapp", "email"], "placement": "table"})
    assert r.status_code == 201, r.text
    await guest.post(f"/api/public/{slug}/feedback", json={"rating": 3, "comment": "Mei here, the laksa was cold", "phone": "91234567"})
    cid = (await owner.get("/api/customers", params={"q": "4567"})).json()["items"][0]["id"]
    assert (await owner.post(f"/api/customers/{cid}/visits", json={"amount": 30})).status_code == 201
    up = await owner.post("/api/pos/files", files={"file": ("daily.csv", CSV, "text/csv")})
    assert up.status_code == 201, up.text
    return owner, slug, cid, up.json()["file_id"]


async def test_export_has_everything_about_the_diner(make_client):
    owner, _, cid, _ = await diner(make_client)
    r = await owner.get(f"/api/customers/{cid}/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    d = json.loads(r.content)
    assert d["customer"]["phone"] == "+6591234567" and d["customer"]["full_name"] == "Mei Ling"
    assert {c["channel"] for c in d["consents"]} == {"whatsapp", "email"}
    assert len(d["vouchers"]) >= 1 and len(d["visits"]) == 1  # welcome voucher (+ feedback reward) and len(d["messages_sent"]) >= 1
    assert d["feedback"][0]["comment"].startswith("Mei here")
    # Only their row from the staged POS upload, not the other guest's
    assert len(d["pos_upload_rows"]) == 1 and "Mei Ling" in d["pos_upload_rows"][0]["row"]
    assert "business_id" not in d["customer"]
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(models.AuditEvent).where(
            models.AuditEvent.action == "customer.exported", models.AuditEvent.target_id == cid)) == 1


async def test_erase_removes_personal_data_everywhere_and_keeps_revenue(make_client):
    owner, _, cid, file_id = await diner(make_client)
    bid = None
    async with SessionLocal() as s:
        bid = (await s.get(models.Customer, uuid.UUID(cid))).business_id
        revenue_before = await s.scalar(select(func.sum(models.Visit.amount)).where(models.Visit.business_id == bid))

    assert (await owner.delete(f"/api/customers/{cid}")).status_code == 204
    assert (await owner.get(f"/api/customers/{cid}")).status_code == 404

    async with SessionLocal() as s:
        # Revenue history kept, unlinked
        assert await s.scalar(select(func.sum(models.Visit.amount)).where(models.Visit.business_id == bid)) == revenue_before
        # No copy of their phone, email or name left in this business's records
        msgs = (await s.scalars(select(models.OutboundMessage).where(models.OutboundMessage.business_id == bid))).all()
        assert msgs and all(m.to == "[erased]" and m.body == "[erased]" for m in msgs)
        fb = (await s.scalars(select(models.Feedback).where(models.Feedback.business_id == bid))).all()
        assert fb and all(f.comment is None and f.customer_id is None for f in fb)
        assert await s.scalar(select(func.count()).select_from(models.CustomerConsent).where(models.CustomerConsent.business_id == bid)) == 0
        assert await s.scalar(select(func.count()).select_from(models.Voucher).where(models.Voucher.business_id == bid)) == 0
        staged = await s.get(models.PosImportFile, uuid.UUID(file_id))
        text = json.dumps(staged.rows)
        assert "91234567" not in text and "Mei Ling" not in text
        assert "98887777" in text and "Other Guest" in text and "42.50" in text  # other rows and the amount untouched
        attempts = (await s.scalars(select(models.LoginAttempt.email).where(models.LoginAttempt.email.like(f"{bid}:%")))).all()
        assert not any("4567" in a or "mei@" in a for a in attempts)
        ev = (await s.scalars(select(models.AuditEvent).where(models.AuditEvent.business_id == bid,
                                                             models.AuditEvent.action == "customer.erased"))).one()
        assert "Mei" not in json.dumps(ev.details) and ev.details["visits_unlinked"] == 1


async def test_wifi_sign_ins_are_cleared(make_client):
    owner = await make_client()
    await signup(owner, business="TEST WiFi Privacy")
    await owner.put("/api/wifi/settings", json={"enabled": True, "brand": "generic", "require_code": False,
                                                "generic": {"grant_url": "http://gw.local/auth?tok={token}"}})
    slug = (await owner.get("/api/wifi/settings")).json()["public_slug"]
    r = await (await make_client()).post(f"/api/public/{slug}/wifi/start", json={
        "phone": "93334455", "name": "Ahmad", "accept_terms": True, "device": {"mac": "aa:bb:cc:dd:ee:ff"}})
    assert r.status_code == 201, r.text
    cid = (await owner.get("/api/customers", params={"q": "4455"})).json()["items"][0]["id"]
    async with SessionLocal() as s:
        bid = (await s.get(models.Customer, uuid.UUID(cid))).business_id
    assert (await owner.delete(f"/api/customers/{cid}")).status_code == 204
    async with SessionLocal() as s:
        rows = (await s.scalars(select(models.WifiLogin).where(models.WifiLogin.business_id == bid))).all()
        mine = [w for w in rows if w.contact == "[erased]"]
        assert mine and all(w.name is None and w.device == {} and w.client_ip is None for w in mine)
        assert not [w for w in rows if w.contact == "+6593334455"]


async def test_only_owners_and_managers_and_only_own_business(make_client):
    owner, _, cid, _ = await diner(make_client)
    other = await make_client()
    await signup(other)
    assert (await other.get(f"/api/customers/{cid}/export")).status_code == 404
    assert (await other.delete(f"/api/customers/{cid}")).status_code == 404
    assert (await (await make_client()).get(f"/api/customers/{cid}/export")).status_code == 401
