"""Integration tests: menu, recipes, stock ledger, usage from sales and averages, reorder reminders and supplier orders."""
from datetime import datetime, timedelta, timezone

import pytest

import inventory
from db import SessionLocal
from .conftest import signup

pytestmark = pytest.mark.anyio
SG = timezone(timedelta(hours=8))


async def owner_client(make_client):
    owner = await make_client()
    await signup(owner, business="TEST Laksa House")
    return owner


async def ingredient(owner, name, unit, **kw):
    r = await owner.post("/api/inventory/ingredients", json={"name": name, "unit": unit, **kw})
    assert r.status_code == 201, r.text
    return r.json()


async def kitchen(owner):
    """Laksa = 120 g noodles + 300 ml broth; noodles have 10% wastage."""
    laksa = (await owner.post("/api/menu/items", json={"name": "Laksa", "price": 8.5, "aliases": ["Laksa (L)"]})).json()
    noodles = await ingredient(owner, "Noodles", "kg", cost=4, cost_unit="kg", wastage_pct=10, supplier="Ah Seng",
                               supplier_email="orders@ahseng.example", lead_time_days=2, pack_size=1)
    broth = await ingredient(owner, "Broth", "L", supplier="Ah Seng", supplier_email="orders@ahseng.example")
    r = await owner.put(f"/api/menu/items/{laksa['id']}/recipe", json=[
        {"ingredient_id": noodles["id"], "quantity": 120, "unit": "g"}, {"ingredient_id": broth["id"], "quantity": 0.3, "unit": "L"}])
    assert r.status_code == 200, r.text
    return laksa, noodles, broth


