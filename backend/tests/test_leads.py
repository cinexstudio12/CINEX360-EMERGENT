"""Backend tests for Cinex360 /api/leads endpoints."""
import os
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def test_root(api):
    r = api.get(f"{BASE_URL}/api/")
    assert r.status_code == 200
    data = r.json()
    assert data.get("service") == "cinex360"


def test_create_lead_valid(api):
    payload = {
        "type": "demo",
        "name": "TEST_User",
        "email": "test_user@example.com",
        "business": "TEST_Biz",
    }
    r = api.post(f"{BASE_URL}/api/leads", json=payload)
    assert r.status_code == 201, r.text
    d = r.json()
    assert "id" in d and "created_at" in d
    assert d["email"] == payload["email"]
    assert d["name"] == payload["name"]


def test_create_lead_invalid_email(api):
    payload = {"type": "demo", "name": "TEST_x", "email": "not-an-email"}
    r = api.post(f"{BASE_URL}/api/leads", json=payload)
    assert r.status_code == 422


def test_create_lead_invalid_type(api):
    payload = {"type": "bogus", "name": "TEST_x", "email": "a@b.com"}
    r = api.post(f"{BASE_URL}/api/leads", json=payload)
    assert r.status_code == 422


def test_create_lead_missing_name(api):
    r = api.post(f"{BASE_URL}/api/leads", json={"type": "demo", "email": "a@b.com"})
    assert r.status_code == 422


def test_listing_leads_needs_an_admin(api):
    """Anyone can submit a lead; only Cinex360 admins can list them (see tests/integration/test_leads_admin.py)."""
    r = api.get(f"{BASE_URL}/api/leads")
    assert r.status_code == 401
