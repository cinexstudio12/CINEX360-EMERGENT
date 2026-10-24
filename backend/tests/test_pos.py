"""Backend tests for Cinex360 POS data endpoints (/api/pos/*)."""
import io
import os
import uuid
from datetime import date, timedelta

import requests
from PIL import Image

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f"{BASE_URL}/api"


def new_business(name="TEST_Kitchen"):
    s = requests.Session()
    r = s.post(f"{API}/auth/signup", json={
        "full_name": "TEST_Owner",
        "email": f"test_{uuid.uuid4().hex[:12]}@example.com",
        "password": "correct-horse-battery",
        "business_name": name,
    })
    assert r.status_code == 201, r.text
    return s


def import_rows(s, rows, **extra):
    return s.post(f"{API}/pos/imports", json={"kind": "csv", "filename": "sales.csv", "rows": rows, **extra})


CSV = (
    "﻿Receipt No;Date;Time;Subtotal;Total;Customer Mobile;Pax\n"
    "B-1;05/10/2026;19:32;40.00;45.50;9123 4567;2\n"
    "B-2;05/10/2026;20:10;20.00;22.00;;1\n"
).encode("utf-8")


class TestCsv:
    def test_parse_csv_detects_columns(self):
        s = new_business()
        r = s.post(f"{API}/pos/csv", files={"file": ("sales.csv", CSV, "text/csv")})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["headers"][0] == "Receipt No"  # BOM stripped, semicolons detected
        assert len(d["rows"]) == 2 and d["rows"][0][4] == "45.50"
        assert d["suggested_mapping"] == {
            "bill_no": "Receipt No", "date": "Date", "time": "Time", "amount": "Total",
            "phone": "Customer Mobile", "party_size": "Pax",
        }

    def test_parse_csv_rejects_other_files(self):
        s = new_business()
        assert s.post(f"{API}/pos/csv", files={"file": ("sales.xlsx", b"PK..", "application/octet-stream")}).status_code == 422
        assert s.post(f"{API}/pos/csv", files={"file": ("x.csv", b"Only,Header\n", "text/csv")}).status_code == 422

    def test_requires_login(self):
        assert requests.post(f"{API}/pos/csv", files={"file": ("sales.csv", CSV, "text/csv")}).status_code == 401
        assert requests.get(f"{API}/pos/imports").status_code == 401


class TestImports:
    def test_import_links_and_creates_customers(self):
        s = new_business()
        existing = s.post(f"{API}/customers", json={"full_name": "Mei Ling", "phone": "91234567"}).json()["id"]
        r = import_rows(s, [
            {"bill_no": "B-1", "date": "05/10/2026", "time": "19:32", "amount": "S$45.50", "phone": "9123 4567", "party_size": "2"},
            {"bill_no": "B-2", "date": "05/10/2026", "time": "20:10", "amount": "22", "phone": "8234 5678", "name": "Marcus"},
            {"bill_no": "B-3", "date": "05/10/2026", "time": "21:00", "amount": "30"},
            {"bill_no": "B-3", "date": "05/10/2026", "time": "21:00", "amount": "30"},
            {"bill_no": "B-4", "date": "not a date", "amount": "10"},
            {"bill_no": "B-5", "date": "05/10/2026", "amount": "(5.00)"},
            {"bill_no": "B-6", "date": "05/10/2026", "amount": "12", "phone": "123"},
        ])
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["rows_total"] == 7
        assert d["imported"] == 4  # B-1, B-2, B-3, B-6
        assert d["duplicates"] == 1
        assert d["error_count"] == 2 and {e["row"] for e in d["errors"]} == {5, 6}
        assert [w["row"] for w in d["warnings"]] == [7]
        assert d["customers_matched"] == 1 and d["customers_created"] == 1
        assert d["revenue"] == 109.5

        c = s.get(f"{API}/customers/{existing}").json()
        assert c["visit_count"] == 1 and c["total_spent"] == 45.5
        assert c["visits"][0]["visited_at"].startswith("2026-10-05T11:32")  # 19:32 Singapore time
        assert c["visits"][0]["source"] == "import" and c["visits"][0]["party_size"] == 2
        marcus = s.get(f"{API}/customers", params={"q": "8234"}).json()["items"][0]
        assert marcus["full_name"] == "Marcus" and marcus["acquisition_channel"] == "import"

        # Importing the same bills again only finds duplicates
        again = import_rows(s, [{"bill_no": "B-1", "date": "05/10/2026", "amount": "45.50"}]).json()
        assert again["imported"] == 0 and again["duplicates"] == 1 and again["import_id"] is None

    def test_default_date_and_no_customer_creation(self):
        s = new_business()
        d = import_rows(s, [{"time": "12:15", "amount": "18", "phone": "90001111"}],
                        default_date="2026-09-30", create_customers=False).json()
        assert d["imported"] == 1 and d["customers_created"] == 0
        assert s.get(f"{API}/customers").json()["total"] == 0
        imp = s.get(f"{API}/pos/imports").json()[0]
        assert imp["first_visit_at"].startswith("2026-09-30T04:15")

    def test_future_dates_rejected(self):
        s = new_business()
        future = (date.today() + timedelta(days=5)).isoformat()
        d = import_rows(s, [{"date": future, "amount": "10"}]).json()
        assert d["imported"] == 0 and d["errors"][0]["message"] == "Date is in the future"

    def test_history_and_undo(self):
        s = new_business()
        d = import_rows(s, [
            {"bill_no": "U-1", "date": "2026-10-01", "amount": "10", "phone": "90002222"},
            {"bill_no": "U-2", "date": "2026-10-02", "amount": "15.25"},
        ]).json()
        history = s.get(f"{API}/pos/imports").json()
        assert len(history) == 1
        h = history[0]
        assert h["id"] == d["import_id"] and h["imported_count"] == 2 and h["revenue"] == 25.25
        assert h["outlet_name"] == "TEST_Kitchen" and h["kind"] == "csv"

        other = new_business("TEST_Other")
        assert other.get(f"{API}/pos/imports").json() == []
        assert other.delete(f"{API}/pos/imports/{d['import_id']}").status_code == 404

        assert s.delete(f"{API}/pos/imports/{d['import_id']}").status_code == 204
        assert s.get(f"{API}/pos/imports").json() == []
        # The customer created by the import stays, without the visit
        c = s.get(f"{API}/customers").json()["items"][0]
        assert c["phone"] == "+6590002222" and c["visit_count"] == 0
        # Bills can be imported again after an undo
        assert import_rows(s, [{"bill_no": "U-1", "date": "2026-10-01", "amount": "10"}]).json()["imported"] == 1


