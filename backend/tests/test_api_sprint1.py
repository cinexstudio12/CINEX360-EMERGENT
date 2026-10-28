"""Sprint 1 flows through HTTP: auth, market, onboarding, CSV, audit."""

from tests.conftest import auth, signup

CSV = """\
Bill No,Bill Date,Grand Total,Pax,Items,Customer Phone
B1001,2026-10-01 13:04,840.00,2,Masala Dosa; Filter Coffee,9876543210
B1002,2026-10-01 19:40,260.50,1,Filter Coffee,
"""


def test_health_and_integration_stubs(client):
    health = client.get("/api/")
    assert health.status_code == 200
    body = health.json()
    assert body["service"] == "cinex360"
    assert body["storage"] == "file"
    status = client.get("/api/integrations/status").json()
    assert status["whatsapp"]["called"] is False
    assert status["instagram"]["mode"] == "stub"
    assert status["google_business_profile"]["mode"] == "stub"
    assert status["email"]["mode"] == "log"


def test_signup_login_logout_and_reset(client):
    token, account = signup(client)
    assert account["user"]["email"] == "owner@example.com"
    assert account["outlet"]["name"] == "Harbour Cafe"
    assert account["market"]["currency"] is None
    assert account["settings"]["mode"] == "copilot"
    assert account["next_onboarding_step"] == "market"

    me = client.get("/api/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["outlet"]["id"] == account["outlet"]["id"]

    logged_out = client.post("/api/auth/logout", headers=auth(token))
    assert logged_out.status_code == 200
    again = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "correct-horse"})
    assert again.status_code == 200
    bad = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "nope"})
    assert bad.status_code == 401

    forgot = client.post("/api/auth/forgot", json={"identifier": "owner@example.com"})
    assert forgot.status_code == 200
    reset_token = forgot.json()["reset_token"]
    reset = client.post("/api/auth/reset", json={"token": reset_token, "password": "a-new-password"})
    assert reset.status_code == 200
    old = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "correct-horse"})
    assert old.status_code == 401
    new = client.post("/api/auth/login", json={"identifier": "owner@example.com", "password": "a-new-password"})
    assert new.status_code == 200

    # A second signup with the same email is refused. One account, one outlet.
    duplicate = client.post(
        "/api/auth/signup",
        json={"name": "Asha", "outlet_name": "Other", "password": "correct-horse", "email": "owner@example.com"},
    )
    assert duplicate.status_code == 409
    phone_account = client.post(
        "/api/auth/signup",
        json={"name": "Ravi", "outlet_name": "Lane Cafe", "password": "correct-horse", "phone": "+65 8123 4567"},
    )
    assert phone_account.status_code == 201
    phone_login = client.post("/api/auth/login", json={"identifier": "+6581234567", "password": "correct-horse"})
    assert phone_login.status_code == 200


def test_switching_presets_changes_market_without_a_code_path(client):
    token, _account = signup(client)
    headers = auth(token)
    presets = client.get("/api/reference").json()["presets"]
    by_id = {item["id"]: item for item in presets}
    assert by_id["IN"]["summary"]["currency"] == "INR"
    assert by_id["SG"]["summary"]["currency"] == "SGD"
    assert "Diwali" in {event["name"] for event in by_id["IN"]["summary"]["festival_set"]["events"]}
    assert "National Day" in {event["name"] for event in by_id["SG"]["summary"]["festival_set"]["events"]}
    assert by_id["IN"]["summary"]["marketing_rate"]["rate"] == "0.8631"
    assert by_id["SG"]["summary"]["marketing_rate"]["currency"] == "USD"

    india = client.put("/api/outlet/market", headers=headers, json={"preset_id": "IN"})
    assert india.status_code == 200
    resolved = india.json()["resolved_market"]
    assert resolved["timezone"] == "Asia/Kolkata"
    assert {item["id"] for item in resolved["pos_options"]} == {"csv", "petpooja", "restroworks"}

    singapore = client.put("/api/outlet/market", headers=headers, json={"preset_id": "SG"})
    assert singapore.status_code == 200
    resolved = singapore.json()["resolved_market"]
    assert resolved["currency"] == "SGD"
    assert resolved["timezone"] == "Asia/Singapore"
    assert {item["id"] for item in resolved["pos_options"]} == {"csv", "eats365"}
    assert resolved["marketing_rate"]["rate"] == "0.0732"

    # A connector from the other market is rejected. CSV remains allowed.
    refused = client.put(
        "/api/outlet/market",
        headers=headers,
        json={
            "country": "SG",
            "currency": "SGD",
            "timezone": "Asia/Singapore",
            "date_order": "DMY",
            "festival_set_id": "SG-national",
            "pos_connector": "petpooja",
            "whatsapp_rate_market": "SG",
            "language": "en",
            "tone": "warm",
        },
    )
    assert refused.status_code == 400


