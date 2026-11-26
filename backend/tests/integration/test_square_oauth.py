"""Integration tests: Connect with Square (OAuth). Square's HTTP API is faked; nothing leaves the machine."""
import uuid
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select

import models
import pos_sources
import square_oauth
from db import SessionLocal
from .conftest import signup

pytestmark = pytest.mark.anyio
SANDBOX = "https://connect.squareupsandbox.com"


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data or {}

    def json(self):
        return self._data


class FakeSquare:
    """Stands in for httpx.AsyncClient. `routes` maps "METHOD /path" to a response, or a function of the request."""

    def __init__(self):
        self.calls, self.routes = [], {}
        self.tokens = iter(f"ACCESS-{i}" for i in range(1, 100))

    def __call__(self, *a, **kw):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def _answer(self, method, url, **kw):
        path = url.split("squareupsandbox.com", 1)[-1].split("squareup.com", 1)[-1]
        call = {"method": method, "url": url, "path": path, **kw}
        self.calls.append(call)
        r = self.routes.get(f"{method} {path}", Resp(404))
        return r(call) if callable(r) else r

    async def get(self, url, params=None, headers=None):
        return self._answer("GET", url, params=dict(params or {}), headers=headers)

    async def post(self, url, json=None, headers=None):
        return self._answer("POST", url, json=json, headers=headers)

    def token_ok(self, days=30):
        def grant(call):
            return Resp(200, {"access_token": next(self.tokens), "token_type": "bearer", "merchant_id": "MERCH1",
                              "refresh_token": "REFRESH-1", "expires_at": iso(datetime.now(timezone.utc) + timedelta(days=days))})
        self.routes["POST /oauth2/token"] = grant

    def paths(self, method=None):
        return [c["path"] for c in self.calls if method is None or c["method"] == method]


@pytest.fixture
def square(monkeypatch):
    monkeypatch.setenv("SQUARE_APP_ID", "sandbox-sq0idb-test")
    monkeypatch.setenv("SQUARE_APP_SECRET", "sandbox-sq0csb-secret")
    monkeypatch.setenv("SQUARE_ENVIRONMENT", "sandbox")
    monkeypatch.setenv("APP_URL", "https://app.test")
    fake = FakeSquare()
    fake.token_ok()
    fake.routes["GET /v2/merchants/me"] = Resp(200, {"merchant": {"id": "MERCH1", "business_name": "Kopi Corner"}})
    fake.routes["GET /v2/locations"] = Resp(200, {"locations": [{"id": "L1", "name": "Tanjong Pagar", "status": "ACTIVE"},
                                                                {"id": "L2", "name": "Closed", "status": "INACTIVE"}]})
    fake.routes["POST /oauth2/revoke"] = Resp(200, {"success": True})
    fake.routes["GET /v2/payments"] = Resp(200, {"payments": []})
    # Only the app's Square calls are faked (the test client is an httpx.AsyncClient too)
    fake_httpx = SimpleNamespace(AsyncClient=fake, HTTPError=httpx.HTTPError)
    monkeypatch.setattr(pos_sources, "httpx", fake_httpx)
    monkeypatch.setattr(square_oauth, "httpx", fake_httpx)
    return fake


