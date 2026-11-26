"""Menu, recipes, stock levels and reorder reminders (an optional module).

Stock is a ledger (stock_movements): openings and counts set the level, deliveries add, usage and
waste take away. Usage is worked out from recipes in one of two ways, set per business:

  sales     From item-level sales: every POS import (or Square sync) with items deducts its dishes'
            ingredients as soon as it arrives. Item names are matched to dishes by name or alias.
  averages  From typical sales ("about 40 Laksa a day, 55 at weekends"): estimated usage is recorded
            each day. No uploads needed; stock counts keep it honest.

Usage from recipes is an estimate, which is why counts matter: a count resets the level to what's
really on the shelf."""
import difflib
import json
import logging
import math
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import SG, _merge
from db import get_session
import emailer
import messaging
import models
import pos_profile

logger = logging.getLogger(__name__)
router = APIRouter(tags=["inventory"])
manager_only = require_role("owner", "manager")

DEFAULT_SETTINGS = {"mode": "sales", "safety_days": 2, "cover_days": 7, "outlet_id": None,
                    "reminder_emails": [], "whatsapp_to": None, "last_reminder_date": None}
HISTORY_DAYS = 14

# Unit name -> (base unit, factor to base)
UNITS = {
    "g": ("g", 1), "gm": ("g", 1), "gram": ("g", 1), "grams": ("g", 1), "kg": ("g", 1000), "kilo": ("g", 1000), "kgs": ("g", 1000),
    "ml": ("ml", 1), "millilitre": ("ml", 1), "milliliter": ("ml", 1), "l": ("ml", 1000), "litre": ("ml", 1000), "liter": ("ml", 1000),
    "ltr": ("ml", 1000), "cl": ("ml", 10),
    "pc": ("pc", 1), "pcs": ("pc", 1), "piece": ("pc", 1), "pieces": ("pc", 1), "each": ("pc", 1), "ea": ("pc", 1), "unit": ("pc", 1), "units": ("pc", 1),
}


def to_base(quantity, unit: str) -> tuple[Decimal, str]:
    """(1.2, 'kg') -> (1200, 'g')"""
    key = (unit or "").strip().lower().rstrip(".")
    if key not in UNITS:
        raise ValueError(f"Unknown unit '{unit}'. Use g, kg, ml, L or pieces")
    base, factor = UNITS[key]
    try:
        q = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"'{quantity}' isn't a number")
    if q < 0:
        raise ValueError("Quantities can't be negative")
    return q * factor, base


def norm_name(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (s or "").lower())).strip()


def with_wastage(quantity: Decimal, wastage_pct) -> Decimal:
    return Decimal(quantity) / (1 - Decimal(wastage_pct or 0) / 100)


def round_up(q: Decimal, pack: Optional[Decimal]) -> Decimal:
    if q <= 0:
        return Decimal(0)
    if pack and pack > 0:
        return (q / pack).to_integral_value(ROUND_CEILING) * pack
    return q.to_integral_value(ROUND_CEILING)


def inventory_settings(b: models.Business) -> dict:
    return _merge(DEFAULT_SETTINGS, (b.settings or {}).get("inventory", {}))


def sg_day_bounds(d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, time(0), tzinfo=SG).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


# --- Menu matching --------------------------------------------------------------------

class MenuIndex:
    """Looks up POS item names against dish names and aliases."""

    def __init__(self, items: list):
        self.by_name = {}
        for it in items:
            for n in [it.name, *(it.aliases or [])]:
                self.by_name.setdefault(norm_name(n), it)
        self.names = list(self.by_name)

    def match(self, name: str):
        return self.by_name.get(norm_name(name))

    def suggest(self, name: str):
        close = difflib.get_close_matches(norm_name(name), self.names, n=1, cutoff=0.6)
        return self.by_name[close[0]] if close else None


async def _menu(session, business_id) -> list:
    return (await session.scalars(select(models.MenuItem).where(models.MenuItem.business_id == business_id))).all()


async def _recipes(session, business_id) -> dict:
    """{menu_item_id: [(ingredient_id, quantity incl. wastage)]}"""
    rl, ing = models.RecipeLine, models.Ingredient
    rows = await session.execute(select(rl.menu_item_id, rl.ingredient_id, rl.quantity, ing.wastage_pct)
                                 .join(ing, ing.id == rl.ingredient_id).where(rl.business_id == business_id))
    out = defaultdict(list)
    for item_id, ing_id, qty, waste in rows:
        out[item_id].append((ing_id, with_wastage(qty, waste)))
    return out


def usage_for(sold: dict, recipes: dict) -> dict:
    """{menu_item_id: portions} -> {ingredient_id: quantity used}"""
    used = defaultdict(Decimal)
    for item_id, portions in sold.items():
        for ing_id, qty in recipes.get(item_id, []):
            used[ing_id] += qty * Decimal(portions)
    return dict(used)


async def _record_usage(session, business_id, outlet_id, used: dict, reference: str, occurred_at, *, import_id=None, estimated=False) -> int:
    rows = [{"business_id": business_id, "outlet_id": outlet_id, "ingredient_id": i, "kind": "usage", "delta": -q.quantize(Decimal("0.001")),
             "reference": reference, "import_id": import_id, "estimated": estimated, "occurred_at": occurred_at}
            for i, q in used.items() if q > 0]
    if not rows:
        return 0
    stmt = insert(models.StockMovement).values(rows).on_conflict_do_nothing(
        index_elements=["outlet_id", "ingredient_id", "reference"], index_where=models.StockMovement.reference.is_not(None))
    await session.execute(stmt)
    return len(rows)


