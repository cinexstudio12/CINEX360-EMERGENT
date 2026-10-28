"""Mode, pause, guardrails and the audit log.

The decision endpoint is the skeleton executor. It does not post, reply or
send. Later sprints should call the same `decide` function before they do.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import reference
from app.deps import current_user, load_outlet_bundle
from app.services.audit import write_audit
from app.services.clock import utcnow
from app.services.executor import decide, local_time
from app.services.guardrails import CLOCK, draft_violations

router = APIRouter(prefix="/api/outlet", tags=["settings"])


class SettingsBody(BaseModel):
    mode: str
    max_discount_pct: float | None = None
    banned_words: list[str] = Field(default_factory=list)
    banned_claims: list[str] = Field(default_factory=list)
    posting_hours_start: str | None = None
    posting_hours_end: str | None = None


class PauseBody(BaseModel):
    paused: bool


class DraftBody(BaseModel):
    text: str = Field(default="", max_length=4000)


class DecisionBody(BaseModel):
    action: str
    entity_type: str = Field(min_length=1, max_length=40)
    entity_id: str = Field(min_length=1, max_length=80)
    draft_text: str | None = Field(default=None, max_length=4000)
    note: str | None = Field(default=None, max_length=500)


def _clean_phrases(phrases: list[str]) -> list[str]:
    cleaned = []
    for phrase in phrases:
        text = " ".join(str(phrase).split())
        if text and text.casefold() not in {item.casefold() for item in cleaned}:
            if len(text) > 80:
                raise HTTPException(status_code=400, detail="Each blocked phrase should be 80 characters or fewer.")
            cleaned.append(text)
        if len(cleaned) > 40:
            raise HTTPException(status_code=400, detail="Use 40 blocked phrases or fewer.")
    return cleaned


def _hours(start: str | None, end: str | None) -> dict | None:
    if not start and not end:
        return None
    if not start or not end:
        raise HTTPException(status_code=400, detail="Set both a start and an end for posting hours, or leave both empty.")
    if not CLOCK.match(start) or not CLOCK.match(end):
        raise HTTPException(status_code=400, detail="Use 24-hour times like 09:00.")
    return {"start": start, "end": end}


@router.put("/settings", summary="Save mode, discount cap, blocked phrases and posting hours")
async def update_settings(body: SettingsBody, request: Request, user: dict = Depends(current_user)):
    if body.mode not in {"advisor", "copilot"}:
        raise HTTPException(status_code=400, detail="Mode is Advisor or Co-pilot. Auto-pilot is not in this version.")
    if body.max_discount_pct is not None and not (0 <= body.max_discount_pct <= 100):
        raise HTTPException(status_code=400, detail="Max discount should be between 0 and 100, or left empty.")
    repo = request.app.state.repo
    current = await repo.find_one("outlet_settings", {"outlet_id": user["outlet_id"]}) or {}
    updated = {
        "outlet_id": user["outlet_id"],
        "mode": body.mode,
        "paused": bool(current.get("paused")),
        "max_discount_pct": body.max_discount_pct,
        "banned_words": _clean_phrases(body.banned_words),
        "banned_claims": _clean_phrases(body.banned_claims),
        "posting_hours": _hours(body.posting_hours_start, body.posting_hours_end),
        "updated_at": utcnow().isoformat(),
    }
    await repo.replace_one("outlet_settings", {"outlet_id": user["outlet_id"]}, updated, upsert=True)
    await write_audit(
        repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="settings_change",
        entity_type="settings",
        entity_id=user["outlet_id"],
        detail={
            "mode": updated["mode"],
            "max_discount_pct": updated["max_discount_pct"],
            "posting_hours": updated["posting_hours"],
            "banned_words": updated["banned_words"],
            "banned_claims": updated["banned_claims"],
        },
        outcome="recorded",
    )
    return await load_outlet_bundle(repo, user, request.app.state.now())


@router.post("/pause", summary="Emergency pause. Blocks every executor.")
async def set_pause(body: PauseBody, request: Request, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    current = await repo.find_one("outlet_settings", {"outlet_id": user["outlet_id"]})
    if not current:
        raise HTTPException(status_code=404, detail="Settings were not found for this outlet.")
    current["paused"] = body.paused
    current["updated_at"] = utcnow().isoformat()
    await repo.replace_one("outlet_settings", {"outlet_id": user["outlet_id"]}, current, upsert=True)
    await write_audit(
        repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="pause",
        entity_type="settings",
        entity_id=user["outlet_id"],
        detail={"paused": body.paused},
        outcome="recorded",
    )
    return await load_outlet_bundle(repo, user, request.app.state.now())


@router.post("/guardrails/check", summary="Check a draft against the outlet rules")
async def check_draft(body: DraftBody, request: Request, user: dict = Depends(current_user)):
    settings_doc = await request.app.state.repo.find_one("outlet_settings", {"outlet_id": user["outlet_id"]}) or {}
    violations = draft_violations(body.text, settings_doc, reference.guardrail_file())
    return {"ok": not violations, "violations": violations}


@router.post("/decisions", summary="Record approve, edit, skip, or ask the executor gate")
async def decide_action(body: DecisionBody, request: Request, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    settings_doc = await repo.find_one("outlet_settings", {"outlet_id": outlet_id}) or {}
    config = await repo.find_one("outlet_configs", {"outlet_id": outlet_id}) or {}
    prior = await repo.find_many(
        "audit_log",
        {"outlet_id": outlet_id, "entity_id": body.entity_id},
        limit=100,
    )
    has_approval = any(
        row.get("action") == "approve"
        and row.get("outcome") == "recorded"
        and row.get("entity_type") == body.entity_type
        for row in prior
    )
    now_utc = request.app.state.now()
    result = decide(
        body.action,
        settings_doc,
        has_approval=has_approval,
        now_local=local_time(now_utc, config.get("timezone")),
        draft_text=body.draft_text,
        policy=reference.guardrail_file(),
    )
    detail = {"note": body.note or ""}
    if body.draft_text:
        detail["draft_text"] = body.draft_text
    audit = await write_audit(
        repo,
        outlet_id=outlet_id,
        user=user,
        action=body.action if body.action in {"approve", "edit", "skip", "execute"} else "unknown",
        entity_type=body.entity_type,
        entity_id=body.entity_id,
        detail=detail,
        outcome=result["outcome"],
        reasons=result["reasons"],
    )
    return {
        "outcome": result["outcome"],
        "reasons": result["reasons"],
        "audit_id": audit["id"],
        "executed": result["outcome"] == "allowed",
        "note": "Allowed means the gate would let a later sprint send or publish. This endpoint itself sends nothing.",
    }


@router.get("/audit", summary="Who approved, edited, skipped or was blocked, and when")
async def list_audit(request: Request, user: dict = Depends(current_user), limit: int = 50):
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="limit must be 1-200")
    docs = await request.app.state.repo.find_many(
        "audit_log",
        {"outlet_id": user["outlet_id"]},
        limit=limit,
        sort_key="created_at",
        descending=True,
    )
    return {"entries": docs}