async def owner_client(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Square OAuth")
    return owner


async def start(owner):
    r = await owner.get("/api/pos/square/connect")
    assert r.status_code == 200, r.text
    return parse_qs(urlparse(r.json()["url"]).query)["state"][0]


async def connect(owner, square):
    state = await start(owner)
    r = await owner.get("/api/pos/square/callback", params={"code": "sq0cgb-code", "response_type": "code", "state": state})
    assert r.status_code == 303 and r.headers["location"] == "https://app.test/?m=pos&t=auto&square=connected"
    return (await owner.get("/api/pos/sources")).json()[0]


async def stored(source_id):
    async with SessionLocal() as session:
        return (await session.get(models.PosSource, uuid.UUID(source_id))).config


async def set_expiry(source_id, when):
    async with SessionLocal() as session:
        s = await session.get(models.PosSource, uuid.UUID(source_id))
        s.config = {**s.config, "expires_at": iso(when)}
        await session.commit()


async def test_not_set_up_keeps_the_pasted_token_route(make_client, monkeypatch):
    monkeypatch.delenv("SQUARE_APP_ID", raising=False)
    monkeypatch.delenv("SQUARE_APP_SECRET", raising=False)
    owner = await owner_client(make_client)
    assert (await owner.get("/api/pos/square/status")).json()["configured"] is False
    r = await owner.get("/api/pos/square/connect")
    assert r.status_code == 409 and "isn't set up yet" in r.json()["detail"]
    r = await owner.post("/api/pos/sources", json={"kind": "square", "name": "Square", "square": {"access_token": "EAAA-x"}})
    assert r.status_code == 201 and r.json()["config"]["access_token_set"] is True


async def test_connect_url_and_state(make_client, square):
    owner = await owner_client(make_client)
    assert (await owner.get("/api/pos/square/status")).json() == {"configured": True, "environment": "sandbox"}
    url = (await owner.get("/api/pos/square/connect")).json()["url"]
    u = urlparse(url)
    q = parse_qs(u.query)
    assert f"{u.scheme}://{u.netloc}{u.path}" == f"{SANDBOX}/oauth2/authorize"
    assert q["client_id"] == ["sandbox-sq0idb-test"] and q["session"] == ["false"]
    assert q["scope"] == ["PAYMENTS_READ MERCHANT_PROFILE_READ"]
    assert "secret" not in url
    # Staff can't start a connection; nor can someone signed out
    assert (await (await make_client()).get("/api/pos/square/connect")).status_code == 401


async def test_callback_connects_and_stores_tokens_encrypted(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    exchange = next(c for c in square.calls if c["path"] == "/oauth2/token")
    assert exchange["url"] == f"{SANDBOX}/oauth2/token"
    assert exchange["json"] == {"client_id": "sandbox-sq0idb-test", "client_secret": "sandbox-sq0csb-secret",
                                "grant_type": "authorization_code", "code": "sq0cgb-code"}
    assert s["kind"] == "square" and s["enabled"] is True
    cfg = s["config"]
    assert cfg["oauth"] is True and cfg["merchant_id"] == "MERCH1" and cfg["merchant_name"] == "Kopi Corner"
    assert cfg["access_token_set"] is True and cfg["refresh_token_set"] is True and cfg["environment"] == "sandbox"
    listed = str((await owner.get("/api/pos/sources")).json()) + str((await owner.get("/api/integrations/status")).json())
    assert "ACCESS-1" not in listed and "REFRESH-1" not in listed
    raw = await stored(s["id"])
    assert raw["access_token"].startswith("enc:v1:") and "ACCESS-1" not in raw["access_token"]
    assert raw["refresh_token"].startswith("enc:v1:") and "REFRESH-1" not in raw["refresh_token"]

    # Running it uses the new token
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "no_new"
    pay = [c for c in square.calls if c["path"] == "/v2/payments"][-1]
    assert pay["headers"]["Authorization"] == "Bearer ACCESS-1"

    # Locations to pick from; choosing one keeps the connection
    locs = (await owner.get(f"/api/pos/sources/{s['id']}/square/locations")).json()
    assert locs == [{"id": "L1", "name": "Tanjong Pagar"}]
    r = await owner.put(f"/api/pos/sources/{s['id']}", json={"kind": "square", "name": "Square", "square": {"location_id": "L1", "environment": "production"}})
    assert r.status_code == 200 and r.json()["config"]["location_id"] == "L1" and r.json()["config"]["oauth"] is True
    assert r.json()["config"]["environment"] == "sandbox" and r.json()["config"]["refresh_token_set"] is True

    # Connecting the same Square account again updates the same source
    s2 = await connect(owner, square)
    assert s2["id"] == s["id"] and len((await owner.get("/api/pos/sources")).json()) == 1
    assert s2["config"]["location_id"] == "L1"


async def test_bad_and_replayed_state(make_client, square):
    owner = await owner_client(make_client)
    back = lambda r: parse_qs(urlparse(r.headers["location"]).query)["square"][0]  # noqa: E731
    cb = lambda state: owner.get("/api/pos/square/callback", params={"code": "c", "state": state})  # noqa: E731

    assert back(await cb("not-a-state")) == "expired"
    state = await start(owner)
    assert back(await cb(state)) == "connected"
    assert back(await cb(state)) == "expired"  # replayed
    exchanges = square.paths("POST").count("/oauth2/token")
    assert exchanges == 1

    # A newer Connect replaces the older state
    old, new = await start(owner), await start(owner)
    assert back(await cb(old)) == "expired"
    assert back(await cb(new)) == "connected"

    # Someone else's browser can't finish another person's connection
    other = await make_client()
    await signup(other)
    state = await start(owner)
    r = await other.get("/api/pos/square/callback", params={"code": "c", "state": state})
    assert back(r) == "signin"
    signed_out = await make_client()
    state = await start(owner)
    assert back(await signed_out.get("/api/pos/square/callback", params={"code": "c", "state": state})) == "signin"


async def test_state_really_expires(make_client, square, monkeypatch):
    owner = await owner_client(make_client)
    monkeypatch.setattr(square_oauth, "STATE_MINUTES", -1)  # issued already expired
    state = await start(owner)
    r = await owner.get("/api/pos/square/callback", params={"code": "c", "state": state})
    assert r.headers["location"].endswith("square=expired")
    assert "/oauth2/token" not in square.paths()


async def test_owner_presses_deny(make_client, square):
    owner = await owner_client(make_client)
    state = await start(owner)
    r = await owner.get("/api/pos/square/callback", params={"error": "access_denied", "error_description": "user_denied", "state": state})
    assert r.status_code == 303 and r.headers["location"].endswith("square=denied")
    assert "/oauth2/token" not in square.paths() and (await owner.get("/api/pos/sources")).json() == []


async def test_code_exchange_failure(make_client, square):
    owner = await owner_client(make_client)
    square.routes["POST /oauth2/token"] = Resp(400, {"errors": [{"code": "BAD_REQUEST"}]})
    state = await start(owner)
    r = await owner.get("/api/pos/square/callback", params={"code": "bad", "state": state})
    assert r.headers["location"].endswith("square=error") and (await owner.get("/api/pos/sources")).json() == []


async def test_refresh_before_expiry(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    # Fresh token: no refresh
    await owner.post(f"/api/pos/sources/{s['id']}/run")
    assert square.paths("POST").count("/oauth2/token") == 1

    # A week old (23 days left): refreshed before fetching
    await set_expiry(s["id"], datetime.now(timezone.utc) + timedelta(days=20))
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "no_new"
    refresh = [c for c in square.calls if c["path"] == "/oauth2/token"][-1]
    assert refresh["json"] == {"client_id": "sandbox-sq0idb-test", "client_secret": "sandbox-sq0csb-secret",
                               "grant_type": "refresh_token", "refresh_token": "REFRESH-1"}
    pay = [c for c in square.calls if c["path"] == "/v2/payments"][-1]
    assert pay["headers"]["Authorization"] == "Bearer ACCESS-2"
    raw = await stored(s["id"])
    assert datetime.fromisoformat(raw["expires_at"].replace("Z", "+00:00")) > datetime.now(timezone.utc) + timedelta(days=29)

    # The daily job refreshes due tokens even for a source that's turned off
    await owner.put(f"/api/pos/sources/{s['id']}", json={"kind": "square", "name": "Square", "enabled": False, "square": {}})
    await set_expiry(s["id"], datetime.now(timezone.utc) + timedelta(days=3))
    bid = (await owner.get("/api/auth/me")).json()["business"]["id"]
    async with SessionLocal() as session:
        assert await pos_sources.run_due(session, None, [bid]) == 0
    assert square.paths("POST").count("/oauth2/token") == 3
    assert "ACCESS-3" not in str(await stored(s["id"]))  # still encrypted


async def test_refresh_failure_needs_reconnecting(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    await set_expiry(s["id"], datetime.now(timezone.utc) + timedelta(days=2))
    square.routes["POST /oauth2/token"] = Resp(401, {"errors": [{"code": "UNAUTHORIZED"}]})
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "reconnect" and "Connect with Square" in r["message"]
    assert "/v2/payments" not in square.paths()
    src = (await owner.get("/api/pos/sources")).json()[0]
    assert src["last_status"] == "reconnect" and src["config"]["reconnect_needed"] is True
    notes = (await owner.get("/api/notifications")).json()
    items = notes["items"] if isinstance(notes, dict) else notes
    assert any(n["kind"] == "pos.square_reconnect" and n["link"] == {"module": "pos", "tab": "auto"} for n in items)

    # Reconnecting clears it
    square.token_ok()
    s2 = await connect(owner, square)
    assert s2["id"] == s["id"] and "reconnect_needed" not in s2["config"]


async def test_square_rejecting_a_connected_token_needs_reconnecting(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    square.routes["GET /v2/payments"] = Resp(401)
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "reconnect"
    assert (await owner.get("/api/pos/sources")).json()[0]["config"]["reconnect_needed"] is True


async def test_disconnect_revokes_and_forgets(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    other = await make_client()
    await signup(other)
    assert (await other.post(f"/api/pos/sources/{s['id']}/disconnect")).status_code == 404
    r = await owner.post(f"/api/pos/sources/{s['id']}/disconnect")
    assert r.status_code == 200 and r.json()["revoked"] is True
    revoke = next(c for c in square.calls if c["path"] == "/oauth2/revoke")
    assert revoke["url"] == f"{SANDBOX}/oauth2/revoke"
    assert revoke["headers"]["Authorization"] == "Client sandbox-sq0csb-secret"
    assert revoke["json"] == {"client_id": "sandbox-sq0idb-test", "access_token": "ACCESS-1"}
    cfg = r.json()["source"]["config"]
    assert cfg["access_token_set"] is False and "refresh_token_set" not in cfg and r.json()["source"]["enabled"] is False
    raw = await stored(s["id"])
    assert "access_token" not in raw and "refresh_token" not in raw
    # Running it now asks to connect again, without calling Square
    calls = len(square.calls)
    r = (await owner.post(f"/api/pos/sources/{s['id']}/run")).json()
    assert r["status"] == "error" and "Connect with Square" in r["message"] and len(square.calls) == calls
    # Turning it on and off still works (no token needed for a connected source)
    r = await owner.put(f"/api/pos/sources/{s['id']}", json={"kind": "square", "name": "Square", "enabled": True, "square": {}})
    assert r.status_code == 200


async def test_pasting_a_token_replaces_the_connection(make_client, square):
    owner = await owner_client(make_client)
    s = await connect(owner, square)
    r = await owner.put(f"/api/pos/sources/{s['id']}", json={"kind": "square", "name": "Square", "square": {"access_token": "EAAA-pasted", "environment": "sandbox"}})
    cfg = r.json()["config"]
    assert "oauth" not in cfg and "refresh_token_set" not in cfg and cfg["access_token_set"] is True
    async with SessionLocal() as session:
        rows = (await session.scalars(select(models.PosSource).where(models.PosSource.id == uuid.UUID(s["id"])))).all()
    assert "REFRESH" not in str(rows[0].config)
