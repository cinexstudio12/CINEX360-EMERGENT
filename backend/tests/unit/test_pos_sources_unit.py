"""Unit tests for automatic POS imports: safe links, Square payments, summaries."""
import socket
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import pos_sources


def fake_dns(monkeypatch, ip):
    monkeypatch.setattr(pos_sources.socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, 0, 0, "", (ip, 443))])


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "192.168.1.10", "169.254.169.254", "::1"])
def test_links_to_private_addresses_are_refused(monkeypatch, ip):
    monkeypatch.delenv("ALLOW_PRIVATE_IMPORT_URLS", raising=False)
    fake_dns(monkeypatch, ip)
    with pytest.raises(pos_sources.SourceError, match="private network"):
        pos_sources.check_public_url("https://internal.example/export.csv")


def test_public_links_and_schemes(monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_IMPORT_URLS", raising=False)
    fake_dns(monkeypatch, "142.250.4.100")
    pos_sources.check_public_url("https://docs.google.com/spreadsheets/d/x/pub?output=csv")
    for bad in ("file:///etc/passwd", "ftp://x.com/a.csv", "https://"):
        with pytest.raises(pos_sources.SourceError, match="http"):
            pos_sources.check_public_url(bad)
    monkeypatch.setenv("ALLOW_PRIVATE_IMPORT_URLS", "true")
    fake_dns(monkeypatch, "127.0.0.1")
    pos_sources.check_public_url("http://localhost:8000/x.csv")


def test_square_payments_become_bills():
    payments = [
        {"id": "pay1", "status": "COMPLETED", "created_at": "2026-10-20T04:30:00.000Z", "amount_money": {"amount": 4280},
         "receipt_number": "R7Kd", "customer_id": "CUST1", "source_type": "CARD", "buyer_email_address": "Mei@Example.com"},
        {"id": "pay2", "status": "COMPLETED", "created_at": "2026-10-20T05:00:00Z", "amount_money": {"amount": 2000},
         "refunded_money": {"amount": 500}},
        {"id": "pay3", "status": "FAILED", "created_at": "2026-10-20T05:00:00Z", "amount_money": {"amount": 999}},
    ]
    bills = pos_sources.square_bills(payments, ZoneInfo("Asia/Singapore"))
    assert len(bills) == 2
    b = bills[0]
    assert b["amount"] == Decimal("42.80") and b["bill_ref"] == "R7Kd" and b["customer_ref"] == "CUST1"
    assert b["email"] == "mei@example.com" and b["payment_method"] == "card" and b["dedupe_key"] == "square:pay1"
    assert b["visited_at"] == datetime(2026, 10, 20, 4, 30, tzinfo=timezone.utc)
    assert bills[1]["amount"] == Decimal("15.00") and bills[1]["bill_ref"] == "pay2"


def test_summary_wording():
    r = {"imported": 3, "revenue": 1234.5, "duplicates": 2, "error_count": 1, "import_id": None}
    assert pos_sources._summary(r)["message"] == "3 new bills (S$1,234.50), 2 already imported, 1 rows skipped"
    assert pos_sources._summary(r | {"imported": 0, "duplicates": 0, "error_count": 0})["status"] == "no_new"


def test_source_output_hides_the_square_token(monkeypatch):
    monkeypatch.setenv("INBOUND_EMAIL_DOMAIN", "in.test")
    s = SimpleNamespace(id=uuid.uuid4(), kind="square", name="Square", outlet_id=None, enabled=True, create_customers=True,
                        config={"access_token": "EAAA-secret", "environment": "sandbox"}, inbound_token=None,
                        last_run_at=None, last_status=None, last_message=None, created_at=None)
    out = pos_sources.source_out(s)
    assert out["config"] == {"environment": "sandbox", "access_token_set": True} and "secret" not in str(out)
    assert s.config["access_token"] == "EAAA-secret"
    assert pos_sources.inbound_address("abc") == "pos-abc@in.test"
