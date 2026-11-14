"""Integration tests: the counter screen (visits, voucher redemption, stamps)."""
import pytest

from .conftest import PASSWORD, link_token, signup, unique_email

pytestmark = pytest.mark.anyio


async def setup(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Counter Cafe")
    slug = (await owner.get("/api/capture/settings")).json()["public_slug"]
    return owner, slug


async def welcome_voucher(make_client, slug, phone):
    r = await (await make_client()).post(f"/api/public/{slug}/join", json={"phone": phone})
    return r.json()["voucher"]


async def test_record_visit_by_phone(make_client):
    owner, _ = await setup(make_client)
    r = await owner.post("/api/counter/visit", json={"phone": "9111 2222", "name": "Ana", "amount": 23.5, "party_size": 2})
    assert r.status_code == 201
    assert r.json()["customer"]["phone"] == "+6591112222"
    look = (await owner.get("/api/counter/lookup", params={"phone": "91112222"})).json()
    assert look["found"] and look["customer"]["name"] == "Ana" and look["customer"]["visit_count"] == 1
    assert (await owner.get("/api/counter/lookup", params={"phone": "98765432"})).json()["found"] is False
    # Anonymous visit (no phone) is allowed for plain bill entry
    assert (await owner.post("/api/counter/visit", json={"amount": 10})).status_code == 201


async def test_redeem_voucher_records_revenue_and_discount(make_client):
    owner, slug = await setup(make_client)
    v = await welcome_voucher(make_client, slug, "92223333")
    check = (await owner.get(f"/api/counter/vouchers/{v['code'].lower()}")).json()
    assert check["status"] == "active" and check["customer"]["phone"] == "+6592223333"

    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 45})
    assert r.status_code == 201, r.text
    red = r.json()["voucher"]
    assert red["status"] == "redeemed" and red["discount_given"] == 5.0  # 10% off a S$50 bill
    # The visit is on the voucher owner's record
    c = (await owner.get("/api/customers", params={"q": "2223333"})).json()["items"][0]
    assert c["visit_count"] == 1 and c["total_spent"] == 45.0
    # Used once only
    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 45})
    assert r.status_code == 422 and "already been used" in r.json()["detail"]
    vs = (await owner.get("/api/vouchers", params={"status": "redeemed"})).json()
    assert [x["code"] for x in vs] == [v["code"]]


async def test_voucher_rules_at_counter(make_client):
    owner, slug = await setup(make_client)
    await owner.put("/api/capture/settings", json={"welcome_offer": {
        "enabled": True, "title": "S$5 off S$30", "discount_type": "amount", "discount_value": 5, "min_spend": 30, "expiry_days": 7}})
    v = await welcome_voucher(make_client, slug, "93334444")
    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 20})
    assert r.status_code == 422 and "at least S$30" in r.json()["detail"]
    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "phone": "95550000", "amount": 40})
    assert r.status_code == 422 and "different customer" in r.json()["detail"]
    r = await owner.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 26})  # S$31 before the S$5
    assert r.status_code == 201 and r.json()["voucher"]["discount_given"] == 5.0
    assert (await owner.post("/api/counter/visit", json={"voucher_code": "ZZZZZZ", "amount": 10})).status_code == 404


async def test_staff_can_use_counter_and_vouchers_are_private(make_client, outbox):
    owner, slug = await setup(make_client)
    owner_email = (await owner.get("/api/auth/me")).json()["email"]
    await owner.post("/api/auth/verify-email", json={"token": link_token(outbox, owner_email, "/verify-email")})
    staff_email = unique_email("staff")
    await owner.post("/api/team/invitations", json={"email": staff_email, "role": "staff"})
    staff = await make_client()
    await staff.post("/api/auth/accept-invitation", json={"token": link_token(outbox, staff_email, "/accept-invite"),
                                                          "full_name": "Staff", "password": PASSWORD})
    v = await welcome_voucher(make_client, slug, "94445555")
    assert (await staff.get("/api/counter/today")).status_code == 200
    assert (await staff.post("/api/counter/visit", json={"voucher_code": v["code"], "amount": 18})).status_code == 201
    # Staff can't see capture settings or the message log
    assert (await staff.get("/api/capture/settings")).status_code == 403

    other = await make_client()
    await signup(other)
    assert (await other.get(f"/api/counter/vouchers/{v['code']}")).status_code == 404


async def test_stamp_needs_customer(make_client):
    owner, _ = await setup(make_client)
    r = await owner.post("/api/counter/visit", json={"amount": 10, "add_stamp": True})
    assert r.status_code == 422 and "mobile number" in r.json()["detail"]
    r = await owner.post("/api/counter/visit", json={"phone": "96667777", "amount": 10, "add_stamp": True})
    assert r.json()["stamp"]["stamps"] == 1
    r = await owner.post("/api/counter/visit", json={"phone": "96667777", "amount": 12, "add_stamp": True})
    assert r.json()["stamp"] == {"already_today": True}
