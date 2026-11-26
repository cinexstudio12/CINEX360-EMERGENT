"""Integration tests: one business can never read, change or delete another business's data.

Business A creates one of each main kind of object; business B (a different signed-up owner) tries every
route that takes an id, by path or in the request body, and must get 404 (or 422 "Unknown outlet" for a
body outlet id, matching the existing style) and empty lists. A's objects must be unchanged afterwards.

The last test walks every route in the app and fails if one that isn't on the public allowlist has no
login dependency, so a new endpoint can't silently skip auth.
"""
import io
import uuid
from datetime import date

import pytest
from fastapi.routing import APIRoute, iter_route_contexts

import auth
import models
from db import SessionLocal
from .conftest import link_token, signup, unique_email

pytestmark = pytest.mark.anyio

FILE_MAPPING = {"mapping": {"bill_ref": "Receipt No", "date": "Date", "time": "Time", "amount": "Total (SGD)"}}


def photo() -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (800, 600), (200, 120, 40)).save(out, format="JPEG")
    return out.getvalue()


async def ok(r, code=(200, 201)):
    assert r.status_code in ((code,) if isinstance(code, int) else code), r.text
    return r.json() if r.content else None


async def business_a(make_client, outbox) -> tuple:
    """Business A with one of everything; returns (client, ids)."""
    a = await make_client()
    email = unique_email("tenant_a")
    await signup(a, email=email, business="TEST Tenant A")
    await ok(await a.post("/api/auth/verify-email", json={"token": link_token(outbox, email, "/verify-email")}))  # needed to invite
    me = await ok(await a.get("/api/auth/me"))
    ids = {"owner": me["user"]["id"] if "user" in me else me["id"]}
    ids["outlet"] = (await ok(await a.get("/api/outlets")))[0]["id"]
    slug = (await ok(await a.get("/api/capture/settings")))["public_slug"]

    # A diner who signed up by QR: customer, consents, welcome voucher, WhatsApp message, feedback
    guest = await make_client()
    await ok(await guest.post(f"/api/public/{slug}/join", json={
        "phone": "9123 4567", "email": "tenant-a@example.com", "name": "Tenant A Diner", "consents": ["whatsapp", "email"],
        "placement": "table"}))
    await guest.post(f"/api/public/{slug}/feedback", json={"rating": 4, "comment": "Nice", "phone": "91234567"})
    ids["customer"] = (await ok(await a.get("/api/customers")))["items"][0]["id"]
    await ok(await a.post(f"/api/customers/{ids['customer']}/visits", json={"amount": 20}))
    ids["voucher_code"] = (await ok(await a.get("/api/vouchers")))[0]["code"]

    ids["campaign"] = (await ok(await a.post("/api/campaigns", json={"kind": "winback", "overrides": {}})))["id"]
    imp = await ok(await a.post("/api/pos/imports", json={"kind": "csv", "rows": [
        {"bill_no": "T-1", "date": "2026-10-20", "time": "12:30", "amount": "42.80"}]}))
    ids["import"] = imp["import_id"]
    csv = b"Receipt No,Date,Time,Total (SGD)\nT-2,01/11/2026,12:30,10.00\n"
    ids["file"] = (await ok(await a.post("/api/pos/files", files={"file": ("daily.csv", csv, "text/csv")})))["file_id"]
    ids["source"] = (await ok(await a.post("/api/pos/sources", json={"kind": "url", "name": "Sheet",
                                                                      "url": "https://sheets.example.com/a.csv"})))["id"]
    ids["menu_item"] = (await ok(await a.post("/api/menu/items", json={"name": "Laksa", "price": 8.5})))["id"]
    ids["ingredient"] = (await ok(await a.post("/api/inventory/ingredients", json={"name": "Noodles", "unit": "g",
                                                                                  "supplier_email": "s@example.com"})))["id"]
    await ok(await a.put(f"/api/menu/items/{ids['menu_item']}/recipe", json=[{"ingredient_id": ids["ingredient"], "quantity": 100}]))
    await ok(await a.post("/api/inventory/movements", json={"ingredient_id": ids["ingredient"], "kind": "opening", "quantity": 5000}))
    ids["media"] = (await ok(await a.post("/api/media", files={"file": ("a.jpg", photo(), "image/jpeg")}, data={"title": "A"})))["id"]
    ids["post"] = (await ok(await a.post("/api/content/drafts", json={"count": 1})))["items"][0]["id"]
    ids["review"] = (await ok(await a.post("/api/reviews", json={"author": "Mei", "rating": 2, "text": "Cold"})))["id"]
    ids["event"] = (await ok(await a.post("/api/calendar/events", json={"event_date": "2026-11-14", "title": "Pasar malam"})))["id"]
    await ok(await a.post("/api/ads/spend", json={"platform": "google", "spend_date": str(date.today()), "amount": 12}))
    ids["spend"] = (await ok(await a.get("/api/ads/spend")))[0]["id"]
    await ok(await a.post("/api/team/invitations", json={"email": f"staff_{uuid.uuid4().hex[:8]}@example.com", "role": "staff"}))
    ids["invitation"] = (await ok(await a.get("/api/team")))["invitations"][0]["id"]

    # A Today action and a notification (made by the app itself, so written directly)
    async with SessionLocal() as s:
        bid = (await s.get(models.User, uuid.UUID(ids["owner"]))).business_id
        ids["business"] = str(bid)
        action = models.TodayAction(business_id=bid, day=date.today(), key="test:tenant", kind="navigate", title="Look",
                                    reason="Test", payload={"module": "diners"})
        note = models.Notification(business_id=bid, kind="test", title="Only for A")
        s.add_all([action, note])
        await s.commit()
        ids["action"], ids["notification"] = str(action.id), str(note.id)
    return a, ids


