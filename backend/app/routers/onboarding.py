"""The short onboarding interview and menu confirmation.

Partial answers are saved after every step. A menu upload only becomes
menu items when the owner confirms the list. Skipped answers stay visible
as evidence gaps.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app import reference
from app.deps import current_user
from app.services.clock import utcnow
from app.services.csv_import import parse_money
from app.services.menu_parse import suggest_menu
from app.services.onboarding import evidence_gaps, next_step

router = APIRouter(prefix="/api/outlet", tags=["onboarding"])

MAX_MENU_BYTES = 5 * 1024 * 1024
ANSWER_FIELDS = {
    "menu",
    "average_bill",
    "seating",
    "service_mix",
    "peak_days",
    "goal",
    "monthly_budget",
    "pos_csv",
}


class AnswerBody(BaseModel):
    field: str
    skipped: bool = False
    value: Any = None


class MenuItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    price: str | None = None


class MenuConfirmBody(BaseModel):
    items: list[MenuItemIn] = Field(max_length=200)
    source: str = "typed"


def _options() -> dict:
    return reference.onboarding_file()


def normalise_answer(field: str, value, skipped: bool) -> dict:
    if field not in ANSWER_FIELDS:
        raise ValueError("That question is not part of onboarding.")
    if skipped:
        return {"status": "skipped", "value": None}
    if field == "menu":
        raise ValueError("Confirm the menu on the menu screen, or skip it.")
    if field == "pos_csv":
        raise ValueError("Upload a CSV, or skip this step.")
    if field == "average_bill":
        amount = parse_money(str(value or ""))
        if amount <= 0:
            raise ValueError("Average bill should be greater than zero.")
        return {"status": "answered", "value": f"{amount:.2f}"}
    if field == "monthly_budget":
        amount = parse_money(str(value or ""))
        if amount < 0:
            raise ValueError("Budget cannot be negative.")
        return {"status": "answered", "value": f"{amount:.2f}"}
    if field == "seating":
        try:
            seats = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError("Seating should be a number of seats.") from exc
        if seats < 1 or seats > 10000:
            raise ValueError("Seating should be between 1 and 10000.")
        return {"status": "answered", "value": seats}
    if field == "service_mix":
        if not isinstance(value, dict):
            raise ValueError("Send dine-in and delivery as two percentages.")
        try:
            dine = int(value.get("dine_in_pct"))
            delivery = int(value.get("delivery_pct"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Dine-in and delivery should be whole numbers.") from exc
        if dine < 0 or delivery < 0 or dine + delivery != 100:
            raise ValueError("Dine-in and delivery should add up to 100.")
        return {"status": "answered", "value": {"dine_in_pct": dine, "delivery_pct": delivery}}
    if field == "peak_days":
        allowed = set(_options()["peak_day_options"])
        if not isinstance(value, list) or not value:
            raise ValueError("Pick at least one peak day, or skip.")
        days = []
        for day in value:
            if day not in allowed or day in days:
                raise ValueError("Peak days should use the day codes from the form.")
            days.append(day)
        return {"status": "answered", "value": days}
    if field == "goal":
        text = str(value or "").strip()
        if not text or len(text) > 160:
            raise ValueError("Describe the goal in a sentence, or skip.")
        return {"status": "answered", "value": text}
    raise ValueError("That question is not part of onboarding.")


async def save_answer(repo, outlet_id: str, field: str, answer: dict) -> dict:
    profile = await repo.find_one("onboarding", {"outlet_id": outlet_id}) or {
        "outlet_id": outlet_id,
        "answers": {},
    }
    answers = dict(profile.get("answers") or {})
    answers[field] = {**answer, "updated_at": utcnow().isoformat()}
    profile["answers"] = answers
    profile["outlet_id"] = outlet_id
    profile["updated_at"] = utcnow().isoformat()
    if next_step(answers) == "done":
        profile["completed_at"] = profile.get("completed_at") or utcnow().isoformat()
    else:
        profile["completed_at"] = None
    await repo.replace_one("onboarding", {"outlet_id": outlet_id}, profile, upsert=True)
    return profile


async def _counts(repo, outlet_id: str) -> tuple[int, int]:
    menu = await repo.find_many("menu_items", {"outlet_id": outlet_id}, limit=500)
    bills = await repo.find_many("bills", {"outlet_id": outlet_id}, limit=20000)
    return len(menu), len(bills)


@router.get("/onboarding", summary="Saved answers and the next unfinished step")
async def get_onboarding(request: Request, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    profile = await repo.find_one("onboarding", {"outlet_id": outlet_id}) or {"answers": {}}
    draft = await repo.find_one("menu_drafts", {"outlet_id": outlet_id})
    menu = await repo.find_many("menu_items", {"outlet_id": outlet_id}, limit=500)
    answers = profile.get("answers") or {}
    return {
        "answers": answers,
        "next_step": next_step(answers),
        "completed_at": profile.get("completed_at"),
        "menu_items": [_public_item(item) for item in menu],
        "menu_draft": None
        if not draft
        else {"parser": draft.get("parser"), "items": draft.get("items") or [], "note": draft.get("note")},
    }


@router.put("/onboarding/answers", summary="Save or skip one onboarding answer")
async def put_answer(body: AnswerBody, request: Request, user: dict = Depends(current_user)):
    try:
        answer = normalise_answer(body.field, body.value, body.skipped)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    profile = await save_answer(request.app.state.repo, user["outlet_id"], body.field, answer)
    return {"answers": profile["answers"], "next_step": next_step(profile["answers"])}


@router.post("/menu/parse", summary="Suggest menu items. Nothing is saved as the menu yet.")
async def parse_menu(
    request: Request,
    user: dict = Depends(current_user),
    file: UploadFile = File(...),
):
    data = await file.read()
    if len(data) > MAX_MENU_BYTES:
        raise HTTPException(status_code=400, detail="Menu files need to be under 5 MB.")
    if not data:
        raise HTTPException(status_code=400, detail="That file is empty.")
    suggestion = suggest_menu(file.filename or "menu", data)
    draft = {
        "outlet_id": user["outlet_id"],
        "parser": suggestion["parser"],
        "items": suggestion["items"],
        "note": suggestion["note"],
        "filename": file.filename,
        "updated_at": utcnow().isoformat(),
    }
    await request.app.state.repo.replace_one("menu_drafts", {"outlet_id": user["outlet_id"]}, draft, upsert=True)
    return {"parser": suggestion["parser"], "items": suggestion["items"], "note": suggestion["note"], "saved": False}


@router.post("/menu/confirm", summary="Save the menu the owner has confirmed")
async def confirm_menu(body: MenuConfirmBody, request: Request, user: dict = Depends(current_user)):
    if not body.items:
        raise HTTPException(status_code=400, detail="Add at least one dish, or skip the menu step.")
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    config = await repo.find_one("outlet_configs", {"outlet_id": outlet_id}) or {}
    currency = config.get("currency")
    source = body.source if body.source in {"upload", "typed"} else "typed"
    documents = []
    for item in body.items:
        price = None
        if item.price not in (None, ""):
            try:
                amount = parse_money(item.price)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"“{item.name}” does not have a readable price.") from exc
            if amount < 0:
                raise HTTPException(status_code=400, detail=f"“{item.name}” cannot have a negative price.")
            price = f"{amount:.2f}"
        documents.append(
            {
                "id": str(uuid.uuid4()),
                "outlet_id": outlet_id,
                "name": item.name.strip(),
                "price": price,
                "currency": currency,
                "source": source,
                "confirmed": True,
                "created_at": utcnow().isoformat(),
            }
        )
    await repo.delete_many("menu_items", {"outlet_id": outlet_id})
    for document in documents:
        await repo.insert("menu_items", document)
    await repo.delete_many("menu_drafts", {"outlet_id": outlet_id})
    await save_answer(repo, outlet_id, "menu", {"status": "answered", "value": {"count": len(documents)}})
    return {"saved": True, "items": [_public_item(item) for item in documents]}


@router.get("/evidence", summary="Missing onboarding inputs for the Growth Score")
async def get_evidence(request: Request, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    profile = await repo.find_one("onboarding", {"outlet_id": outlet_id}) or {"answers": {}}
    config = await repo.find_one("outlet_configs", {"outlet_id": outlet_id}) or {}
    menu_count, bill_count = await _counts(repo, outlet_id)
    gaps = evidence_gaps(
        profile.get("answers") or {},
        menu_count=menu_count,
        bill_count=bill_count,
        config=config,
    )
    return {
        "gaps": gaps,
        "menu_count": menu_count,
        "bill_count": bill_count,
        "note": "Missing or skipped inputs lower confidence. They are listed here and are not ignored.",
    }


def _public_item(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "price": item.get("price"),
        "currency": item.get("currency"),
        "source": item.get("source"),
        "confirmed": True,
    }
