"""Load the JSON files that hold market configuration.

These files are the source of truth for presets, festivals, WhatsApp rate
cards, POS connector choices, column synonyms and onboarding copy. Edit the
JSON. Do not copy the values into Python or JavaScript.

Files are read on each call so a data edit is picked up without a restart.
They are tiny. Pilot traffic does not need a cache.
"""

from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"


def _load(name: str) -> dict | list:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def market_file() -> dict:
    return _load("market_presets.json")


def festival_file() -> dict:
    return _load("festival_sets.json")


def rate_card_file() -> dict:
    return _load("rate_cards.json")


def pos_file() -> dict:
    return _load("pos_connectors.json")


def synonym_file() -> dict:
    return _load("column_synonyms.json")


def onboarding_file() -> dict:
    return _load("onboarding_options.json")


def guardrail_file() -> dict:
    return _load("guardrail_policy.json")


def presets() -> list[dict]:
    return list(market_file()["presets"])


def preset_by_id(preset_id: str) -> dict | None:
    for preset in presets():
        if preset["id"] == preset_id:
            return preset
    return None


def festival_sets() -> list[dict]:
    return list(festival_file()["sets"])


def rate_cards() -> list[dict]:
    return list(rate_card_file()["cards"])


def pos_connectors() -> list[dict]:
    return list(pos_file()["connectors"])


def column_synonyms() -> dict:
    raw = synonym_file()["fields"]
    return {field: [item.lower() for item in words] for field, words in raw.items()}