async def business_b(make_client):
    b = await make_client()
    await signup(b, business="TEST Tenant B")
    return b


async def test_other_business_gets_404_for_every_id_route(make_client, outbox):
    a, ids = await business_a(make_client, outbox)
    b = await business_b(make_client)
    c, cam, it, ing = ids["customer"], ids["campaign"], ids["menu_item"], ids["ingredient"]

    not_found = [
        # Customers (CRM, PDPA)
        ("GET", f"/api/customers/{c}", None),
        ("PATCH", f"/api/customers/{c}", {"full_name": "Hacked"}),
        ("DELETE", f"/api/customers/{c}", None),
        ("POST", f"/api/customers/{c}/visits", {"amount": 5}),
        ("POST", f"/api/customers/{c}/consents", {"channel": "email", "status": "withdrawn"}),
        ("GET", f"/api/customers/{c}/export", None),
        # POS
        ("POST", f"/api/pos/files/{ids['file']}/preview", FILE_MAPPING),
        ("POST", f"/api/pos/files/{ids['file']}/import", FILE_MAPPING),
        ("DELETE", f"/api/pos/imports/{ids['import']}", None),
        ("PUT", f"/api/pos/sources/{ids['source']}", {"kind": "url", "name": "Mine", "url": "https://evil.example.com/x.csv"}),
        ("DELETE", f"/api/pos/sources/{ids['source']}", None),
        ("POST", f"/api/pos/sources/{ids['source']}/run", None),
        # Team and outlets
        ("DELETE", f"/api/team/invitations/{ids['invitation']}", None),
        ("PATCH", f"/api/team/members/{ids['owner']}", {"role": "staff"}),
        ("DELETE", f"/api/team/members/{ids['owner']}", None),
        ("PATCH", f"/api/outlets/{ids['outlet']}", {"name": "Hacked"}),
        # Counter
        ("GET", f"/api/counter/vouchers/{ids['voucher_code']}", None),
        ("POST", "/api/counter/visit", {"voucher_code": ids["voucher_code"]}),
        # Campaigns and results
        ("GET", f"/api/campaigns/{cam}", None),
        ("PUT", f"/api/campaigns/{cam}", {"name": "Hacked", "channel": "email", "message": "Hello there"}),
        ("DELETE", f"/api/campaigns/{cam}", None),
        ("POST", f"/api/campaigns/{cam}/preview", None),
        ("POST", f"/api/campaigns/{cam}/send", None),
        ("POST", f"/api/campaigns/{cam}/status", {"status": "paused"}),
        ("POST", f"/api/campaigns/{cam}/duplicate", None),
        ("GET", f"/api/campaigns/{cam}/recipients", None),
        ("GET", f"/api/results/before-after?campaign_id={cam}", None),
        # Ads
        ("DELETE", f"/api/ads/spend/{ids['spend']}", None),
        # Menu and inventory
        ("PUT", f"/api/menu/items/{it}", {"name": "Hacked"}),
        ("DELETE", f"/api/menu/items/{it}", None),
        ("POST", f"/api/menu/items/{it}/aliases", {"alias": "x"}),
        ("GET", f"/api/menu/items/{it}/recipe", None),
        ("PUT", f"/api/menu/items/{it}/recipe", []),
        ("PUT", f"/api/inventory/ingredients/{ing}", {"name": "Hacked", "unit": "g"}),
        ("DELETE", f"/api/inventory/ingredients/{ing}", None),
        ("POST", "/api/inventory/movements", {"ingredient_id": ing, "kind": "waste", "quantity": 100}),
        ("POST", "/api/inventory/orders/send", {"lines": [{"ingredient_id": ing, "quantity": 1}]}),
        # Studio: media, content, reviews, calendar, Today
        ("POST", f"/api/media/{ids['media']}/quick-fix", {}),
        ("POST", f"/api/media/{ids['media']}/enhance", {}),
        ("DELETE", f"/api/media/{ids['media']}", None),
        ("PUT", f"/api/content/{ids['post']}", {"caption": "Hacked"}),
        ("POST", f"/api/content/{ids['post']}/approve", {}),
        ("POST", f"/api/content/{ids['post']}/mark-posted", None),
        ("POST", f"/api/content/{ids['post']}/skip", None),
        ("POST", f"/api/reviews/{ids['review']}/draft", None),
        ("PUT", f"/api/reviews/{ids['review']}/reply", {"text": "Hacked"}),
        ("POST", f"/api/reviews/{ids['review']}/approve", None),
        ("POST", f"/api/reviews/{ids['review']}/mark-posted", None),
        ("DELETE", f"/api/reviews/{ids['review']}", None),
        ("DELETE", f"/api/calendar/events/{ids['event']}", None),
        ("POST", f"/api/today/{ids['action']}/approve", None),
        ("POST", f"/api/today/{ids['action']}/skip", {}),
    ]
    wrong = []
    for method, path, body in not_found:
        r = await b.request(method, path, json=body)
        if r.status_code != 404:
            wrong.append(f"{method} {path} -> {r.status_code} {r.text[:200]}")
    assert not wrong, "\n".join(wrong)

    # Ids of A's objects inside B's request bodies are refused
    outlet = ids["outlet"]
    body_refused = [
        ("POST", "/api/counter/visit", {"phone": "98887777", "outlet_id": outlet}),
        ("POST", "/api/pos/imports", {"kind": "csv", "outlet_id": outlet, "rows": [
            {"bill_no": "X-1", "date": "2026-10-20", "time": "12:30", "amount": "1"}]}),
        ("PUT", "/api/pos/daily-summaries", {"business_date": "2026-10-20", "outlet_id": outlet, "gross_sales": 1}),
        ("POST", "/api/pos/sources", {"kind": "url", "name": "x", "url": "https://x.example.com/a.csv", "outlet_id": outlet}),
        ("PUT", "/api/inventory/settings", {"outlet_id": outlet}),
        ("PUT", "/api/wifi/settings", {"enabled": False, "brand": "generic", "outlet_id": outlet}),
        ("POST", "/api/campaigns", {"kind": "winback", "overrides": {"offer": {
            "title": "x", "discount_type": "amount", "discount_value": 5, "outlet_id": outlet}}}),
        ("PUT", "/api/capture/settings", {"welcome_offer": {
            "title": "x", "discount_type": "amount", "discount_value": 5, "outlet_id": outlet}}),
        ("POST", "/api/content/drafts", {"count": 1, "media_ids": [ids["media"]]}),
    ]
    for method, path, body in body_refused:
        r = await b.request(method, path, json=body)
        # 422 must be our ownership check, not a malformed test body
        if not (r.status_code == 404 or (r.status_code == 422 and isinstance(r.json()["detail"], str))):
            wrong.append(f"{method} {path} -> {r.status_code} {r.text[:200]}")
    assert not wrong, "\n".join(wrong)
    b_customer = (await ok(await b.post("/api/customers", json={"phone": "98887777"})))["id"]
    r = await b.post(f"/api/customers/{b_customer}/visits", json={"amount": 5, "outlet_id": outlet})
    assert r.status_code in (404, 422), r.text
    b_campaign = (await ok(await b.post("/api/campaigns", json={"kind": "winback", "overrides": {}})))
    r = await b.put(f"/api/campaigns/{b_campaign['id']}", json={
        "name": "x", "channel": "email", "message": "Hello there",
        "offer": {"title": "x", "discount_type": "amount", "discount_value": 5, "outlet_id": outlet}})
    assert r.status_code == 422, r.text
    b_item = (await ok(await b.post("/api/menu/items", json={"name": "B dish"})))["id"]
    r = await b.put(f"/api/menu/items/{b_item}/recipe", json=[{"ingredient_id": ing, "quantity": 1}])
    assert r.status_code == 404, r.text
    assert (await ok(await b.post("/api/notifications/read", json={"ids": [ids["notification"]]})))["marked"] == 0

    # B's lists and filters show none of A's data
    assert [x["id"] for x in (await ok(await b.get("/api/customers")))["items"]] == [b_customer]
    assert (await ok(await b.get("/api/counter/lookup", params={"phone": "91234567"})))["found"] is False
    assert (await ok(await b.get("/api/vouchers"))) == []
    assert (await ok(await b.get("/api/feedback"))) == []
    assert (await ok(await b.get("/api/messages"))) == []
    assert (await ok(await b.get("/api/pos/imports"))) == []
    assert (await ok(await b.get("/api/pos/sources"))) == []
    assert (await ok(await b.get("/api/inventory/ingredients"))) == []
    assert (await ok(await b.get("/api/inventory/movements", params={"ingredient_id": ing}))) == []
    assert all(x["ingredient_id"] != ing for x in await ok(await b.get("/api/inventory/reorder")))
    assert ids["media"] not in str(await ok(await b.get("/api/media")))
    assert ids["post"] not in str(await ok(await b.get("/api/content")))
    assert ids["review"] not in str(await ok(await b.get("/api/reviews")))
    assert ids["event"] not in str(await ok(await b.get("/api/calendar", params={"start": "2026-11-01", "days": 30})))
    assert (await ok(await b.get("/api/ads/spend"))) == []
    assert ids["notification"] not in str(await ok(await b.get("/api/notifications")))
    assert ids["outlet"] not in str(await ok(await b.get("/api/outlets")))
    team = await ok(await b.get("/api/team"))
    assert ids["owner"] not in str(team) and ids["invitation"] not in str(team)
    assert ids["action"] not in str(await ok(await b.get("/api/today")))
    assert (await ok(await b.get("/api/tags"))) == []

    # A's objects are untouched
    assert (await ok(await a.get(f"/api/customers/{c}")))["full_name"] == "Tenant A Diner"
    assert (await ok(await a.get(f"/api/campaigns/{cam}")))["status"] == "draft"
    assert (await a.get(f"/api/menu/items/{it}/recipe")).status_code == 200
    assert any(x["id"] == ids["source"] for x in await ok(await a.get("/api/pos/sources")))
    assert len(await ok(await a.get("/api/ads/spend"))) == 1
    assert (await ok(await a.get(f"/api/counter/vouchers/{ids['voucher_code']}")))["redeemed_at"] is None
    assert any(x["id"] == ids["invitation"] for x in (await ok(await a.get("/api/team")))["invitations"])
    assert (await ok(await a.get("/api/notifications")))["unread"] >= 1
    async with SessionLocal() as s:
        assert (await s.get(models.TodayAction, uuid.UUID(ids["action"]))).status == "pending"
        assert (await s.get(models.User, uuid.UUID(ids["owner"]))).role == "owner"


