"""Integration tests: website leads are listed only to Cinex360 admins; the health check."""
import pytest

from .conftest import signup, unique_email

pytestmark = pytest.mark.anyio


async def test_only_admins_list_leads(make_client, monkeypatch):
    anon = await make_client()
    lead = (await anon.post("/api/leads", json={"type": "demo", "name": "TEST Lead", "email": unique_email("lead")})).json()
    assert (await anon.get("/api/leads")).status_code == 401

    owner = await make_client()
    await signup(owner)
    monkeypatch.setenv("ADMIN_EMAILS", "someone-else@example.com")
    assert (await owner.get("/api/leads")).status_code == 403

    admin_email = unique_email("admin")
    admin = await make_client()
    await signup(admin, email=admin_email)
    monkeypatch.setenv("ADMIN_EMAILS", f"x@example.com, {admin_email.upper()}")
    r = await admin.get("/api/leads", params={"limit": 500})
    assert r.status_code == 200 and lead["id"] in [x["id"] for x in r.json()]
    assert len((await admin.get("/api/leads", params={"limit": 5})).json()) <= 5
    assert (await admin.get("/api/leads", params={"limit": 0})).status_code == 400
    assert (await admin.get("/api/leads", params={"limit": 1000})).status_code == 400


async def test_health(make_client):
    r = await (await make_client()).get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_retention_job_removes_old_staged_uploads(make_client):
    from datetime import timedelta

    import jobs
    import models
    from auth import now
    from db import SessionLocal
    owner = await make_client()
    await signup(owner)
    up = (await owner.post("/api/pos/files", files={"file": ("x.csv", "Date,Amount\n01/10/2026,10\n", "text/csv")})).json()
    retention = dict(jobs.JOBS)["data_retention"]
    async with SessionLocal() as s:
        await retention(s, now())
        f = await s.get(models.PosImportFile, up["file_id"])
        assert f is not None  # fresh: kept
        f.created_at = now() - timedelta(days=91)  # make it old instead of moving the clock, so other tests' data is untouched
        await s.commit()
        await retention(s, now())
        s.expire_all()
        assert await s.get(models.PosImportFile, up["file_id"]) is None