async def deduct_for_import(session, business_id, import_id) -> Optional[dict]:
    """Called after a POS import: deduct the ingredients of every dish sold in it. Caller commits."""
    v = models.Visit
    visits = (await session.execute(select(v.outlet_id, v.items, v.visited_at).where(v.import_id == import_id, v.items.is_not(None)))).all()
    if not visits:
        return None
    recipes = await _recipes(session, business_id)
    if not recipes:
        return None
    index = MenuIndex(await _menu(session, business_id))
    by_outlet = defaultdict(lambda: defaultdict(Decimal))
    unmatched = 0
    last = {}
    for outlet_id, items, visited_at in visits:
        last[outlet_id] = max(last.get(outlet_id, visited_at), visited_at)
        for it in items:
            m = index.match(it.get("name") or "")
            if m is None:
                unmatched += 1
                continue
            by_outlet[outlet_id][m.id] += Decimal(str(it.get("quantity") or 1))
    recorded = 0
    for outlet_id, sold in by_outlet.items():
        recorded += await _record_usage(session, business_id, outlet_id, usage_for(sold, recipes), f"import:{import_id}",
                                        last[outlet_id], import_id=import_id)
    return {"ingredients_deducted": recorded, "unmatched_items": unmatched}


async def estimate_from_averages(session, at: Optional[datetime] = None, business_ids: Optional[list] = None) -> int:
    """Daily: for businesses using typical sales, record each past day's estimated usage once."""
    at = at or now()
    yesterday = at.astimezone(SG).date() - timedelta(days=1)
    q = select(models.Business).where(models.Business.settings["inventory"]["mode"].astext == "averages")
    if business_ids is not None:
        q = q.where(models.Business.id.in_(business_ids))
    total = 0
    for b in (await session.scalars(q)).all():
        cfg = inventory_settings(b)
        outlet = await _default_outlet(session, b.id, cfg)
        if outlet is None:
            continue
        items = [i for i in await _menu(session, b.id) if i.active and i.typical_sales]
        recipes = await _recipes(session, b.id)
        if not items or not recipes:
            continue
        # Start the day after the first stock entry, at most a week back
        first = await session.scalar(select(func.min(models.StockMovement.occurred_at)).where(models.StockMovement.business_id == b.id))
        if first is None:
            continue
        day = max(first.astimezone(SG).date(), yesterday - timedelta(days=6))
        while day <= yesterday:
            sold = {i.id: Decimal(str(i.typical_sales.get("weekend" if day.weekday() >= 5 else "weekday") or 0)) for i in items}
            total += await _record_usage(session, b.id, outlet, usage_for(sold, recipes), f"avg:{day.isoformat()}",
                                         sg_day_bounds(day)[1] - timedelta(seconds=1), estimated=True)
            day += timedelta(days=1)
        await session.commit()
    return total


async def _default_outlet(session, business_id, cfg):
    q = select(models.Outlet.id).where(models.Outlet.business_id == business_id, models.Outlet.archived_at.is_(None))
    if cfg.get("outlet_id"):
        found = await session.scalar(q.where(models.Outlet.id == uuid.UUID(str(cfg["outlet_id"]))))
        if found:
            return found
    return await session.scalar(q.order_by(models.Outlet.created_at).limit(1))


# --- Stock levels and forecast -----------------------------------------------------------

async def stock_levels(session, business_id, outlet_id=None) -> dict:
    sm = models.StockMovement
    q = select(sm.ingredient_id, func.sum(sm.delta)).where(sm.business_id == business_id).group_by(sm.ingredient_id)
    if outlet_id:
        q = q.where(sm.outlet_id == outlet_id)
    return {i: Decimal(x) for i, x in (await session.execute(q)).all()}


async def usage_rates(session, business: models.Business, at: Optional[datetime] = None, outlet_id=None) -> dict:
    """Average daily use per ingredient: from the last 14 days of usage and waste, or typical sales."""
    at = at or now()
    sm = models.StockMovement
    since = at - timedelta(days=HISTORY_DAYS)
    q = select(sm.ingredient_id, func.sum(sm.delta), func.min(sm.occurred_at)).where(
        sm.business_id == business.id, sm.kind.in_(("usage", "waste")), sm.occurred_at >= since, sm.occurred_at <= at).group_by(sm.ingredient_id)
    if outlet_id:
        q = q.where(sm.outlet_id == outlet_id)
    first_any = await session.scalar(select(func.min(sm.occurred_at)).where(sm.business_id == business.id))
    rates = {}
    for ing, total, _ in (await session.execute(q)).all():
        days = max(1.0, min(HISTORY_DAYS, (at - max(first_any, since)).total_seconds() / 86400)) if first_any else HISTORY_DAYS
        rates[ing] = (-Decimal(total) / Decimal(str(round(days, 3))))
    if inventory_settings(business)["mode"] == "averages":
        items = [i for i in await _menu(session, business.id) if i.active and i.typical_sales]
        recipes = await _recipes(session, business.id)
        weekly = {i.id: (Decimal(str(i.typical_sales.get("weekday") or 0)) * 5 + Decimal(str(i.typical_sales.get("weekend") or 0)) * 2) / 7 for i in items}
        for ing, q in usage_for(weekly, recipes).items():
            rates.setdefault(ing, q)
    return rates