async def test_own_outlet_in_offers_and_settings_is_accepted(make_client):
    """The outlet checks added for the audit still let a business use its own outlet."""
    a = await make_client()
    await signup(a, business="TEST Tenant Own Outlet")
    outlet = (await ok(await a.get("/api/outlets")))[0]["id"]
    offer = {"title": "S$5 off", "discount_type": "amount", "discount_value": 5, "outlet_id": outlet}
    camp = await ok(await a.post("/api/campaigns", json={"kind": "winback", "overrides": {"offer": offer}}))
    assert camp["offer"]["outlet_id"] == outlet
    s = await ok(await a.put("/api/capture/settings", json={"welcome_offer": offer}))
    assert s["settings"]["welcome_offer"]["outlet_id"] == outlet
    assert (await ok(await a.put("/api/inventory/settings", json={"outlet_id": outlet})))["outlet_id"] == outlet
    r = await a.put("/api/inventory/settings", json={"outlet_id": str(uuid.uuid4())})
    assert r.status_code == 422


# --- Every route needs a login unless it is public on purpose ------------------------------------

# Public by design. Each entry is (method, path); keep the reason next to it.
PUBLIC_ROUTES = {
    ("GET", "/api/"): "service banner",
    ("GET", "/api/health"): "container health check",
    ("POST", "/api/leads"): "website demo / early-access form",
    ("POST", "/api/auth/signup"): "creating an account",
    ("POST", "/api/auth/login"): "signing in",
    ("POST", "/api/auth/logout"): "clears the cookie; works signed out",
    ("POST", "/api/auth/verify-email"): "emailed one-time token",
    ("POST", "/api/auth/forgot-password"): "signed out by definition",
    ("POST", "/api/auth/reset-password"): "emailed one-time token",
    ("GET", "/api/auth/invitations/{token}"): "invitation link token",
    ("POST", "/api/auth/accept-invitation"): "invitation link token",
    ("GET", "/api/public/{slug}"): "QR sign-up page for diners",
    ("POST", "/api/public/{slug}/join"): "QR sign-up",
    ("POST", "/api/public/{slug}/stamp"): "stamp card",
    ("POST", "/api/public/{slug}/claim"): "receipt claim",
    ("POST", "/api/public/{slug}/feedback"): "diner feedback",
    ("GET", "/api/public/voucher/{token}"): "voucher link (unguessable token)",
    ("POST", "/api/public/unsubscribe"): "signed unsubscribe token",
    ("GET", "/api/public/{slug}/wifi"): "WiFi captive portal",
    ("POST", "/api/public/{slug}/wifi/start"): "WiFi captive portal",
    ("POST", "/api/public/{slug}/wifi/verify"): "WiFi captive portal",
    ("GET", "/api/webhooks/whatsapp"): "Meta webhook verification (verify token)",
    ("POST", "/api/webhooks/whatsapp"): "Meta webhook (app-secret signature)",
    ("POST", "/api/webhooks/inbound-email"): "emailed POS reports (X-Inbound-Secret)",
    ("POST", "/api/internal/jobs/run"): "scheduler (X-Jobs-Token)",
    ("GET", "/api/media/f/{token}.jpg"): "unguessable photo link Instagram fetches",
}

