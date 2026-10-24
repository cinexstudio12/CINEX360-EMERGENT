"""Backend tests for Cinex360 CRM endpoints (/api/customers, /api/outlets, /api/tags)."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f"{BASE_URL}/api"


def new_business(name="TEST_Kitchen"):
    """Sign up a fresh business and return a logged-in session."""
    s = requests.Session()
    r = s.post(f"{API}/auth/signup", json={
        "full_name": "TEST_Owner",
        "email": f"test_{uuid.uuid4().hex[:12]}@example.com",
        "password": "correct-horse-battery",
        "business_name": name,
    })
    assert r.status_code == 201, r.text
    return s


def create(s, **fields):
    return s.post(f"{API}/customers", json=fields)


def iso(days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


class TestCustomers:
    def test_requires_login(self):
        assert requests.get(f"{API}/customers").status_code == 401
        assert requests.post(f"{API}/customers", json={"phone": "91234567"}).status_code == 401

    def test_create_normalises_phone_and_email(self):
        s = new_business()
        r = create(s, full_name="Sarah Lim", phone="9123 4567", email="Sarah.Lim@Example.com",
                   acquisition_channel="instagram", tags=["VIP", "vip", " Brunch "], consents=["whatsapp"])
        assert r.status_code == 201, r.text
        c = r.json()
        assert c["phone"] == "+6591234567"
        assert c["email"] == "sarah.lim@example.com"
        assert sorted(c["tags"]) == ["Brunch", "VIP"]
        assert c["consents"]["whatsapp"]["status"] == "granted"
        assert c["visit_count"] == 0 and c["total_spent"] == 0 and c["segment"] == "New"
        assert c["visits"] == []

    def test_contact_required_and_phone_validated(self):
        s = new_business()
        r = create(s, full_name="Nobody")
        assert r.status_code == 422
        assert "phone number or an email" in r.text
        assert create(s, phone="12").status_code == 422
        assert create(s, phone="", email="").status_code == 422

    def test_duplicate_phone_in_any_format(self):
        s = new_business()
        assert create(s, phone="91234567").status_code == 201
        r = create(s, phone="+65 9123-4567")
        assert r.status_code == 409
        # The same person can be a customer of a different business
        assert create(new_business(), phone="91234567").status_code == 201

    def test_other_business_cannot_touch_customer(self):
        a, b = new_business("TEST_A"), new_business("TEST_B")
        cid = create(a, full_name="Private", phone="81234567").json()["id"]

        assert b.get(f"{API}/customers/{cid}").status_code == 404
        assert b.patch(f"{API}/customers/{cid}", json={"full_name": "Hacked"}).status_code == 404
        assert b.delete(f"{API}/customers/{cid}").status_code == 404
        assert b.post(f"{API}/customers/{cid}/visits", json={"amount": 10}).status_code == 404
        assert b.post(f"{API}/customers/{cid}/consents", json={"channel": "sms", "status": "granted"}).status_code == 404
        assert b.get(f"{API}/customers").json()["total"] == 0
        # A's outlet can't be used by B either
        a_outlet = a.get(f"{API}/outlets").json()[0]["id"]
        b_cid = create(b, phone="87654321").json()["id"]
        assert b.post(f"{API}/customers/{b_cid}/visits", json={"outlet_id": a_outlet}).status_code == 422

        assert a.get(f"{API}/customers/{cid}").json()["full_name"] == "Private"

    def test_update_and_tags(self):
        s = new_business()
        cid = create(s, phone="91230000", tags=["Old"]).json()["id"]
        r = s.patch(f"{API}/customers/{cid}", json={"full_name": "Ravi", "tags": ["Office lunch"], "birthday": "1990-04-02"})
        assert r.status_code == 200, r.text
        assert r.json()["full_name"] == "Ravi"
        assert r.json()["tags"] == ["Office lunch"]
        assert r.json()["birthday"] == "1990-04-02"
        assert sorted(s.get(f"{API}/tags").json()) == ["Office lunch", "Old"]
        # Removing the only contact detail is refused
        assert s.patch(f"{API}/customers/{cid}", json={"phone": None}).status_code == 422

    def test_delete_customer(self):
        s = new_business()
        cid = create(s, phone="91239999").json()["id"]
        s.post(f"{API}/customers/{cid}/visits", json={"amount": 20})
        assert s.delete(f"{API}/customers/{cid}").status_code == 204
        assert s.get(f"{API}/customers/{cid}").status_code == 404


class TestVisitsAndSegments:
    def test_visits_update_stats(self):
        s = new_business()
        cid = create(s, phone="90001111").json()["id"]
        assert s.post(f"{API}/customers/{cid}/visits", json={"amount": 40.5, "party_size": 2}).status_code == 201
        r = s.post(f"{API}/customers/{cid}/visits", json={"amount": 19.5, "visited_at": iso(days_ago=3), "external_ref": "BILL-1"})
        assert r.status_code == 201, r.text
        c = r.json()
        assert c["visit_count"] == 2
        assert c["total_spent"] == 60.0
        assert c["avg_spent"] == 30.0
        assert c["segment"] == "Regular"
        assert len(c["visits"]) == 2 and c["visits"][0]["amount"] == 40.5
        assert c["visits"][0]["outlet_name"] == "TEST_Kitchen"

    def test_visit_rules(self):
        s = new_business()
        cid = create(s, phone="90002222").json()["id"]
        assert s.post(f"{API}/customers/{cid}/visits", json={"visited_at": iso(days_ago=-2)}).status_code == 422
        assert s.post(f"{API}/customers/{cid}/visits", json={"amount": -1}).status_code == 422
        assert s.post(f"{API}/customers/{cid}/visits", json={"external_ref": "B-9"}).status_code == 201
        assert s.post(f"{API}/customers/{cid}/visits", json={"external_ref": "B-9"}).status_code == 409

    def test_segments(self):
        s = new_business()
        at_risk = create(s, phone="90003333").json()["id"]
        s.post(f"{API}/customers/{at_risk}/visits", json={"visited_at": iso(days_ago=45)})
        lost = create(s, phone="90004444").json()["id"]
        s.post(f"{API}/customers/{lost}/visits", json={"visited_at": iso(days_ago=120)})
        vip = create(s, phone="90005555").json()["id"]
        for i in range(10):
            s.post(f"{API}/customers/{vip}/visits", json={"visited_at": iso(days_ago=i), "amount": 10})
        create(s, phone="90006666")  # no visits, just signed up

        seg = {c["phone"]: c["segment"] for c in s.get(f"{API}/customers").json()["items"]}
        assert seg == {"+6590003333": "At Risk", "+6590004444": "Lost", "+6590005555": "VIP", "+6590006666": "New"}

        only_risk = s.get(f"{API}/customers", params={"segment": "At Risk"}).json()
        assert only_risk["total"] == 1 and only_risk["items"][0]["id"] == at_risk

        summary = s.get(f"{API}/customers/summary").json()
        assert summary["total"] == 4
        assert summary["at_risk"] == 1
        assert summary["segments"]["VIP"] == 1
        assert summary["returning_rate"] == 33.3  # 1 of the 3 customers with visits came back
        assert summary["avg_lifetime_spend"] == round(100 / 3, 2)


class TestSearchAndConsent:
    def test_search(self):
        s = new_business()
        create(s, full_name="Mei Ling Chua", phone="97890123")
        create(s, full_name="Kevin Ong", email="kevin@example.com")
        assert [c["full_name"] for c in s.get(f"{API}/customers", params={"q": "mei"}).json()["items"]] == ["Mei Ling Chua"]
        assert s.get(f"{API}/customers", params={"q": "7890"}).json()["total"] == 1
        assert s.get(f"{API}/customers", params={"q": "KEVIN@"}).json()["total"] == 1
        assert s.get(f"{API}/customers", params={"q": "nobody"}).json()["total"] == 0

    def test_consent_latest_wins(self):
        s = new_business()
        cid = create(s, phone="90007777", consents=["whatsapp", "sms"]).json()["id"]
        r = s.post(f"{API}/customers/{cid}/consents", json={"channel": "whatsapp", "status": "withdrawn", "evidence": "Asked at counter"})
        assert r.status_code == 201
        consents = r.json()["consents"]
        assert consents["whatsapp"]["status"] == "withdrawn"
        assert consents["sms"]["status"] == "granted"
        assert "email" not in consents