def reorder_line(ing: models.Ingredient, stock: Decimal, rate: Optional[Decimal], cfg: dict) -> Optional[dict]:
    """Whether to reorder this ingredient now, and how much."""
    days_left = (stock / rate) if rate and rate > 0 else None
    horizon = ing.lead_time_days + cfg["safety_days"]
    low = ing.reorder_point is not None and stock <= ing.reorder_point
    running_out = days_left is not None and days_left <= horizon
    if not (low or running_out):
        return None
    if rate and rate > 0:
        target = rate * (ing.lead_time_days + cfg["cover_days"])
    else:
        target = (ing.reorder_point or 0) * 2
    qty = round_up(target - stock, ing.pack_size)
    if qty <= 0 and low:
        qty = round_up(Decimal(ing.pack_size or 1), ing.pack_size)
    return {"ingredient_id": ing.id, "name": ing.name, "unit": ing.unit, "stock": float(round(stock, 1)),
            "days_left": round(float(days_left), 1) if days_left is not None else None,
            "reason": "running out" if running_out else "below reorder point",
            "suggested_quantity": float(qty), "supplier": ing.supplier, "supplier_email": ing.supplier_email,
            "estimated_cost": round(float(qty * ing.cost_per_unit), 2) if ing.cost_per_unit is not None else None}


async def reorder_list(session, business: models.Business, at: Optional[datetime] = None, outlet_id=None) -> list:
    cfg = inventory_settings(business)
    ings = (await session.scalars(select(models.Ingredient).where(models.Ingredient.business_id == business.id)
                                  .order_by(models.Ingredient.name))).all()
    levels = await stock_levels(session, business.id, outlet_id)
    rates = await usage_rates(session, business, at, outlet_id)
    groups = defaultdict(list)
    for ing in ings:
        if ing.id not in levels:
            continue  # never counted: we don't know its stock
        line = reorder_line(ing, levels[ing.id], rates.get(ing.id), cfg)
        if line:
            groups[ing.supplier or ""].append(line)
    return [{"supplier": s or None, "supplier_email": lines[0]["supplier_email"], "lines": lines,
             "estimated_cost": round(sum(x["estimated_cost"] or 0 for x in lines), 2)} for s, lines in sorted(groups.items())]


def reminder_text(business_name: str, groups: list) -> str:
    lines = [f"Stock to reorder at {business_name}:", ""]
    for g in groups:
        lines.append(g["supplier"] or "No supplier set")
        for x in g["lines"]:
            left = f"{x['days_left']} days left" if x["days_left"] is not None else x["reason"]
            lines.append(f"  - {x['name']}: {x['stock']} {x['unit']} in stock ({left}); order {x['suggested_quantity']:g} {x['unit']}")
        lines.append("")
    lines.append("Stock levels are worked out from recipes, so they're estimates: count regularly to keep them right.")
    lines.append(f"Open stock: {emailer.link('/?m=inventory')}")
    return "\n".join(lines) + emailer.SIGNATURE


async def send_reminders(session, at: Optional[datetime] = None, business_ids: Optional[list] = None) -> int:
    """Each morning (from 8am Singapore time), send one reorder summary to businesses that need to order."""
    at = at or now()
    local = at.astimezone(SG)
    if local.hour < 8:
        return 0
    today = local.date().isoformat()
    q = select(models.Business).where(models.Business.id.in_(select(models.Ingredient.business_id)))
    if business_ids is not None:
        q = q.where(models.Business.id.in_(business_ids))
    sent = 0
    for b in (await session.scalars(q)).all():
        cfg = inventory_settings(b)
        if cfg["last_reminder_date"] == today:
            continue
        groups = await reorder_list(session, b, at)
        if not groups:
            continue
        text = reminder_text(b.name, groups)
        staff = (await session.scalars(select(models.User.email).where(
            models.User.business_id == b.id, models.User.role.in_(("owner", "manager"))))).all()
        for addr in sorted(set(staff) | set(cfg["reminder_emails"] or [])):
            await emailer.send(addr, f"{b.name}: stock to reorder today", text)
        if cfg.get("whatsapp_to"):
            names = ", ".join(x["name"] for g in groups for x in g["lines"])
            await messaging.send(session, b.id, "whatsapp", cfg["whatsapp_to"], f"{b.name}: time to reorder {names}.")
        b.settings = _merge(b.settings or {}, {"inventory": {"last_reminder_date": today}})
        await session.commit()
        sent += 1
    return sent


# --- Schemas --------------------------------------------------------------------------

class MenuItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, max_length=80)
    price: Optional[Decimal] = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    active: bool = True
    aliases: List[str] = Field(default_factory=list, max_length=30)
    typical_weekday: Optional[Decimal] = Field(default=None, ge=0, le=100000)
    typical_weekend: Optional[Decimal] = Field(default=None, ge=0, le=100000)

    @field_validator("name", "category", mode="before")
    @classmethod
    def strip(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


class IngredientIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    unit: str = Field(description="g, kg, ml, L or pc; stored in g, ml or pieces")
    cost: Optional[Decimal] = Field(default=None, ge=0, description="Price per `cost_unit`")
    cost_unit: Optional[str] = None
    wastage_pct: Decimal = Field(default=Decimal(0), ge=0, lt=90)
    supplier: Optional[str] = Field(default=None, max_length=120)
    supplier_email: Optional[EmailStr] = None
    reorder_point: Optional[Decimal] = Field(default=None, ge=0)
    lead_time_days: int = Field(default=2, ge=0, le=60)
    pack_size: Optional[Decimal] = Field(default=None, gt=0)

    @field_validator("supplier", "supplier_email", "cost_unit", mode="before")
    @classmethod
    def blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


class RecipeLineIn(BaseModel):
    ingredient_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    unit: Optional[str] = None  # defaults to the ingredient's own unit


class MovementIn(BaseModel):
    ingredient_id: uuid.UUID
    kind: Literal["opening", "delivery", "count", "waste", "adjustment"]
    quantity: Decimal = Field(description="Counted level for opening/count; amount for the others (negative allowed for adjustment)")
    unit: Optional[str] = None
    outlet_id: Optional[uuid.UUID] = None
    note: Optional[str] = Field(default=None, max_length=300)


class OrderLine(BaseModel):
    ingredient_id: uuid.UUID
    quantity: Decimal = Field(gt=0)


class OrderIn(BaseModel):
    lines: List[OrderLine] = Field(min_length=1, max_length=100)
    note: Optional[str] = Field(default=None, max_length=1000)
    deliver_by: Optional[date] = None


class InventorySettingsIn(BaseModel):
    mode: Literal["sales", "averages"] = "sales"
    safety_days: int = Field(default=2, ge=0, le=30)
    cover_days: int = Field(default=7, ge=1, le=60)
    outlet_id: Optional[uuid.UUID] = None
    reminder_emails: List[EmailStr] = Field(default_factory=list, max_length=10)
    whatsapp_to: Optional[str] = Field(default=None, max_length=30)


# --- Helpers for routes -----------------------------------------------------------------

def menu_out(m: models.MenuItem, recipe_count: int = 0) -> dict:
    t = m.typical_sales or {}
    return {"id": m.id, "name": m.name, "category": m.category, "price": float(m.price) if m.price is not None else None,
            "active": m.active, "aliases": m.aliases or [], "typical_weekday": t.get("weekday"), "typical_weekend": t.get("weekend"),
            "recipe_lines": recipe_count}


def _typical(p: MenuItemIn) -> Optional[dict]:
    if p.typical_weekday is None and p.typical_weekend is None:
        return None
    wd = float(p.typical_weekday if p.typical_weekday is not None else p.typical_weekend)
    we = float(p.typical_weekend if p.typical_weekend is not None else p.typical_weekday)
    return {"weekday": wd, "weekend": we}


async def _get(session, model, user, obj_id):
    obj = await session.get(model, obj_id)
    if obj is None or obj.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Not found")
    return obj


def _ingredient_fields(p: IngredientIn) -> dict:
    try:
        _, base = to_base(1, p.unit)
        cost = None
        if p.cost is not None:
            per, cost_base = to_base(1, p.cost_unit or p.unit)
            if cost_base != base:
                raise ValueError("The cost unit must be the same kind of unit (weight, volume or pieces)")
            cost = (p.cost / per).quantize(Decimal("0.00001"))
        rp = to_base(p.reorder_point, p.unit)[0] if p.reorder_point is not None else None
        pack = to_base(p.pack_size, p.unit)[0] if p.pack_size is not None else None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"name": p.name.strip(), "unit": base, "cost_per_unit": cost, "wastage_pct": p.wastage_pct, "supplier": p.supplier,
            "supplier_email": str(p.supplier_email).lower() if p.supplier_email else None, "reorder_point": rp,
            "lead_time_days": p.lead_time_days, "pack_size": pack}


def _qty_in(ing: models.Ingredient, quantity, unit: Optional[str]) -> Decimal:
    if not unit:
        return Decimal(quantity)
    q, base = to_base(abs(Decimal(quantity)), unit)
    if base != ing.unit:
        raise ValueError(f"{ing.name} is measured in {ing.unit}, not {unit}")
    return q if Decimal(quantity) >= 0 else -q


def _num(v):
    return float(v) if v is not None else None


# --- Menu routes ---------------------------------------------------------------------------