async def test_menu_import_and_editing(make_client):
    owner = await owner_client(make_client)
    csv = "Item,Category,Price\nLaksa,Noodles,$8.50\nKopi-O,Drinks,1.80\n,,\n"
    r = await owner.post("/api/menu/import", files={"file": ("menu.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["created"] == 2
    r = await owner.post("/api/menu/import", files={"file": ("menu.csv", "Dish,Price\nlaksa,9.00\nOtah,3\n", "text/csv")})
    assert r.json() == {"created": 1, "updated": 1, "problems": []}
    items = {m["name"]: m for m in (await owner.get("/api/menu/items")).json()}
    assert items["Laksa"]["price"] == 9.0 and items["Laksa"]["category"] == "Noodles" and items["Otah"]["price"] == 3.0
    assert (await owner.post("/api/menu/items", json={"name": "LAKSA"})).status_code == 409
    r = await owner.post("/api/menu/items/bulk", json={"items": [{"name": "Chendol", "price": 3.5, "category": "Dessert"}]})
    assert r.json()["created"] == 1
    bad = await owner.post("/api/menu/import", files={"file": ("x.csv", "Foo,Bar\n1,2\n", "text/csv")})
    assert bad.status_code == 422


async def test_ingredients_recipes_and_costs(make_client):
    owner = await owner_client(make_client)
    laksa, noodles, broth = await kitchen(owner)
    assert noodles["unit"] == "g" and noodles["cost_per_unit"] == 0.004 and noodles["pack_size"] == 1000.0
    rec = (await owner.get(f"/api/menu/items/{laksa['id']}/recipe")).json()
    lines = {l["name"]: l for l in rec["lines"]}
    assert lines["Noodles"]["quantity"] == 120 and lines["Noodles"]["with_wastage"] == 133.33 and lines["Broth"]["quantity"] == 300
    assert rec["cost"] == 0.53 and rec["food_cost_pct"] == 6.3
    bad = await owner.put(f"/api/menu/items/{laksa['id']}/recipe", json=[{"ingredient_id": noodles["id"], "quantity": 1, "unit": "L"}])
    assert bad.status_code == 422 and "measured in g" in bad.json()["detail"]
    assert (await owner.post("/api/inventory/ingredients", json={"name": "noodles", "unit": "g"})).status_code == 409
    assert (await owner.post("/api/inventory/ingredients", json={"name": "Salt", "unit": "cups"})).status_code == 422


async def test_bulk_recipe_upload(make_client):
    owner = await owner_client(make_client)
    await ingredient(owner, "Coconut milk", "ml")
    csv = ("Dish,Ingredient,Qty,Unit\n"
           "Laksa,Noodles,120,g\nLaksa,Prawns,0.08,kg\nLaksa,Coconut milk,100,ml\n"
           "Kopi,Coffee powder,15,g\nKopi,Coconut milk,2,pcs\nKopi,,1,g\nOtah,Fish paste,abc,g\n")
    r = await owner.post("/api/inventory/recipes/import", files={"file": ("recipes.csv", csv, "text/csv")})
    out = r.json()
    assert out["dishes_created"] == 2 and out["ingredients_created"] == 3 and out["lines_saved"] == 4
    assert len(out["problems"]) == 3 and "measured in ml" in " ".join(out["problems"])
    laksa = next(m for m in (await owner.get("/api/menu/items")).json() if m["name"] == "Laksa")
    rec = {l["name"]: l["quantity"] for l in (await owner.get(f"/api/menu/items/{laksa['id']}/recipe")).json()["lines"]}
    assert rec == {"Coconut milk": 100, "Noodles": 120, "Prawns": 80}


async def test_stock_ledger(make_client):
    owner = await owner_client(make_client)
    _, noodles, _ = await kitchen(owner)
    nid = noodles["id"]
    assert (await owner.post("/api/inventory/movements", json={"ingredient_id": nid, "kind": "opening", "quantity": 5, "unit": "kg"})).json()["stock"] == 5000
    assert (await owner.post("/api/inventory/movements", json={"ingredient_id": nid, "kind": "delivery", "quantity": 2, "unit": "kg"})).json()["stock"] == 7000
    assert (await owner.post("/api/inventory/movements", json={"ingredient_id": nid, "kind": "waste", "quantity": 500, "unit": "g"})).json()["stock"] == 6500
    r = (await owner.post("/api/inventory/movements", json={"ingredient_id": nid, "kind": "count", "quantity": 6, "unit": "kg", "note": "Friday count"})).json()
    assert r["stock"] == 6000 and r["delta"] == -500
    assert (await owner.post("/api/inventory/movements", json={"ingredient_id": nid, "kind": "delivery", "quantity": -1})).status_code == 422
    moves = (await owner.get("/api/inventory/movements", params={"ingredient_id": nid})).json()
    assert [m["kind"] for m in moves] == ["count", "waste", "delivery", "opening"] and moves[0]["counted"] == 6000


async def test_item_level_sales_use_up_ingredients(make_client):
    owner = await owner_client(make_client)
    _, noodles, broth = await kitchen(owner)
    await owner.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "opening", "quantity": 5, "unit": "kg"})
    await owner.post("/api/inventory/movements", json={"ingredient_id": broth["id"], "kind": "opening", "quantity": 20, "unit": "L"})
    day = (datetime.now(SG) - timedelta(days=1)).strftime("%d/%m/%Y")
    csv = ("Receipt No,Date,Time,Item,Qty,Amount\n"
           f"S1,{day},12:00,Laksa (L),2,17.00\nS1,{day},12:00,Teh Tarik,1,2.00\nS2,{day},13:00,Laksa,1,8.50\n")
    up = (await owner.post("/api/pos/files", files={"file": ("items.csv", csv, "text/csv")})).json()
    mapping = {"bill_ref": "Receipt No", "date": "Date", "time": "Time", "item_name": "Item", "quantity": "Qty", "amount": "Amount"}
    r = await owner.post(f"/api/pos/files/{up['file_id']}/import", json={"mapping": mapping, "row_shape": "items", "date_order": "dmy"})
    assert r.status_code == 201, r.text
    stock = {i["name"]: i for i in (await owner.get("/api/inventory/ingredients")).json()}
    # 3 laksa: 3 x 133.333 g noodles (with 10% wastage), 3 x 300 ml broth
    assert stock["Noodles"]["stock"] == 4600.0 and stock["Broth"]["stock"] == 19100.0
    assert stock["Noodles"]["daily_use"] > 0 and stock["Noodles"]["days_left"] is not None

    unmatched = (await owner.get("/api/menu/unmatched")).json()
    assert [u["name"] for u in unmatched] == ["Teh Tarik"] and unmatched[0]["suggested_item"] is None

    # Undoing the import puts the stock back
    imp = (await owner.get("/api/pos/imports")).json()[0]
    assert (await owner.delete(f"/api/pos/imports/{imp['id']}")).status_code == 204
    stock = {i["name"]: i for i in (await owner.get("/api/inventory/ingredients")).json()}
    assert stock["Noodles"]["stock"] == 5000.0


async def test_unmatched_names_then_recalculate(make_client):
    owner = await owner_client(make_client)
    laksa, noodles, _ = await kitchen(owner)
    await owner.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "opening", "quantity": 1000})
    day = (datetime.now(SG) - timedelta(days=1)).strftime("%d/%m/%Y")
    csv = f"Receipt No,Date,Item,Qty,Amount\nU1,{day},LAKSA SPECIAL,3,27\n"
    up = (await owner.post("/api/pos/files", files={"file": ("items.csv", csv, "text/csv")})).json()
    await owner.post(f"/api/pos/files/{up['file_id']}/import", json={"mapping": {"bill_ref": "Receipt No", "date": "Date", "item_name": "Item",
                                                                                 "quantity": "Qty", "amount": "Amount"}, "row_shape": "items"})
    un = (await owner.get("/api/menu/unmatched")).json()
    assert un[0]["name"] == "LAKSA SPECIAL" and un[0]["suggested_item"] == "Laksa" and un[0]["sold"] == 3
    await owner.post(f"/api/menu/items/{laksa['id']}/aliases", json={"alias": "LAKSA SPECIAL"})
    r = (await owner.post("/api/inventory/usage/recalculate")).json()
    assert r["ingredients_deducted"] == 2 and r["unmatched_items"] == 0
    assert (await owner.get("/api/menu/unmatched")).json() == []
    stock = {i["name"]: i for i in (await owner.get("/api/inventory/ingredients")).json()}
    assert stock["Noodles"]["stock"] == 600.0


