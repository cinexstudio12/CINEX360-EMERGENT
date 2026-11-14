"""Integration tests: monthly results report, ad spend, before-and-after, analytics overview and the jobs endpoint."""
from datetime import date, datetime, timedelta, timezone

import pytest

import jobs
import reports
from db import SessionLocal
from .conftest import signup

pytestmark = pytest.mark.anyio
SG = timezone(timedelta(hours=8))


async def setup(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Report Diner")
    me = (await owner.get("/api/auth/me")).json()
    slug = (await owner.get("/api/capture/settings")).json()["public_slug"]
    return owner, me, slug


async def join(make_client, slug, ph, placement="table", ref=None):
    body = {"phone": ph, "consents": ["whatsapp"], "placement": placement}
    if ref:
        body["ref"] = ref
    r = await (await make_client()).post(f"/api/public/{slug}/join", json=body)
    assert r.status_code == 201, r.text
    return r.json()["voucher"]


def this_month():
    return f"{datetime.now(SG):%Y-%m}"


async def test_ad_spend_import_and_cost_per_new_customer(make_client):
    owner, _, slug = await setup(make_client)
    today = datetime.now(SG).date()
    csv = (f"Campaign name,Reporting starts,Amount spent (SGD),Link clicks,Impressions\n"
           f"IG Oct,{today},30.00,120,5000\nIG Oct,{today},10.00,20,800\nFB Brunch,{today},25,,\n")
    r = await owner.post("/api/ads/spend/import", params={"platform": "meta"}, files={"file": ("meta.csv", csv, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["rows"] == 3 and r.json()["saved"] == 2 and r.json()["total"] == 65.0
    # Re-importing the same export replaces rather than doubles
    await owner.post("/api/ads/spend/import", params={"platform": "meta"}, files={"file": ("meta.csv", csv, "text/csv")})
    await owner.post("/api/ads/spend", json={"platform": "google", "spend_date": str(today), "amount": 12, "campaign_name": "Search brand"})

    for i in range(2):
        await join(make_client, slug, f"+65 9300 00{i}{i}", placement="link", ref="ig_oct")
    v = await join(make_client, slug, "+65 9300 0099", placement="link", ref="untracked_post")
    await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 27})

    s = (await owner.get("/api/ads/summary", params={"days": 7})).json()
    rows = {(x["platform"], x["ref"]): x for x in s["rows"]}
    ig = rows[("meta", "ig_oct")]
    assert ig["spend"] == 40.0 and ig["clicks"] == 140 and ig["new_customers"] == 2 and ig["cost_per_new_customer"] == 20.0
    assert rows[("google", "search_brand")]["spend"] == 12.0
    assert s["total"]["spend"] == 77.0 and s["total"]["new_customers"] == 2
    assert s["untracked_tags"] == {"untracked_post": 1}
    spend = (await owner.get("/api/ads/spend")).json()
    assert len(spend) == 3
    assert (await owner.delete(f"/api/ads/spend/{spend[0]['id']}")).status_code == 204
    bad = await owner.post("/api/ads/spend/import", params={"platform": "meta"}, files={"file": ("x.csv", "name,phone\na,1\n", "text/csv")})
    assert bad.status_code == 422


async def test_monthly_report_numbers(make_client, outbox):
    owner, me, slug = await setup(make_client)
    v1 = await join(make_client, slug, "+65 9400 0001", placement="table")
    await join(make_client, slug, "+65 9400 0002", placement="table")
    await join(make_client, slug, "+65 9400 0003", placement="delivery")
    await owner.post("/api/counter/visit", json={"voucher_code": v1["code"], "amount": 45})  # 10% off: S$5 discount
    await owner.post("/api/ads/spend", json={"platform": "meta", "spend_date": str(datetime.now(SG).date()), "amount": 50, "ref": "x"})

    r = (await owner.get("/api/reports/monthly", params={"month": this_month()})).json()
    assert r["new_customers"] == 3 and r["new_customers_by_source"] == {"table": 2, "delivery": 1}
    assert r["redemptions"] == {"welcome": {"count": 1, "revenue": 45.0, "discount": 5.0}}
    assert r["redemption_revenue"] == 45.0 and r["marketing_revenue"] == 45.0
    assert r["costs"] == {"messages": 0.33, "discounts": 5.0, "ads": 50.0, "total": 55.33}
    assert r["return_on_cost"] == 0.81 and r["sales"] == 45.0 and r["visits"] == 1

    # Email it to the owner
    out = (await owner.post("/api/reports/monthly/send", params={"month": this_month()})).json()
    assert out["emailed"] == [me["email"]]
    mail = next(m for m in outbox if m["to"] == me["email"] and "your results" in m["subject"])
    assert "New customers captured: 3" in mail["text"] and "Revenue from vouchers redeemed: S$45.00" in mail["text"]
    assert (await owner.get("/api/reports/settings")).json()["last_sent_month"] == this_month()
    assert (await owner.get("/api/reports/monthly", params={"month": "Oct"})).status_code == 422


async def test_report_settings_and_scheduled_send(make_client, outbox):
    owner, me, _ = await setup(make_client)
    r = await owner.put("/api/reports/settings", json={"auto_send": True, "email_to": ["Agency@Example.com"], "whatsapp_to": "9123 4567"})
    assert r.status_code == 200 and r.json()["whatsapp_to"] == "+6591234567" and r.json()["email_to"] == ["agency@example.com"]
    assert (await owner.put("/api/reports/settings", json={"whatsapp_to": "12"})).status_code == 422

    # From the 1st of next month, last month's report goes out once
    now = datetime.now(SG)
    first_next = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, 10, 0, tzinfo=SG)
    bid = me["business"]["id"]
    async with SessionLocal() as s:
        assert await reports.send_due_reports(s, first_next.replace(hour=7), [bid]) == 0  # before 9am
        assert await reports.send_due_reports(s, first_next, [bid]) == 1
        assert await reports.send_due_reports(s, first_next + timedelta(hours=3), [bid]) == 0  # already sent
    assert {m["to"] for m in outbox if "your results" in m["subject"]} == {me["email"], "agency@example.com"}
    wa = [m for m in (await owner.get("/api/messages")).json() if m["to"] == "+6591234567"]
    assert len(wa) == 1 and "New customers" in wa[0]["body"]

    # Turned off: nothing is sent
    await owner.put("/api/reports/settings", json={"auto_send": False})
    async with SessionLocal() as s:
        later = datetime(first_next.year + (first_next.month == 12), first_next.month % 12 + 1, 1, 10, tzinfo=SG)
        assert await reports.send_due_reports(s, later, [bid]) == 0


async def test_before_and_after(make_client):
    owner, _, _ = await setup(make_client)
    c = (await owner.post("/api/customers", json={"full_name": "Regular", "phone": "+6594440000"})).json()
    today = datetime.now(SG).date()
    start = today - timedelta(days=14)

    async def visit(d: date, amount, hour=13):
        at = datetime(d.year, d.month, d.day, hour, 0, tzinfo=SG).isoformat()
        assert (await owner.post(f"/api/customers/{c['id']}/visits", json={"visited_at": at, "amount": amount})).status_code == 201

    await visit(start - timedelta(days=3), 100)
    await visit(start - timedelta(days=5), 100)
    await visit(start + timedelta(days=1), 150)
    await visit(start + timedelta(days=2), 250)
    await visit(start + timedelta(days=2), 999, hour=20)  # outside the lunch hours below
    r = (await owner.get("/api/results/before-after", params={"start": str(start), "weeks": 1, "hour_from": 11, "hour_to": 15})).json()
    assert (r["before_avg"], r["after_avg"], r["change_pct"]) == (100.0, 200.0, 100.0)
    assert r["before_days"] == 2 and r["after_days"] == 2
    all_hours = (await owner.get("/api/results/before-after", params={"start": str(start), "weeks": 1})).json()
    assert all_hours["after_avg"] == 699.5
    d = (start + timedelta(days=1)).weekday()
    one_day = (await owner.get("/api/results/before-after", params={"start": str(start), "weeks": 1, "days": str(d)})).json()
    assert one_day["after_days"] == 1 and one_day["after_avg"] == 150.0
    assert (await owner.get("/api/results/before-after")).status_code == 422


async def test_analytics_overview(make_client):
    owner, _, _ = await setup(make_client)
    await owner.post("/api/counter/visit", json={"phone": "+6595550000", "amount": 30})
    await owner.post("/api/counter/visit", json={"phone": "+6595550001", "amount": 50})
    o = (await owner.get("/api/analytics/overview", params={"days": 7})).json()
    assert len(o["series"]) == 7 and o["series"][-1]["sales"] == 80.0
    assert o["sales"] == 80.0 and o["visits"] == 2 and o["avg_bill"] == 40.0 and o["new_customers"] == 2


async def test_jobs_endpoint_needs_token(make_client, monkeypatch):
    anon = await make_client()
    monkeypatch.delenv("JOBS_TOKEN", raising=False)
    assert (await anon.post("/api/internal/jobs/run", headers={"x-jobs-token": ""})).status_code == 403
    monkeypatch.setenv("JOBS_TOKEN", "tok-123")
    calls = []

    async def fake(session, at=None):
        calls.append(at)
        return 7

    monkeypatch.setattr(jobs, "JOBS", [("fake", fake)])
    assert (await anon.post("/api/internal/jobs/run", headers={"x-jobs-token": "wrong"})).status_code == 403
    r = await anon.post("/api/internal/jobs/run", headers={"x-jobs-token": "tok-123"})
    assert r.status_code == 200 and r.json() == {"fake": 7} and len(calls) == 1
