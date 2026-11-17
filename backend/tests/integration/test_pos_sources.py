"""Integration tests: automatic POS imports from a link, emailed reports and Square (all external calls faked)."""
import base64
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import models
import pos_sources
from db import SessionLocal
from .conftest import signup

pytestmark = pytest.mark.anyio


def export(day_offset_rows):
    """A small POS export with bill numbers, in a layout our importer recognises."""
    lines = ["Receipt No,Date,Time,Total (SGD),Customer Phone"]
    for ref, days_ago, amount, phone in day_offset_rows:
        d = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=days_ago)).strftime("%d/%m/%Y")
        lines.append(f"{ref},{d},12:30,{amount},{phone}")
    return ("\n".join(lines) + "\n").encode()


async def owner_client(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Auto Import")
    return owner


async def remember_layout(owner, data: bytes):
    """Import a file once by hand with 'remember this layout', as the owner would."""
    up = (await owner.post("/api/pos/files", files={"file": ("daily.csv", data, "text/csv")})).json()
    p = up["proposal"]
    r = await owner.post(f"/api/pos/files/{up['file_id']}/import", json={
        "mapping": p["mapping"], "date_order": p["options"]["date_order"], "row_shape": p["options"]["row_shape"], "remember_layout": True})
    assert r.status_code == 201, r.text
    return r.json()


async def test_link_source_imports_daily_with_the_saved_layout(make_client, monkeypatch):
    owner = await owner_client(make_client)
    files = {"data": export([("A-1", 2, "20.00", "91110001")])}

    async def fake_fetch(url):
        assert url == "https://sheets.example.com/pub?output=csv"
        return "daily.csv", files["data"]
    monkeypatch.setattr(pos_sources, "fetch_url", fake_fetch)

    s = (await owner.post("/api/pos/sources", json={"kind": "url", "name": "Daily sheet", "url": "https://sheets.example.com/pub?output=csv"})).json()
    # First run: a layout we haven't seen, so it waits for the owner to map it once
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "needs_mapping" and "remember this layout" in r["message"]

    await remember_layout(owner, files["data"])
    files["data"] = export([("A-1", 2, "20.00", "91110001"), ("A-2", 1, "35.50", "91110002"), ("A-3", 1, "12.00", "")])
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "ok" and r["imported"] == 2 and r["message"].startswith("2 new bills (S$47.50), 1 already imported")
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "no_new"
    listed = (await owner.get("/api/pos/sources")).json()
    assert listed[0]["last_status"] == "no_new" and listed[0]["last_run_at"]
    imports = (await owner.get("/api/pos/imports")).json()
    assert any("Daily sheet" in (i.get("filename") or "") for i in imports)


async def test_daily_job_runs_due_sources_once(make_client, monkeypatch):
    owner = await owner_client(make_client)
    calls = []

    async def fake_fetch(url):
        calls.append(url)
        return "daily.csv", export([("B-1", 1, "10", "")])
    monkeypatch.setattr(pos_sources, "fetch_url", fake_fetch)
    await owner.post("/api/pos/sources", json={"kind": "url", "name": "Sheet", "url": "https://x.example.com/a.csv"})
    await owner.post("/api/pos/sources", json={"kind": "url", "name": "Off", "url": "https://x.example.com/b.csv", "enabled": False})
    bid = (await owner.get("/api/auth/me")).json()["business"]["id"]
    at = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        assert await pos_sources.run_due(session, at, [bid]) == 1
        assert await pos_sources.run_due(session, at + timedelta(hours=2), [bid]) == 0  # ran recently
        assert await pos_sources.run_due(session, at + timedelta(hours=21), [bid]) == 1
    assert calls == ["https://x.example.com/a.csv"] * 2


async def test_link_to_private_address_is_reported(make_client, monkeypatch):
    owner = await owner_client(make_client)
    monkeypatch.delenv("ALLOW_PRIVATE_IMPORT_URLS", raising=False)
    s = (await owner.post("/api/pos/sources", json={"kind": "url", "name": "Bad", "url": "http://127.0.0.1:8001/api/leads"})).json()
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "error" and "private network" in r["message"]
    assert (await owner.post("/api/pos/sources", json={"kind": "url", "name": "x", "url": "ftp://a/b"})).status_code == 422


async def test_emailed_report_is_imported(make_client, monkeypatch):
    owner = await owner_client(make_client)
    monkeypatch.setenv("INBOUND_EMAIL_SECRET", "in-secret")
    monkeypatch.setenv("INBOUND_EMAIL_DOMAIN", "in.test")
    s = (await owner.post("/api/pos/sources", json={"kind": "email", "name": "Z report email"})).json()
    address = s["email_address"]
    assert address.startswith("pos-") and address.endswith("@in.test")
    first = export([("E-1", 1, "18.00", "")])
    await remember_layout(owner, first)
    data = export([("E-1", 1, "18.00", ""), ("E-2", 1, "22.00", "")])
    body = {"From": "pos@vendor.example", "To": f"Reports <{address}>", "Subject": "Daily sales",
            "Attachments": [{"Name": "sales.csv", "Content": base64.b64encode(data).decode(), "ContentType": "text/csv"},
                            {"Name": "logo.png", "Content": "aGVsbG8="}]}
    anon = await make_client()
    assert (await anon.post("/api/webhooks/inbound-email", json=body)).status_code == 403
    r = await anon.post("/api/webhooks/inbound-email", json=body, headers={"x-inbound-secret": "in-secret"})
    assert r.status_code == 200 and r.json()["handled"] == 1
    assert r.json()["results"][0]["status"] == "ok" and r.json()["results"][0]["imported"] == 1
    src = (await owner.get("/api/pos/sources")).json()[0]
    assert src["last_status"] == "ok"
    unknown = await anon.post("/api/webhooks/inbound-email", json=body | {"To": "pos-nope@in.test"}, headers={"x-inbound-secret": "in-secret"})
    assert unknown.json()["handled"] == 0


class FakeSquare:
    def __init__(self, pages):
        self.pages, self.requests = pages, []

    def __call__(self, *a, **kw):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None, headers=None):
        self.requests.append({"url": url, "params": dict(params), "headers": headers})
        page = self.pages[min(len(self.requests) - 1, len(self.pages) - 1)]
        return type("R", (), {"status_code": page.get("status", 200), "json": lambda self: page})()


