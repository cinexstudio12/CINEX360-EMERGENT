"""Backend tests for Cinex360 /api/leads endpoints.

These call the old Emergent preview URL, not the local Sprint 1 server.
They stay in the tree so that check can still be run on purpose.
"""
import os
import pytest

try:
    import requests
except ImportError:  # local Sprint 1 venv does not install requests
    requests = None

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_REMOTE_LEAD_TESTS") != "1" or requests is None,
    reason="Hits the old Emergent preview. Set RUN_REMOTE_LEAD_TESTS=1 and install requests to run.",
)

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://order-intelligence-13.preview.emergentagent.com').rstrip('/')
# Fall back to frontend .env since backend tests use public URL
if not BASE_URL:
    with open('/app/frontend/.env') as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                BASE_URL = line.split('=', 1)[1].strip().rstrip('/')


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
    # Verify persistence via GET
    r2 = api.get(f"{BASE_URL}/api/leads", params={"limit": 100})
    assert r2.status_code == 200
    ids = [x["id"] for x in r2.json()]
    assert d["id"] in ids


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


def test_list_leads_default(api):
    r = api.get(f"{BASE_URL}/api/leads")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_list_leads_limit_5(api):
    r = api.get(f"{BASE_URL}/api/leads", params={"limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) <= 5


def test_list_leads_limit_zero(api):
    r = api.get(f"{BASE_URL}/api/leads", params={"limit": 0})
    assert r.status_code == 400


def test_list_leads_limit_over_max(api):
    r = api.get(f"{BASE_URL}/api/leads", params={"limit": 1000})
    assert r.status_code == 400