@router.get("/menu/items")
async def list_menu(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    counts = dict((await session.execute(select(models.RecipeLine.menu_item_id, func.count()).where(
        models.RecipeLine.business_id == user.business_id).group_by(models.RecipeLine.menu_item_id))).all())
    items = (await session.scalars(select(models.MenuItem).where(models.MenuItem.business_id == user.business_id)
                                   .order_by(models.MenuItem.category.nulls_last(), models.MenuItem.name))).all()
    return [menu_out(m, counts.get(m.id, 0)) for m in items]


async def _upsert_items(session, business_id, items: List[MenuItemIn]) -> dict:
    existing = {norm_name(m.name): m for m in await _menu(session, business_id)}
    created = updated = 0
    for p in items:
        m = existing.get(norm_name(p.name))
        if m:
            m.category = p.category or m.category
            m.price = p.price if p.price is not None else m.price
            m.typical_sales = _typical(p) or m.typical_sales
            m.aliases = sorted(set(m.aliases or []) | set(p.aliases))
            updated += 1
        else:
            m = models.MenuItem(id=uuid.uuid4(), business_id=business_id, name=p.name, category=p.category, price=p.price,
                                active=p.active, aliases=p.aliases, typical_sales=_typical(p))
            session.add(m)
            existing[norm_name(p.name)] = m
            created += 1
    return {"created": created, "updated": updated}


@router.post("/menu/items", status_code=201)
async def add_menu_item(payload: MenuItemIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    if any(norm_name(m.name) == norm_name(payload.name) for m in await _menu(session, user.business_id)):
        raise HTTPException(status_code=409, detail="A dish with this name already exists")
    m = models.MenuItem(id=uuid.uuid4(), business_id=user.business_id, name=payload.name, category=payload.category,
                        price=payload.price, active=payload.active, aliases=payload.aliases, typical_sales=_typical(payload))
    session.add(m)
    await session.commit()
    return menu_out(m)


class BulkMenuIn(BaseModel):
    items: List[MenuItemIn] = Field(min_length=1, max_length=1000)


@router.post("/menu/items/bulk")
async def bulk_menu(payload: BulkMenuIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    out = await _upsert_items(session, user.business_id, payload.items)
    await session.commit()
    return out


@router.put("/menu/items/{item_id}")
async def update_menu_item(item_id: uuid.UUID, payload: MenuItemIn, user: models.User = Depends(manager_only),
                           session: AsyncSession = Depends(get_session)):
    m = await _get(session, models.MenuItem, user, item_id)
    clash = next((x for x in await _menu(session, user.business_id) if x.id != m.id and norm_name(x.name) == norm_name(payload.name)), None)
    if clash:
        raise HTTPException(status_code=409, detail="A dish with this name already exists")
    m.name, m.category, m.price, m.active = payload.name, payload.category, payload.price, payload.active
    m.aliases, m.typical_sales = sorted(set(a.strip() for a in payload.aliases if a.strip())), _typical(payload)
    await session.commit()
    return menu_out(m)


@router.delete("/menu/items/{item_id}", status_code=204)
async def delete_menu_item(item_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    await session.delete(await _get(session, models.MenuItem, user, item_id))
    await session.commit()


MENU_COLUMNS = {"name": ("item", "dish", "name", "product", "menu item", "description"),
                "category": ("category", "group", "type", "section"), "price": ("price", "unit price", "selling price", "amount")}


def _find_columns(headers: list, spec: dict) -> dict:
    found = {}
    for field, names in spec.items():
        for i, h in enumerate(headers):
            if i not in found.values() and any(norm_name(h).startswith(n) for n in names):
                found[field] = i
                break
    return found


@router.post("/menu/import")
async def import_menu(file: UploadFile = File(...), user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """A menu as CSV or Excel: dish name, and optionally category and price."""
    try:
        _, table = pos_profile.read_table(await file.read(), file.filename or "")
        headers, rows, _ = pos_profile.split_table(table)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    cols = _find_columns(headers, MENU_COLUMNS)
    if "name" not in cols:
        raise HTTPException(status_code=422, detail="Couldn't find the dish name column (e.g. 'Item' or 'Dish')")
    items, problems = [], []
    for n, r in enumerate(rows, start=2):
        name = (r[cols["name"]] if cols["name"] < len(r) else "").strip()
        if not name:
            continue
        price = pos_profile.parse_amount(r[cols["price"]]) if "price" in cols and cols["price"] < len(r) else None
        cat = r[cols["category"]].strip() if "category" in cols and cols["category"] < len(r) else None
        try:
            items.append(MenuItemIn(name=name[:160], category=(cat or None) and cat[:80], price=price))
        except ValueError:
            problems.append(f"Row {n}: couldn't read this dish")
    if not items:
        raise HTTPException(status_code=422, detail="No dishes found in the file")
    out = await _upsert_items(session, user.business_id, items)
    await session.commit()
    return out | {"problems": problems[:20]}


MENU_PHOTO_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "category": {"type": ["string", "null"]}, "price": {"type": ["number", "null"]}},
            "required": ["name", "category", "price"], "additionalProperties": False}},
        "notes": {"type": ["string", "null"]},
    },
    "required": ["items", "notes"], "additionalProperties": False,
}


@router.post("/menu/photo")
async def read_menu_photo(file: UploadFile = File(...), user: models.User = Depends(manager_only)):
    """Read a photo of a printed menu with Claude. Returns the dishes for review; nothing is saved."""
    import anthropic
    import pos_photo
    data = await file.read()
    if len(data) > 15_000_000:
        raise HTTPException(status_code=413, detail="The photo is too large (max 15 MB)")
    await pos_photo.check_quota(user.business_id)
    try:
        image = pos_photo.prepare_image(data)
    except pos_photo.PhotoError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    try:
        response = await pos_photo._get_client().beta.messages.create(
            model=pos_photo.MODEL, max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": MENU_PHOTO_SCHEMA}},
            system="You transcribe restaurant menus from photos. Copy dish names and prices exactly as printed; "
                   "never invent a dish or price. Prices are plain numbers. Use the menu's own section headings as categories.",
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}},
                {"type": "text", "text": "List every dish and drink on this menu with its category and price."}]}],
        )
    except (anthropic.AnthropicError, TypeError) as e:
        if isinstance(e, TypeError) and "authentication method" not in str(e):
            raise
        status = 503 if isinstance(e, (anthropic.AuthenticationError, TypeError)) or "api_key" in str(e).lower() else 502
        raise HTTPException(status_code=status, detail="Menu photos aren't set up yet: the server has no Anthropic API key."
                            if status == 503 else "Couldn't read the photo right now. Try again shortly.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="Couldn't read the menu. Try a clearer photo.")
    return {"items": parsed.get("items", []), "notes": parsed.get("notes")}


@router.get("/menu/unmatched")
async def unmatched_items(days: int = Query(90, ge=1, le=365), user: models.User = Depends(manager_only),
                          session: AsyncSession = Depends(get_session)):
    """Item names in POS sales that don't match a dish, with a suggested dish where one looks close."""
    v = models.Visit
    rows = (await session.execute(select(v.items).where(v.business_id == user.business_id, v.items.is_not(None),
                                                        v.visited_at >= now() - timedelta(days=days)))).all()
    index = MenuIndex(await _menu(session, user.business_id))
    counts = defaultdict(float)
    for (items,) in rows:
        for it in items:
            name = (it.get("name") or "").strip()
            if name and index.match(name) is None:
                counts[name] += float(it.get("quantity") or 1)
    out = []
    for name, qty in sorted(counts.items(), key=lambda kv: -kv[1])[:200]:
        s = index.suggest(name)
        out.append({"name": name, "sold": qty, "suggested_item_id": s.id if s else None, "suggested_item": s.name if s else None})
    return out


class AliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=160)


