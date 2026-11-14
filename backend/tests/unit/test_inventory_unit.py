"""Unit tests for units, dish name matching, recipe usage and reorder maths."""
import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

import inventory


def test_unit_conversion():
    assert inventory.to_base("1.2", "kg") == (Decimal("1200.0"), "g")
    assert inventory.to_base(500, "ml") == (Decimal(500), "ml")
    assert inventory.to_base(2, "L") == (Decimal(2000), "ml")
    assert inventory.to_base(3, "Pcs") == (Decimal(3), "pc")
    for bad, msg in (((1, "cups"), "Unknown unit"), (("abc", "g"), "isn't a number"), ((-1, "g"), "negative")):
        with pytest.raises(ValueError, match=msg):
            inventory.to_base(*bad)


def test_wastage_and_rounding():
    assert inventory.with_wastage(Decimal(90), 10) == Decimal(100)
    assert inventory.round_up(Decimal("2300"), Decimal("1000")) == Decimal("3000")
    assert inventory.round_up(Decimal("2.2"), None) == Decimal("3")
    assert inventory.round_up(Decimal("-5"), Decimal("1000")) == Decimal(0)


def test_dish_names_match_pos_items():
    laksa = SimpleNamespace(id=1, name="Laksa", aliases=["Laksa (L)", "LAKSA LARGE"])
    kopi = SimpleNamespace(id=2, name="Kopi-O", aliases=[])
    idx = inventory.MenuIndex([laksa, kopi])
    assert idx.match("laksa  (l)") is laksa and idx.match("LAKSA LARGE") is laksa and idx.match("kopi o") is kopi
    assert idx.match("Teh") is None
    assert idx.suggest("Laksa (S)") is laksa and idx.suggest("Chicken rice") is None


def test_usage_from_recipes():
    recipes = {"laksa": [("noodles", Decimal(120)), ("prawns", Decimal(80))], "kopi": [("milk", Decimal(30))]}
    used = inventory.usage_for({"laksa": Decimal(10), "kopi": Decimal(4), "unknown": Decimal(3)}, recipes)
    assert used == {"noodles": Decimal(1200), "prawns": Decimal(800), "milk": Decimal(120)}


def ing(**kw):
    base = dict(id=uuid.uuid4(), name="Noodles", unit="g", lead_time_days=2, reorder_point=None, pack_size=Decimal(1000),
                supplier="Ah Seng", supplier_email="orders@ahseng.example", cost_per_unit=Decimal("0.004"))
    return SimpleNamespace(**(base | kw))


CFG = {"safety_days": 2, "cover_days": 7}


def test_reorder_when_running_out_within_lead_time():
    line = inventory.reorder_line(ing(), Decimal(3000), Decimal(1000), CFG)  # 3 days left, 2+2 days needed
    assert line["reason"] == "running out" and line["days_left"] == 3.0
    assert line["suggested_quantity"] == 6000.0  # 9 days' use (9000) - 3000 in stock, in 1 kg packs
    assert line["estimated_cost"] == 24.0
    assert inventory.reorder_line(ing(), Decimal(10000), Decimal(1000), CFG) is None


def test_reorder_point_without_usage_history():
    line = inventory.reorder_line(ing(reorder_point=Decimal(2000)), Decimal(1500), None, CFG)
    assert line["reason"] == "below reorder point" and line["days_left"] is None and line["suggested_quantity"] == 3000.0


def test_reminder_text_and_quantities():
    groups = [{"supplier": "Ah Seng", "lines": [{"name": "Noodles", "stock": 3000.0, "unit": "g", "days_left": 3.0,
                                                  "reason": "running out", "suggested_quantity": 6000.0}]}]
    text = inventory.reminder_text("Kopi Corner", groups)
    assert "Ah Seng" in text and "Noodles: 3000.0 g in stock (3.0 days left); order 6000 g" in text and "estimates" in text
    assert inventory._fmt_qty(Decimal(2500), "g") == "2.5 kg"
    assert inventory._fmt_qty(Decimal(12), "pc") == "12 pieces"
