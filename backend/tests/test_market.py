"""Market configuration is data, not a code branch."""

from datetime import date, datetime, timezone
from pathlib import Path

from app import reference
from app.services.market import (
    active_rate,
    as_of_date,
    config_from_preset,
    connectors_for_country,
    summarize,
)

ROOT = Path(__file__).resolve().parents[1]


def test_seed_presets_differ_in_the_four_market_fields():
    presets = {item["id"]: item for item in reference.presets()}
    india = config_from_preset(presets["IN"])
    singapore = config_from_preset(presets["SG"])
    for field in ("currency", "timezone", "festival_set_id", "whatsapp_rate_market"):
        assert india[field] != singapore[field]
    assert india["currency"] == "INR"
    assert singapore["currency"] == "SGD"
    assert india["timezone"] == "Asia/Kolkata"
    assert singapore["timezone"] == "Asia/Singapore"


def test_a_new_preset_needs_no_code_change():
    """A third market is just a dict in the same shape as the JSON presets."""
    preset = {
        "id": "AE",
        "country": "AE",
        "currency": "AED",
        "timezone": "Asia/Dubai",
        "language": "en",
        "tone": "warm",
        "date_order": "DMY",
        "festival_set_id": None,
        "pos_connector": "csv",
        "whatsapp_rate_market": "AE",
    }
    config = config_from_preset(preset)
    connectors = [
        {"id": "csv", "label": "CSV upload", "markets": ["*"], "status": "available", "notes": ""},
        {"id": "petpooja", "label": "Petpooja", "markets": ["IN"], "status": "stub", "notes": ""},
    ]
    cards = [
        {
            "id": "wa-ae",
            "market": "AE",
            "category": "marketing",
            "rate": "0.0500",
            "currency": "USD",
            "effective_from": "2026-01-01",
        }
    ]
    summary = summarize(
        config,
        connectors=connectors,
        cards=cards,
        sets=[],
        on_date=date(2026, 10, 28),
        date_basis="outlet_timezone",
    )
    assert summary["currency"] == "AED"
    assert summary["timezone"] == "Asia/Dubai"
    assert [item["id"] for item in summary["pos_options"]] == ["csv"]
    assert summary["marketing_rate"]["rate"] == "0.0500"
    assert summary["marketing_rate"]["currency"] == "USD"


def test_active_rate_uses_effective_date_and_does_not_cross_markets():
    cards = [
        {"id": "old", "market": "IN", "category": "marketing", "rate": "1.0000", "currency": "INR", "effective_from": "2026-01-01"},
        {"id": "new", "market": "IN", "category": "marketing", "rate": "0.8631", "currency": "INR", "effective_from": "2026-10-01"},
        {"id": "future", "market": "IN", "category": "marketing", "rate": "9.9999", "currency": "INR", "effective_from": "2026-12-01"},
        {"id": "sg", "market": "SG", "category": "marketing", "rate": "0.0732", "currency": "USD", "effective_from": "2026-10-01"},
    ]
    assert active_rate(cards, "IN", "marketing", date(2026, 9, 30))["id"] == "old"
    assert active_rate(cards, "IN", "marketing", date(2026, 10, 1))["rate"] == "0.8631"
    assert active_rate(cards, "IN", "marketing", date(2026, 10, 28))["id"] == "new"
    assert active_rate(cards, "SG", "marketing", date(2026, 10, 28))["currency"] == "USD"
    assert active_rate(cards, None, "marketing", date(2026, 10, 28)) is None
    assert active_rate(cards, "AE", "marketing", date(2026, 10, 28)) is None


def test_pos_options_follow_the_connector_table():
    connectors = reference.pos_connectors()
    india = {item["id"] for item in connectors_for_country(connectors, "IN")}
    singapore = {item["id"] for item in connectors_for_country(connectors, "SG")}
    unset = {item["id"] for item in connectors_for_country(connectors, None)}
    assert india == {"csv", "petpooja", "restroworks"}
    assert singapore == {"csv", "eats365"}
    assert unset == {"csv"}


def test_seeded_festivals_and_rates_match_the_published_lists():
    sets = {item["id"]: item for item in reference.festival_sets()}
    india_names = {event["name"] for event in sets["IN-national"]["events"]}
    singapore_names = {event["name"] for event in sets["SG-national"]["events"]}
    assert "Diwali" in india_names
    assert "National Day" in singapore_names
    assert "Deepavali" in singapore_names
    assert "Diwali" not in singapore_names
    on = date(2026, 10, 28)
    india = active_rate(reference.rate_cards(), "IN", "marketing", on)
    singapore = active_rate(reference.rate_cards(), "SG", "marketing", on)
    assert india["rate"] == "0.8631" and india["currency"] == "INR"
    assert singapore["rate"] == "0.0732" and singapore["currency"] == "USD"


def test_local_date_follows_the_outlet_zone_not_a_fixed_one():
    # 2026-10-28 20:30 UTC is already the next morning in Kolkata.
    now = datetime(2026, 10, 28, 20, 30, tzinfo=timezone.utc)
    local, basis = as_of_date(now, "Asia/Kolkata")
    assert local.isoformat() == "2026-10-29"
    assert basis == "outlet_timezone"
    utc_date, utc_basis = as_of_date(now, None)
    assert utc_date.isoformat() == "2026-10-28"
    assert utc_basis == "utc_because_timezone_unset"


def test_resolver_source_has_no_market_constants():
    source = (ROOT / "app" / "services" / "market.py").read_text(encoding="utf-8")
    for forbidden in ("Asia/Kolkata", "Asia/Singapore", "0.8631", "0.0732", "Petpooja", "Eats365", "INR", "SGD"):
        assert forbidden not in source