class TestDailySummaries:
    def test_upsert_per_day(self):
        s = new_business()
        r = s.put(f"{API}/pos/daily-summaries", json={"business_date": "2026-10-04", "gross_sales": 1520.40, "bill_count": 48, "covers": 95, "source": "photo"})
        assert r.status_code == 200, r.text
        assert r.json()["gross_sales"] == 1520.4 and r.json()["outlet_name"] == "TEST_Kitchen"
        s.put(f"{API}/pos/daily-summaries", json={"business_date": "2026-10-04", "gross_sales": 1600})
        s.put(f"{API}/pos/daily-summaries", json={"business_date": "2026-10-03", "gross_sales": 900})
        days = s.get(f"{API}/pos/daily-summaries").json()
        assert [(x["business_date"], x["gross_sales"], x["source"]) for x in days] == [
            ("2026-10-04", 1600.0, "manual"), ("2026-10-03", 900.0, "manual"),
        ]

    def test_validation(self):
        s = new_business()
        future = (date.today() + timedelta(days=3)).isoformat()
        assert s.put(f"{API}/pos/daily-summaries", json={"business_date": future, "gross_sales": 10}).status_code == 422
        assert s.put(f"{API}/pos/daily-summaries", json={"business_date": "2026-10-01", "gross_sales": -1}).status_code == 422


class TestIntegrationsAndPhoto:
    def test_request_integration(self):
        s = new_business()
        providers = s.get(f"{API}/pos/integrations").json()
        assert {p["id"] for p in providers} >= {"qashier", "vivipos", "xero"}
        assert all(p["requested_at"] is None for p in providers)
        first = s.post(f"{API}/pos/integrations/qashier/request", json={"note": "We use Qashier at 2 outlets"})
        assert first.status_code == 201 and first.json()["requested_at"]
        again = s.post(f"{API}/pos/integrations/qashier/request", json={})
        assert again.json()["requested_at"] == first.json()["requested_at"]
        assert s.post(f"{API}/pos/integrations/nope/request", json={}).status_code == 404

    def test_photo_rejects_non_images(self):
        s = new_business()
        r = s.post(f"{API}/pos/photo", files={"file": ("report.jpg", b"not an image", "image/jpeg")})
        assert r.status_code == 422

    def test_photo_reports_missing_setup(self):
        """Without an Anthropic API key on the server the endpoint explains it isn't set up."""
        s = new_business()
        buf = io.BytesIO()
        Image.new("RGB", (40, 40), "white").save(buf, format="PNG")
        r = s.post(f"{API}/pos/photo", files={"file": ("report.png", buf.getvalue(), "image/png")})
        if os.environ.get("ANTHROPIC_API_KEY"):
            assert r.status_code in (200, 422), r.text
        else:
            assert r.status_code == 503 and "isn't set up" in r.json()["detail"]