@router.post("/menu/items/{item_id}/aliases")
async def add_alias(item_id: uuid.UUID, payload: AliasIn, user: models.User = Depends(manager_only),
                    session: AsyncSession = Depends(get_session)):
    m = await _get(session, models.MenuItem, user, item_id)
    m.aliases = sorted(set(m.aliases or []) | {payload.alias.strip()})
    await session.commit()
    return menu_out(m)


# --- Ingredients and recipes --------------------------------------------------------------

@router.get("/inventory/ingredients")
async def list_ingredients(outlet_id: Optional[uuid.UUID] = None, user: models.User = Depends(manager_only),
                           session: AsyncSession = Depends(get_session)):
    b = user.business
    cfg = inventory_settings(b)
    levels = await stock_levels(session, b.id, outlet_id)
    rates = await usage_rates(session, b, None, outlet_id)
    ings = (await session.scalars(select(models.Ingredient).where(models.Ingredient.business_id == b.id).order_by(models.Ingredient.name))).all()
    out = []
    for i in ings:
        stock, rate = levels.get(i.id), rates.get(i.id)
        out.append({"id": i.id, "name": i.name, "unit": i.unit, "cost_per_unit": _num(i.cost_per_unit), "wastage_pct": float(i.wastage_pct),
                    "supplier": i.supplier, "supplier_email": i.supplier_email, "reorder_point": _num(i.reorder_point),
                    "lead_time_days": i.lead_time_days, "pack_size": _num(i.pack_size),
                    "stock": _num(round(stock, 1)) if stock is not None else None,
                    "daily_use": _num(round(rate, 2)) if rate else None,
                    "days_left": round(float(stock / rate), 1) if stock is not None and rate and rate > 0 else None,
                    "reorder": bool(stock is not None and reorder_line(i, stock, rate, cfg))})
    return out


