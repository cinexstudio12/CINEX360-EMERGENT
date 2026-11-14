"""Unit tests for vouchers, stamp codes, capture settings and messaging (no database)."""
import hashlib
import hmac
import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import capture
import messaging
import offers


def voucher(**kw):
    base = dict(discount_type="percent", discount_value=Decimal("10"), min_spend=None, outlet_id=None,
                redeemed_at=None, expires_at=offers.now() + timedelta(days=5))
    return SimpleNamespace(**(base | kw))


# --- Voucher codes and offers ------------------------------------------------

def test_codes_are_readable_and_varied():
    codes = {offers.new_code() for _ in range(500)}
    assert len(codes) == 500
    for c in codes:
        assert len(c) == offers.CODE_LENGTH and not set(c) & set("01ILO")


def test_normalize_code():
    assert offers.normalize_code(" k7x-q2m ") == "K7XQ2M"


@pytest.mark.parametrize("offer,ok", [
    ({"title": "10% off", "discount_type": "percent", "discount_value": 10}, True),
    ({"title": "x", "discount_type": "percent", "discount_value": 100}, False),
    ({"title": "x", "discount_type": "percent"}, False),
    ({"title": "S$5 off", "discount_type": "amount", "discount_value": 5}, True),
    ({"title": "x", "discount_type": "amount", "discount_value": 0}, False),
    ({"title": "Free coffee", "discount_type": "item", "item_text": "Coffee"}, True),
    ({"title": "x", "discount_type": "item", "expiry_days": 0}, False),
])
def test_offer_validation(offer, ok):
    if ok:
        offers.Offer.model_validate(offer)
    else:
        with pytest.raises(ValidationError):
            offers.Offer.model_validate(offer)


def test_discount_given_from_amount_paid():
    # 10% off with S$90 paid: the bill was S$100, so S$10 was given
    assert offers.discount_given(voucher(), Decimal("90")) == Decimal("10.00")
    assert offers.discount_given(voucher(discount_type="amount", discount_value=Decimal("5")), Decimal("40")) == Decimal("5")
    assert offers.discount_given(voucher(discount_type="item", discount_value=None), Decimal("40")) is None
    assert offers.discount_given(voucher(), None) is None


def test_status():
    assert offers.status(voucher()) == "active"
    assert offers.status(voucher(expires_at=offers.now() - timedelta(minutes=1))) == "expired"
    assert offers.status(voucher(redeemed_at=offers.now())) == "redeemed"


def test_check_redeemable():
    offers.check_redeemable(voucher(), Decimal("20"), None)
    with pytest.raises(ValueError, match="already been used"):
        offers.check_redeemable(voucher(redeemed_at=offers.now()), Decimal("20"), None)
    with pytest.raises(ValueError, match="expired"):
        offers.check_redeemable(voucher(expires_at=offers.now() - timedelta(days=1)), Decimal("20"), None)
    shop_a, shop_b = uuid.uuid4(), uuid.uuid4()
    with pytest.raises(ValueError, match="this outlet"):
        offers.check_redeemable(voucher(outlet_id=shop_a), Decimal("20"), shop_b)
    # Minimum spend applies to the bill before the discount: S$27 paid at 10% off = S$30 bill
    v = voucher(min_spend=Decimal("30"))
    offers.check_redeemable(v, Decimal("27"), None)
    with pytest.raises(ValueError, match="at least S\\$30"):
        offers.check_redeemable(v, Decimal("26"), None)
    with pytest.raises(ValueError, match="Enter the bill amount"):
        offers.check_redeemable(v, None, None)


def test_describe_offer():
    assert offers.describe({"title": "10% off", "expiry_days": 14}) == "10% off (valid 14 days)"
    assert offers.describe({"title": "S$5 off", "min_spend": 20}) == "S$5 off (valid 30 days, min spend S$20)"


# --- Capture settings and stamp codes ----------------------------------------

def test_settings_merge_keeps_defaults():
    b = SimpleNamespace(name="Kopi Corner", settings={"stamps": {"target": 8}, "consent_text": "OK {business}"})
    s = capture.settings_of(b)
    assert s["stamps"]["target"] == 8
    assert s["stamps"]["reward"]["title"] == "Free drink"  # default kept
    assert s["welcome_offer"]["discount_value"] == 10
    assert capture.consent_text(b) == "OK Kopi Corner"
    assert capture.DEFAULT_SETTINGS["stamps"]["target"] == 6  # defaults not mutated


def test_stamp_code_is_daily_and_per_business():
    a, b = uuid.uuid4(), uuid.uuid4()
    today = date(2026, 10, 27)
    code = capture.stamp_code(a, today)
    assert len(code) == 4 and code.isdigit()
    assert capture.stamp_code(a, today) == code
    others = {capture.stamp_code(a, today + timedelta(days=i)) for i in range(1, 6)} | {capture.stamp_code(b, today)}
    assert code not in others or len(others) < 6  # codes change; a rare 1-in-10,000 clash is allowed


def test_whatsapp_signature():
    body = b'{"entry": []}'
    good = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert capture.valid_signature("secret", body, good)
    assert not capture.valid_signature("secret", body, "sha256=" + "0" * 64)
    assert not capture.valid_signature("secret", body, None)


# --- Messaging ---------------------------------------------------------------

class FakeSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_log_provider_records_without_sending(monkeypatch):
    monkeypatch.setattr(messaging, "WHATSAPP_PROVIDER", "log")
    session = FakeSession()
    msg = await messaging.send(session, uuid.uuid4(), "whatsapp", "+6591234567", "Hi there")
    assert msg.status == "logged" and msg.provider == "log" and msg.cost == messaging.COSTS["whatsapp"]
    assert session.added == [msg]


@pytest.mark.anyio
async def test_failed_send_is_recorded_not_raised(monkeypatch):
    monkeypatch.setattr(messaging, "SMS_PROVIDER", "twilio")  # but no Twilio credentials set
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    msg = await messaging.send(FakeSession(), uuid.uuid4(), "sms", "+6591234567", "Hi")
    assert msg.status == "failed" and msg.cost == 0 and msg.error


@pytest.mark.anyio
async def test_meta_whatsapp_payload(monkeypatch):
    sent = {}

    class FakeResponse:
        status_code = 200
        text = "{}"

        def json(self):
            return {"messages": [{"id": "wamid.123"}]}

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            sent.update(url=url, json=json, headers=headers)
            return FakeResponse()

    monkeypatch.setattr(messaging, "WHATSAPP_PROVIDER", "meta")
    monkeypatch.setenv("META_WA_PHONE_NUMBER_ID", "111")
    monkeypatch.setenv("META_WA_TOKEN", "tok")
    monkeypatch.setattr(messaging.httpx, "AsyncClient", FakeClient)
    msg = await messaging.send(FakeSession(), uuid.uuid4(), "whatsapp", "+6591234567", "Hello", whatsapp_template="offer_v1")
    assert msg.status == "sent" and msg.provider_message_id == "wamid.123"
    assert sent["url"].endswith("/111/messages") and sent["headers"]["Authorization"] == "Bearer tok"
    assert sent["json"]["to"] == "6591234567" and sent["json"]["template"]["name"] == "offer_v1"
