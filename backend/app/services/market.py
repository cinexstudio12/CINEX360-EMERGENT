"""Resolve an outlet's market from stored configuration.

No currency, time zone, festival or rate is chosen in this file. Callers
pass the reference lists (loaded from JSON) and the outlet's saved config.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, available_timezones

COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
DATE_ORDERS = {"DMY", "MDY", "YMD"}

CONFIG_FIELDS = (
    "preset_id",
    "country",
    "currency",
    "timezone",
    "language",
    "tone",
    "date_order",
    "festival_set_id",
    "pos_connector",
    "whatsapp_rate_market",
)


class MarketConfigError(ValueError):
    """The outlet config does not match the reference data."""


def config_from_preset(preset: dict) -> dict:
    """Copy a preset onto the shape stored for an outlet."""
    return {
        "preset_id": preset["id"],
        "country": preset["country"],
        "currency": preset["currency"],
        "timezone": preset["timezone"],
        "language": preset["language"],
        "tone": preset["tone"],
        "date_order": preset.get("date_order"),
        "festival_set_id": preset["festival_set_id"],
        "pos_connector": preset["pos_connector"],
        "whatsapp_rate_market": preset["whatsapp_rate_market"],
    }


def empty_config() -> dict:
    """A new outlet has no market until the owner picks one."""
    return {field: None for field in CONFIG_FIELDS} | {"pos_connector": "csv"}


def connector_matches(connector: dict, country: str | None) -> bool:
    markets = connector.get("markets") or []
    if "*" in markets:
        return True
    if not country:
        return False
    return country in markets


def connectors_for_country(connectors: list[dict], country: str | None) -> list[dict]:
    return [item for item in connectors if connector_matches(item, country)]


def active_rate(cards: list[dict], market: str | None, category: str, on_date: date) -> dict | None:
    """Latest rate card for this market and category that has already started.

    Returns None when the market has no card. Callers must show that gap.
    They must not substitute a number from another market.
    """
    if not market:
        return None
    chosen: tuple[date, dict] | None = None
    for card in cards:
        if card.get("market") != market or card.get("category") != category:
            continue
        effective = date.fromisoformat(card["effective_from"])
        if effective <= on_date and (chosen is None or effective > chosen[0]):
            chosen = (effective, card)
    return None if chosen is None else chosen[1]


def festival_set(sets: list[dict], set_id: str | None) -> dict | None:
    if not set_id:
        return None
    for item in sets:
        if item["id"] == set_id:
            events = sorted(item.get("events") or [], key=lambda event: event.get("date") or "")
            return {
                "id": item["id"],
                "label": item.get("label") or item["id"],
                "market": item.get("market"),
                "events": events,
            }
    return None


def as_of_date(now_utc: datetime, timezone_name: str | None) -> tuple[date, str]:
    if timezone_name:
        local = now_utc.astimezone(ZoneInfo(timezone_name))
        return local.date(), "outlet_timezone"
    return now_utc.date(), "utc_because_timezone_unset"


def summarize(config: dict, *, connectors: list[dict], cards: list[dict], sets: list[dict], on_date: date, date_basis: str) -> dict:
    """Everything the UI needs to show for one saved (or previewed) config."""
    rate = active_rate(cards, config.get("whatsapp_rate_market"), "marketing", on_date)
    festivals = festival_set(sets, config.get("festival_set_id"))
    options = connectors_for_country(connectors, config.get("country"))
    rate_view = None
    if rate:
        rate_view = {
            "id": rate["id"],
            "category": rate["category"],
            "rate": rate["rate"],
            "currency": rate["currency"],
            "effective_from": rate["effective_from"],
            "market": rate["market"],
        }
    return {
        "country": config.get("country"),
        "currency": config.get("currency"),
        "timezone": config.get("timezone"),
        "language": config.get("language"),
        "tone": config.get("tone"),
        "date_order": config.get("date_order"),
        "festival_set": festivals,
        "pos_options": [
            {"id": item["id"], "label": item["label"], "status": item["status"], "notes": item.get("notes", "")}
            for item in options
        ],
        "pos_connector": config.get("pos_connector"),
        "whatsapp_rate_market": config.get("whatsapp_rate_market"),
        "marketing_rate": rate_view,
        "rate_on": on_date.isoformat(),
        "rate_date_basis": date_basis,
    }


def validate_config(config: dict, *, connectors: list[dict], sets: list[dict]) -> None:
    """Raise MarketConfigError when a custom config does not hang together."""
    country = config.get("country")
    currency = config.get("currency")
    timezone_name = config.get("timezone")
    date_order = config.get("date_order")
    festival_id = config.get("festival_set_id")
    connector_id = config.get("pos_connector")
    rate_market = config.get("whatsapp_rate_market")

    if country and not COUNTRY_RE.match(country):
        raise MarketConfigError("Country must be a 2-letter code such as the ones on the presets.")
    if currency and not CURRENCY_RE.match(currency):
        raise MarketConfigError("Currency must be a 3-letter code.")
    if timezone_name and timezone_name not in available_timezones():
        raise MarketConfigError("Time zone is not a recognised IANA name.")
    if date_order and date_order not in DATE_ORDERS:
        raise MarketConfigError("Date order must be DMY, MDY or YMD.")
    if festival_id and festival_set(sets, festival_id) is None:
        raise MarketConfigError("Festival set was not found. Add it to festival_sets.json first.")
    if rate_market and not re.fullmatch(r"[A-Za-z0-9_-]{2,16}", rate_market):
        raise MarketConfigError("WhatsApp rate market id should be a short code, matching a rate card.")
    if connector_id:
        connector = next((item for item in connectors if item["id"] == connector_id), None)
        if connector is None:
            raise MarketConfigError("POS connector was not found. Add it to pos_connectors.json first.")
        if not connector_matches(connector, country):
            raise MarketConfigError(
                "That POS connector is not listed for this country. "
                "Add the country in pos_connectors.json, or pick another connector."
            )


def public_config(config: dict) -> dict:
    return {field: config.get(field) for field in CONFIG_FIELDS}