def test_onboarding_skip_is_evidence_and_menu_waits_for_confirm(client):
    token, _account = signup(client)
    headers = auth(token)
    client.put("/api/outlet/market", headers=headers, json={"preset_id": "IN"})
    skipped = client.put(
        "/api/outlet/onboarding/answers",
        headers=headers,
        json={"field": "average_bill", "skipped": True},
    )
    assert skipped.status_code == 200
    saved = client.put(
        "/api/outlet/onboarding/answers",
        headers=headers,
        json={"field": "seating", "value": 36},
    )
    assert saved.status_code == 200
    mix = client.put(
        "/api/outlet/onboarding/answers",
        headers=headers,
        json={"field": "service_mix", "value": {"dine_in_pct": 70, "delivery_pct": 30}},
    )
    assert mix.status_code == 200

    parsed = client.post(
        "/api/outlet/menu/parse",
        headers=headers,
        files={"file": ("menu.txt", b"Masala Dosa, 120\nFilter Coffee - 80\n", "text/plain")},
    )
    assert parsed.status_code == 200
    assert parsed.json()["saved"] is False
    assert len(parsed.json()["items"]) == 2
    before = client.get("/api/outlet/onboarding", headers=headers).json()
    assert before["menu_items"] == []
    assert before["menu_draft"]["parser"] == "heuristic"

    confirmed = client.post(
        "/api/outlet/menu/confirm",
        headers=headers,
        json={"items": [{"name": "Masala Dosa", "price": "120"}, {"name": "Filter Coffee", "price": "80"}], "source": "upload"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["items"][0]["currency"] == "INR"
    after = client.get("/api/outlet/onboarding", headers=headers).json()
    assert len(after["menu_items"]) == 2
    assert after["menu_draft"] is None

    gaps = client.get("/api/outlet/evidence", headers=headers).json()["gaps"]
    by_field = {gap["field"]: gap for gap in gaps}
    assert by_field["average_bill"]["status"] == "skipped"
    assert "menu" not in by_field
    assert "market" not in by_field


def test_csv_import_dedupes_and_stays_inside_the_outlet(client):
    token, account = signup(client)
    headers = auth(token)
    client.put("/api/outlet/market", headers=headers, json={"preset_id": "IN"})
    preview = client.post(
        "/api/outlet/bills/preview",
        headers=headers,
        files={"file": ("bills.csv", CSV.encode(), "text/csv")},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["suggested_mapping"]["bill_total"] == "Grand Total"
    first = client.post(
        "/api/outlet/bills/import",
        headers=headers,
        json={"token": body["token"], "mapping": body["suggested_mapping"], "consent_basis": None},
    )
    assert first.status_code == 200, first.text
    assert first.json()["inserted"] == 2
    assert first.json()["skipped_duplicates"] == 0
    listed = client.get("/api/outlet/bills", headers=headers).json()["bills"]
    phone_bill = next(bill for bill in listed if bill["bill_id"] == "B1001")
    assert phone_bill["has_phone"] is True
    assert phone_bill["customer_phone_raw"] is None
    assert phone_bill["currency"] == "INR"
    assert "9876543210" not in str(listed)
    summary = client.get("/api/outlet/bills/summary", headers=headers).json()
    assert summary["count"] == 2
    assert summary["totals_by_currency"] == {"INR": "1100.50"}

    again_preview = client.post(
        "/api/outlet/bills/preview",
        headers=headers,
        files={"file": ("bills.csv", CSV.encode(), "text/csv")},
    )
    second = client.post(
        "/api/outlet/bills/import",
        headers=headers,
        json={
            "token": again_preview.json()["token"],
            "mapping": again_preview.json()["suggested_mapping"],
            "consent_basis": "owner_confirmed_pos_consent",
        },
    )
    assert second.json()["inserted"] == 0
    assert second.json()["skipped_duplicates"] == 2
    assert second.json()["file_seen_before"] is True
    assert client.get("/api/outlet/bills/summary", headers=headers).json()["count"] == 2

    other_token, _other = signup(client, email="other@example.com", outlet="Other Cafe")
    other_bills = client.get("/api/outlet/bills", headers=auth(other_token)).json()
    assert other_bills["bills"] == []
    assert account["outlet"]["id"] != client.get("/api/auth/me", headers=auth(other_token)).json()["outlet"]["id"]


def test_executor_gate_and_audit_log(client):
    token, _account = signup(client)
    headers = auth(token)
    clean = {"action": "approve", "entity_type": "draft", "entity_id": "skeleton-1", "draft_text": "Thanks for coming in."}
    approved = client.post("/api/outlet/decisions", headers=headers, json=clean)
    assert approved.status_code == 200
    assert approved.json()["outcome"] == "recorded"
    assert approved.json()["executed"] is False

    executed = client.post(
        "/api/outlet/decisions",
        headers=headers,
        json={"action": "execute", "entity_type": "draft", "entity_id": "skeleton-1", "draft_text": "Thanks for coming in."},
    )
    assert executed.json()["outcome"] == "allowed"
    assert executed.json()["executed"] is True

    bad = client.post(
        "/api/outlet/decisions",
        headers=headers,
        json={"action": "approve", "entity_type": "draft", "entity_id": "skeleton-2", "draft_text": "We will refund 50%."},
    )
    assert bad.json()["outcome"] == "blocked"

    client.put(
        "/api/outlet/settings",
        headers=headers,
        json={"mode": "advisor", "max_discount_pct": 10, "banned_words": [], "banned_claims": ["free meal"]},
    )
    blocked = client.post(
        "/api/outlet/decisions",
        headers=headers,
        json={"action": "execute", "entity_type": "draft", "entity_id": "skeleton-1"},
    )
    assert blocked.json()["outcome"] == "blocked"
    assert "advisor_mode" in blocked.json()["reasons"]

    client.put(
        "/api/outlet/settings",
        headers=headers,
        json={"mode": "copilot", "max_discount_pct": 10, "banned_words": [], "banned_claims": []},
    )
    client.post("/api/outlet/pause", headers=headers, json={"paused": True})
    paused = client.post(
        "/api/outlet/decisions",
        headers=headers,
        json={"action": "execute", "entity_type": "draft", "entity_id": "skeleton-1"},
    )
    assert "paused" in paused.json()["reasons"]

    log = client.get("/api/outlet/audit", headers=headers).json()["entries"]
    actions = {(entry["action"], entry["outcome"]) for entry in log}
    assert ("approve", "recorded") in actions
    assert ("execute", "allowed") in actions
    assert ("execute", "blocked") in actions
    assert ("pause", "recorded") in actions
    approve_row = next(entry for entry in log if entry["action"] == "approve" and entry["outcome"] == "recorded")
    assert approve_row["actor_name"] == "Asha"
    assert approve_row["created_at"]
    assert approve_row["entity_id"] == "skeleton-1"


def test_sample_csv_downloads(client):
    response = client.get("/api/fixtures/sample-pos.csv")
    assert response.status_code == 200
    assert "Bill No" in response.text