@router.post("/inventory/ingredients", status_code=201)
async def add_ingredient(payload: IngredientIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    fields = _ingredient_fields(payload)
    if await session.scalar(select(models.Ingredient.id).where(models.Ingredient.business_id == user.business_id,
                                                               func.lower(models.Ingredient.name) == fields["name"].lower())):
        raise HTTPException(status_code=409, detail="An ingredient with this name already exists")
    i = models.Ingredient(id=uuid.uuid4(), business_id=user.business_id, **fields)
    session.add(i)
    await session.commit()
    return {"id": i.id, **{k: _num(v) if isinstance(v, Decimal) else v for k, v in fields.items()}}


@router.put("/inventory/ingredients/{ingredient_id}")
async def update_ingredient(ingredient_id: uuid.UUID, payload: IngredientIn, user: models.User = Depends(manager_only),
                            session: AsyncSession = Depends(get_session)):
    i = await _get(session, models.Ingredient, user, ingredient_id)
    fields = _ingredient_fields(payload)
    if fields["unit"] != i.unit and await session.scalar(select(models.StockMovement.id).where(models.StockMovement.ingredient_id == i.id).limit(1)):
        raise HTTPException(status_code=422, detail=f"{i.name} already has stock in {i.unit}; its kind of unit can't change")
    for k, v in fields.items():
        setattr(i, k, v)
    await session.commit()
    return {"id": i.id, **{k: _num(v) if isinstance(v, Decimal) else v for k, v in fields.items()}}


@router.delete("/inventory/ingredients/{ingredient_id}", status_code=204)
async def delete_ingredient(ingredient_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    await session.delete(await _get(session, models.Ingredient, user, ingredient_id))
    await session.commit()


@router.get("/menu/items/{item_id}/recipe")
async def get_recipe(item_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    m = await _get(session, models.MenuItem, user, item_id)
    rl, ing = models.RecipeLine, models.Ingredient
    rows_list = (await session.execute(select(rl, ing).join(ing, ing.id == rl.ingredient_id).where(rl.menu_item_id == m.id).order_by(ing.name))).all()
    lines = [{"ingredient_id": i.id, "name": i.name, "unit": i.unit, "quantity": float(l.quantity),
              "with_wastage": round(float(with_wastage(l.quantity, i.wastage_pct)), 2),
              "cost": round(float(with_wastage(l.quantity, i.wastage_pct) * i.cost_per_unit), 2) if i.cost_per_unit is not None else None}
             for l, i in rows_list]
    costed = [with_wastage(l.quantity, i.wastage_pct) * i.cost_per_unit for l, i in rows_list if i.cost_per_unit is not None]
    cost = float(sum(costed)) if costed else None
    return {"item": menu_out(m, len(lines)), "lines": lines, "cost": round(cost, 2) if cost is not None else None,
            "food_cost_pct": round(cost / float(m.price) * 100, 1) if cost is not None and m.price else None}


@router.put("/menu/items/{item_id}/recipe")
async def set_recipe(item_id: uuid.UUID, lines: List[RecipeLineIn], user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    m = await _get(session, models.MenuItem, user, item_id)
    if len({l.ingredient_id for l in lines}) != len(lines):
        raise HTTPException(status_code=422, detail="Each ingredient can appear once")
    rows = []
    for l in lines:
        ing = await _get(session, models.Ingredient, user, l.ingredient_id)
        try:
            rows.append(models.RecipeLine(business_id=user.business_id, menu_item_id=m.id, ingredient_id=ing.id, quantity=_qty_in(ing, l.quantity, l.unit)))
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
    await session.execute(delete(models.RecipeLine).where(models.RecipeLine.menu_item_id == m.id))
    session.add_all(rows)
    await session.commit()
    return await get_recipe(item_id, user, session)


RECIPE_COLUMNS = {"dish": ("dish", "menu item", "item", "product", "recipe"), "ingredient": ("ingredient", "component", "material"),
                  "quantity": ("quantity", "qty", "amount"), "unit": ("unit", "uom", "measure")}


@router.post("/inventory/recipes/import")
async def import_recipes(file: UploadFile = File(...), user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Recipes in bulk: one row per dish and ingredient (Dish, Ingredient, Quantity, Unit).
    Missing dishes and ingredients are created; existing lines get the new quantity."""
    try:
        _, table = pos_profile.read_table(await file.read(), file.filename or "")
        headers, rows, _ = pos_profile.split_table(table)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    cols = _find_columns(headers, RECIPE_COLUMNS)
    missing = [f for f in RECIPE_COLUMNS if f not in cols]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing column(s): {', '.join(missing)}. Use Dish, Ingredient, Quantity, Unit")
    bid = user.business_id
    dishes = {norm_name(m.name): m for m in await _menu(session, bid)}
    ings = {norm_name(i.name): i for i in (await session.scalars(select(models.Ingredient).where(models.Ingredient.business_id == bid))).all()}
    lines = {(l.menu_item_id, l.ingredient_id): l for l in (await session.scalars(select(models.RecipeLine).where(models.RecipeLine.business_id == bid))).all()}
    stats = {"dishes_created": 0, "ingredients_created": 0, "lines_saved": 0}
    problems = []
    for n, r in enumerate(rows, start=2):
        get = lambda f: (r[cols[f]] if cols[f] < len(r) else "").strip()  # noqa: E731
        dish, ing_name, qty, unit = get("dish"), get("ingredient"), get("quantity"), get("unit")
        if not dish and not ing_name:
            continue
        try:
            if not dish or not ing_name:
                raise ValueError("needs both a dish and an ingredient")
            q, base = to_base(qty.replace(",", ""), unit)
            if q <= 0:
                raise ValueError("quantity must be above 0")
        except ValueError as e:
            problems.append(f"Row {n}: {e}")
            continue
        m = dishes.get(norm_name(dish))
        if m is None:
            m = models.MenuItem(id=uuid.uuid4(), business_id=bid, name=dish[:160], aliases=[])
            session.add(m)
            dishes[norm_name(dish)] = m
            stats["dishes_created"] += 1
        i = ings.get(norm_name(ing_name))
        if i is None:
            i = models.Ingredient(id=uuid.uuid4(), business_id=bid, name=ing_name[:120], unit=base, wastage_pct=0, lead_time_days=2)
            session.add(i)
            ings[norm_name(ing_name)] = i
            stats["ingredients_created"] += 1
        elif i.unit != base:
            problems.append(f"Row {n}: {i.name} is measured in {i.unit}, not {unit}")
            continue
        await session.flush()
        line = lines.get((m.id, i.id))
        if line:
            line.quantity = q
        else:
            line = models.RecipeLine(business_id=bid, menu_item_id=m.id, ingredient_id=i.id, quantity=q)
            session.add(line)
            lines[(m.id, i.id)] = line
        stats["lines_saved"] += 1
    await session.commit()
    return stats | {"problems": problems[:30]}


# --- Stock ---------------------------------------------------------------------------------

@router.post("/inventory/movements", status_code=201)
async def add_movement(payload: MovementIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    ing = await _get(session, models.Ingredient, user, payload.ingredient_id)
    outlet = payload.outlet_id or await _default_outlet(session, user.business_id, inventory_settings(user.business))
    if outlet is None or not await session.scalar(select(models.Outlet.id).where(models.Outlet.id == outlet, models.Outlet.business_id == user.business_id)):
        raise HTTPException(status_code=422, detail="Unknown outlet")
    try:
        qty = _qty_in(ing, payload.quantity, payload.unit)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    counted = None
    if payload.kind in ("opening", "count"):
        if qty < 0:
            raise HTTPException(status_code=422, detail="A count can't be negative")
        current = (await stock_levels(session, user.business_id, outlet)).get(ing.id, Decimal(0))
        counted, delta = qty, qty - current
    elif payload.kind == "delivery":
        if qty <= 0:
            raise HTTPException(status_code=422, detail="A delivery must add stock")
        delta = qty
    elif payload.kind == "waste":
        delta = -abs(qty)
    else:
        delta = qty
    mv = models.StockMovement(business_id=user.business_id, outlet_id=outlet, ingredient_id=ing.id, kind=payload.kind, delta=delta,
                              counted=counted, note=payload.note, created_by_user_id=user.id)
    session.add(mv)
    await session.commit()
    level = (await stock_levels(session, user.business_id, outlet)).get(ing.id, Decimal(0))
    return {"id": mv.id, "kind": mv.kind, "delta": float(delta), "stock": float(level), "unit": ing.unit}


@router.get("/inventory/movements")
async def list_movements(ingredient_id: Optional[uuid.UUID] = None, limit: int = Query(100, ge=1, le=500),
                         user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    sm, ing = models.StockMovement, models.Ingredient
    q = select(sm, ing.name, ing.unit).join(ing, ing.id == sm.ingredient_id).where(sm.business_id == user.business_id)
    if ingredient_id:
        q = q.where(sm.ingredient_id == ingredient_id)
    rows = await session.execute(q.order_by(sm.occurred_at.desc(), sm.created_at.desc()).limit(limit))
    return [{"id": m.id, "ingredient": name, "unit": unit, "kind": m.kind, "delta": float(m.delta), "counted": _num(m.counted),
             "estimated": m.estimated, "reference": m.reference, "note": m.note, "occurred_at": m.occurred_at} for m, name, unit in rows]


@router.post("/inventory/usage/recalculate")
async def recalculate(days: int = Query(14, ge=1, le=90), user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Work out usage again for recent POS imports, e.g. after adding recipes or matching item names."""
    imports = (await session.scalars(select(models.PosImport.id).where(
        models.PosImport.business_id == user.business_id, models.PosImport.created_at >= now() - timedelta(days=days)))).all()
    await session.execute(delete(models.StockMovement).where(models.StockMovement.import_id.in_(imports), models.StockMovement.kind == "usage"))
    deducted = unmatched = 0
    for imp in imports:
        r = await deduct_for_import(session, user.business_id, imp)
        if r:
            deducted += r["ingredients_deducted"]
            unmatched += r["unmatched_items"]
    await session.commit()
    return {"imports": len(imports), "ingredients_deducted": deducted, "unmatched_items": unmatched}


@router.get("/inventory/reorder")
async def reorder(outlet_id: Optional[uuid.UUID] = None, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    return await reorder_list(session, user.business, None, outlet_id)


@router.post("/inventory/orders/send")
async def send_order(payload: OrderIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Email an order to the supplier (all lines must be from the same supplier), copying the sender."""
    ings = [await _get(session, models.Ingredient, user, l.ingredient_id) for l in payload.lines]
    suppliers = {(i.supplier or "", i.supplier_email or "") for i in ings}
    if len(suppliers) != 1:
        raise HTTPException(status_code=422, detail="Send one order per supplier")
    supplier, email = suppliers.pop()
    if not email:
        raise HTTPException(status_code=422, detail="Add the supplier's email to these ingredients first")
    b = user.business
    lines = [f"  - {i.name}: {_fmt_qty(Decimal(l.quantity), i.unit)}" for i, l in zip(ings, payload.lines)]
    text = "\n".join([f"Hello{' ' + supplier if supplier else ''},", "", f"Please deliver the following to {b.name}"
                      + (f" by {payload.deliver_by:%a %d %b}" if payload.deliver_by else "") + ":", "", *lines, "",
                      *(["Note: " + payload.note, ""] if payload.note else []),
                      f"Thank you,\n{user.full_name}\n{b.name} ({user.email})"])
    subject = f"Order from {b.name}"
    await emailer.send(email, subject, text)
    await emailer.send(user.email, f"Copy: {subject}", text)
    return {"sent_to": email, "lines": len(lines)}


def _fmt_qty(q: Decimal, unit: str) -> str:
    if unit == "g" and q >= 1000:
        return f"{q / 1000:g} kg"
    if unit == "ml" and q >= 1000:
        return f"{q / 1000:g} L"
    return f"{q:g} {'pieces' if unit == 'pc' else unit}"


@router.get("/inventory/settings")
async def get_settings(user: models.User = Depends(manager_only)):
    return inventory_settings(user.business)


@router.put("/inventory/settings")
async def put_settings(payload: InventorySettingsIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    from crm import normalize_phone
    wa = None
    if payload.whatsapp_to and payload.whatsapp_to.strip():
        try:
            wa = normalize_phone(payload.whatsapp_to)
        except ValueError:
            raise HTTPException(status_code=422, detail="Enter a valid WhatsApp number")
    if payload.outlet_id and not await session.scalar(select(models.Outlet.id).where(
            models.Outlet.id == payload.outlet_id, models.Outlet.business_id == user.business_id)):
        raise HTTPException(status_code=422, detail="Unknown outlet")
    b = await session.get(models.Business, user.business_id)
    current = inventory_settings(b)
    new = payload.model_dump(mode="json") | {"whatsapp_to": wa, "last_reminder_date": current["last_reminder_date"]}
    new["reminder_emails"] = [e.lower() for e in new["reminder_emails"]]
    b.settings = {**(b.settings or {}), "inventory": new}
    await session.commit()
    return inventory_settings(b)