# A route is signed in if any of its dependencies (at any depth) is one of these
AUTH_DEPENDENCIES = {auth.signed_in_user, auth.current_user}


def _dependency_calls(route: APIRoute) -> set:
    calls, stack = set(), list(route.dependant.dependencies)
    while stack:
        d = stack.pop()
        calls.add(d.call)
        stack.extend(d.dependencies)
    return calls


def test_every_non_public_route_requires_login():
    from server import app
    seen, missing = set(), []
    for ctx in iter_route_contexts(app.routes):
        route = ctx.original_route
        if not isinstance(route, APIRoute):
            continue
        for method in ctx.methods - {"HEAD", "OPTIONS"}:
            key = (method, ctx.path)
            seen.add(key)
            if key not in PUBLIC_ROUTES and not (_dependency_calls(route) & AUTH_DEPENDENCIES):
                missing.append(f"{method} {ctx.path}")
    assert not missing, f"Routes without a login dependency (add one, or list them in PUBLIC_ROUTES with a reason): {missing}"
    stale = set(PUBLIC_ROUTES) - seen
    assert not stale, f"PUBLIC_ROUTES lists routes that no longer exist: {stale}"
    assert len(seen) > 100  # the walk really found the app's routes


async def test_signed_out_requests_are_refused(make_client):
    """Spot check the other direction: an authenticated route answers 401 when signed out."""
    anon = await make_client()
    for path in ("/api/customers", "/api/campaigns", "/api/pos/imports", "/api/media", "/api/team", "/api/today"):
        assert (await anon.get(path)).status_code == 401, path