async def test_square_connector(make_client, monkeypatch):
    owner = await owner_client(make_client)
    c = (await owner.post("/api/customers", json={"full_name": "Square Fan", "email": "fan@example.com"})).json()
    when = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    pages = [
        {"payments": [{"id": "P1", "status": "COMPLETED", "created_at": when, "amount_money": {"amount": 3250}, "receipt_number": "SQ1",
                       "buyer_email_address": "fan@example.com"}], "cursor": "next"},
        {"payments": [{"id": "P2", "status": "COMPLETED", "created_at": when, "amount_money": {"amount": 1000}, "refunded_money": {"amount": 1000}},
                      {"id": "P3", "status": "CANCELED", "created_at": when, "amount_money": {"amount": 500}}]},
    ]
    fake = FakeSquare(pages)
    monkeypatch.setattr(pos_sources.httpx, "AsyncClient", fake)
    s = (await owner.post("/api/pos/sources", json={"kind": "square", "name": "Square", "square": {
        "access_token": "EAAA-test", "location_id": "L1", "environment": "sandbox"}})).json()
    assert s["config"] == {"location_id": "L1", "environment": "sandbox", "access_token_set": True}
    async with SessionLocal() as session:
        stored = (await session.get(models.PosSource, uuid.UUID(s["id"]))).config["access_token"]
    assert stored.startswith("enc:v1:") and "EAAA" not in stored
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "ok" and r["imported"] == 2 and r["revenue"] == 32.5
    assert fake.requests[0]["url"] == "https://connect.squareupsandbox.com/v2/payments"
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer EAAA-test" and fake.requests[0]["params"]["location_id"] == "L1"
    assert fake.requests[1]["params"]["cursor"] == "next"
    detail = (await owner.get(f"/api/customers/{c['id']}")).json()
    assert len(detail["visits"]) == 1 and detail["visits"][0]["amount"] == 32.5

    # Running again finds the same payments: nothing new
    fake.requests.clear()
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "no_new"
    # Updating without a token keeps the saved one; a rejected token is reported
    await owner.put(f"/api/pos/sources/{s['id']}", json={"kind": "square", "name": "Square SG", "square": {"environment": "sandbox"}})
    fake.pages[:] = [{"status": 401}]
    fake.requests.clear()
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "error" and "rejected the access token" in r["message"]
    assert fake.requests[0]["headers"]["Authorization"] == "Bearer EAAA-test"


async def test_integrations_status_and_access(make_client):
    owner = await owner_client(make_client)
    await owner.post("/api/pos/sources", json={"kind": "square", "name": "Square", "square": {"access_token": "EAAA-x"}})
    st = (await owner.get("/api/integrations/status")).json()
    assert st["messaging"]["whatsapp"]["provider"] == "log" and st["messaging"]["whatsapp"]["live"] is False
    assert st["pos"]["sources"][0]["kind"] == "square" and "EAAA" not in str(st)
    other = await make_client()
    await signup(other)
    sid = st["pos"]["sources"][0]["id"]
    assert (await other.post(f"/api/pos/sources/{sid}/run")).status_code == 404
    assert (await other.delete(f"/api/pos/sources/{sid}")).status_code == 404
    assert (await owner.delete(f"/api/pos/sources/{sid}")).status_code == 204


async def test_photo_reads_are_capped_per_restaurant(make_client, monkeypatch):
    import pos_photo
    monkeypatch.setattr(pos_photo, "PHOTOS_PER_HOUR", 2)
    owner = await owner_client(make_client)
    send = lambda: owner.post("/api/pos/photo", files={"file": ("report.jpg", b"not an image", "image/jpeg")})  # noqa: E731
    assert (await send()).status_code != 429
    assert (await send()).status_code != 429
    r = await send()
    assert r.status_code == 429 and "an hour" in r.json()["detail"]
    # Another restaurant has its own allowance
    other = await owner_client(make_client)
    assert (await other.post("/api/pos/photo", files={"file": ("r.jpg", b"x", "image/jpeg")})).status_code != 429