async def test_usage_estimated_from_typical_sales(make_client):
    owner = await owner_client(make_client)
    laksa, noodles, broth = await kitchen(owner)
    await owner.put(f"/api/menu/items/{laksa['id']}", json={"name": "Laksa", "price": 8.5, "typical_weekday": 30, "typical_weekend": 45})
    await owner.put("/api/inventory/settings", json={"mode": "averages", "safety_days": 1, "cover_days": 5})
    await owner.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "opening", "quantity": 50, "unit": "kg"})
    bid = (await owner.get("/api/auth/me")).json()["business"]["id"]
    later = datetime.now(timezone.utc) + timedelta(days=3)
    async with SessionLocal() as s:
        first = await inventory.estimate_from_averages(s, later, [bid])
        again = await inventory.estimate_from_averages(s, later, [bid])
    assert first > 0 and again == first  # rows are attempted again but each day is only recorded once
    moves = [m for m in (await owner.get("/api/inventory/movements")).json() if m["estimated"]]
    days = {m["reference"] for m in moves}
    assert len(days) == 3 and all(r.startswith("avg:") for r in days)
    noodle_moves = [m for m in moves if m["ingredient"] == "Noodles"]
    assert len(noodle_moves) == 3
    for m in noodle_moves:
        d = datetime.fromisoformat(m["reference"][4:])
        portions = 45 if d.weekday() >= 5 else 30
        assert m["delta"] == pytest.approx(-portions * 120 / 0.9, abs=0.01)


async def test_reorder_reminders_and_supplier_order(make_client, outbox):
    owner = await owner_client(make_client)
    me = (await owner.get("/api/auth/me")).json()
    _, noodles, broth = await kitchen(owner)
    await owner.put(f"/api/inventory/ingredients/{broth['id']}", json={"name": "Broth", "unit": "ml", "reorder_point": 5, "lead_time_days": 1,
                                                                        "supplier": "Ah Seng", "supplier_email": "orders@ahseng.example"})
    await owner.post("/api/inventory/movements", json={"ingredient_id": broth["id"], "kind": "opening", "quantity": 4, "unit": "ml"})
    await owner.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "opening", "quantity": 900, "unit": "g"})
    # Noodles: 300 g used per day over two days, so about 3 days left with 2 days' lead time + 2 safety
    for _ in range(2):
        await owner.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "waste", "quantity": 300, "unit": "g"})
    groups = (await owner.get("/api/inventory/reorder")).json()
    assert len(groups) == 1 and groups[0]["supplier"] == "Ah Seng"
    names = {l["name"]: l for l in groups[0]["lines"]}
    assert set(names) == {"Noodles", "Broth"} and names["Broth"]["reason"] == "below reorder point"

    bid = me["business"]["id"]
    # A time after the entries above, during reminder hours (from 8am)
    at = max(datetime.now(SG) + timedelta(minutes=1), datetime.now(SG).replace(hour=9, minute=0))
    async with SessionLocal() as s:
        assert await inventory.send_reminders(s, at.replace(hour=6), [bid]) == 0
        assert await inventory.send_reminders(s, at, [bid]) == 1
        assert await inventory.send_reminders(s, at.replace(hour=23, minute=59), [bid]) == 0  # once a day
    mail = next(m for m in outbox if m["to"] == me["email"] and "stock to reorder" in m["subject"])
    assert "Noodles" in mail["text"] and "Broth" in mail["text"]

    r = await owner.post("/api/inventory/orders/send", json={"lines": [{"ingredient_id": noodles["id"], "quantity": 3000}],
                                                             "note": "Back door please", "deliver_by": "2026-11-03"})
    assert r.json() == {"sent_to": "orders@ahseng.example", "lines": 1}
    order = next(m for m in outbox if m["to"] == "orders@ahseng.example")
    assert "Noodles: 3 kg" in order["text"] and "Back door please" in order["text"] and "by Tue 03 Nov" in order["text"]
    assert any(m["to"] == me["email"] and m["subject"].startswith("Copy: Order") for m in outbox)
    lonely = await ingredient(owner, "Salt", "g")
    bad = await owner.post("/api/inventory/orders/send", json={"lines": [{"ingredient_id": lonely["id"], "quantity": 1}]})
    assert bad.status_code == 422


async def test_other_businesses_cant_touch_stock(make_client):
    owner = await owner_client(make_client)
    laksa, noodles, _ = await kitchen(owner)
    other = await make_client()
    await signup(other)
    assert (await other.get(f"/api/menu/items/{laksa['id']}/recipe")).status_code == 404
    assert (await other.post("/api/inventory/movements", json={"ingredient_id": noodles["id"], "kind": "delivery", "quantity": 1})).status_code == 404
    assert (await other.delete(f"/api/inventory/ingredients/{noodles['id']}")).status_code == 404
