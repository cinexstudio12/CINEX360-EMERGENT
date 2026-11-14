"""Unit tests for the WiFi portal: settings, codes and the UniFi / Omada / generic connectors (HTTP faked)."""
import uuid
from types import SimpleNamespace

import pytest

import wifi


def cfg(**over):
    return wifi._merge(wifi.DEFAULTS, over)


def test_settings_merge_and_passwords_hidden():
    b = SimpleNamespace(settings={"wifi": {"enabled": True, "brand": "unifi", "unifi": {"password": "s3cret", "username": "admin"}}})
    c = wifi.wifi_settings(b)
    assert c["enabled"] and c["unifi"]["site"] == "default" and c["session_minutes"] == 240
    shown = wifi.public_settings(c)
    assert "password" not in shown["unifi"] and shown["unifi"]["password_set"] is True
    assert shown["omada"]["password_set"] is False
    assert c["unifi"]["password"] == "s3cret"  # original untouched


def test_codes_are_bound_to_the_login():
    a, b = uuid.uuid4(), uuid.uuid4()
    assert wifi.hash_code(a, "123456") == wifi.hash_code(a, "123456")
    assert wifi.hash_code(a, "123456") != wifi.hash_code(b, "123456")


def test_generic_grant_url():
    c = cfg(generic={"grant_url": "http://{gateway}/opennds_auth/?tok={token}&redir={redirect_url}&t={minutes}"})
    url = wifi.generic_redirect(c, {"gateway": "192.168.1.1:2050", "token": "ab c", "redirect_url": "http://x.com/?a=1"}, 60)
    assert url == "http://192.168.1.1%3A2050/opennds_auth/?tok=ab%20c&redir=http%3A%2F%2Fx.com%2F%3Fa%3D1&t=60"
    assert wifi.generic_redirect(cfg(), {}, 60) is None


class FakeHttp:
    """Records requests and replies with queued (status, json, headers)."""
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, *a, **kw):
        self.kwargs = kw
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None, headers=None):
        self.calls.append({"url": url, "json": json, "headers": headers or {}})
        status, body, hdrs = self.replies.pop(0)
        return SimpleNamespace(status_code=status, json=lambda: body, headers=hdrs)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_unifi_os_authorize(monkeypatch):
    http = FakeHttp([(200, {}, {"x-csrf-token": "csrf1"}), (200, {"meta": {"rc": "ok"}}, {})])
    monkeypatch.setattr(wifi.httpx, "AsyncClient", http)
    c = cfg(brand="unifi", unifi={"controller_url": "https://10.0.0.2", "username": "u", "password": "p", "site": "shop1"})
    r = await wifi.authorize(c, {"mac": "AA:BB:CC:DD:EE:FF", "ap": "11:22:33:44:55:66"})
    assert r == {"authorized": True, "redirect": None, "error": None}
    assert http.calls[0]["url"] == "https://10.0.0.2/api/auth/login"
    assert http.calls[1]["url"] == "https://10.0.0.2/proxy/network/api/s/shop1/cmd/stamgr"
    assert http.calls[1]["json"] == {"cmd": "authorize-guest", "mac": "aa:bb:cc:dd:ee:ff", "minutes": 240, "ap_mac": "11:22:33:44:55:66"}
    assert http.calls[1]["headers"] == {"X-CSRF-Token": "csrf1"}
    assert http.kwargs["verify"] is False


@pytest.mark.anyio
async def test_unifi_failures_are_reported_not_raised(monkeypatch):
    monkeypatch.setattr(wifi.httpx, "AsyncClient", FakeHttp([(401, {}, {})]))
    c = cfg(brand="unifi", unifi={"controller_url": "https://x", "username": "u", "password": "bad", "unifi_os": False})
    r = await wifi.authorize(c, {"mac": "aa:bb:cc:dd:ee:ff"})
    assert r["authorized"] is False and "login failed" in r["error"]
    r = await wifi.authorize(cfg(brand="unifi"), {"mac": "aa"})
    assert r["authorized"] is False and "missing" in r["error"]


@pytest.mark.anyio
async def test_omada_authorize(monkeypatch):
    http = FakeHttp([(200, {"errorCode": 0, "result": {"token": "tok9"}}, {}), (200, {"errorCode": 0}, {})])
    monkeypatch.setattr(wifi.httpx, "AsyncClient", http)
    c = cfg(brand="omada", session_minutes=60, omada={"controller_url": "https://omada:8043", "omadac_id": "abc123",
                                                       "username": "op", "password": "pw", "site": "Default"})
    r = await wifi.authorize(c, {"mac": "AA-BB", "ap": "CC-DD", "ssid": "Kopi Guest", "radio_id": "1"})
    assert r["authorized"] is True
    assert http.calls[0]["url"] == "https://omada:8043/abc123/api/v2/hotspot/login"
    assert http.calls[1]["url"] == "https://omada:8043/abc123/api/v2/hotspot/extPortal/auth"
    assert http.calls[1]["headers"] == {"Csrf-Token": "tok9"}
    assert http.calls[1]["json"] == {"clientMac": "AA-BB", "apMac": "CC-DD", "ssidName": "Kopi Guest", "radioId": 1,
                                     "site": "Default", "time": 3_600_000_000, "authType": 4}


@pytest.mark.anyio
async def test_generic_without_grant_url_is_not_authorized():
    r = await wifi.authorize(cfg(), {})
    assert r == {"authorized": False, "redirect": None, "error": "No grant URL set"}


def test_start_needs_terms_and_contact():
    with pytest.raises(ValueError, match="accept the WiFi terms"):
        wifi.StartIn.model_validate({"phone": "91234567", "accept_terms": False})
    with pytest.raises(ValueError, match="mobile number or email"):
        wifi.StartIn.model_validate({"accept_terms": True})
    s = wifi.StartIn.model_validate({"phone": "9123 4567", "accept_terms": True, "device": {"mac": "aa"}})
    assert s.phone == "+6591234567" and s.consents == []
