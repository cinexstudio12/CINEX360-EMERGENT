"""Per-outlet market configuration.

Applying a preset copies JSON onto the outlet. Custom values are checked
against the same reference lists. Neither path contains a country branch.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import reference
from app.deps import current_user, load_outlet_bundle
from app.services.audit import write_audit
from app.services.clock import utcnow
from app.services.market import (
    MarketConfigError,
    config_from_preset,
    empty_config,
    public_config,
    validate_config,
)
from app.services.onboarding import market_is_set

router = APIRouter(prefix="/api/outlet", tags=["market"])


class MarketBody(BaseModel):
    preset_id: str | None = None
    skipped: bool = False
    country: str | None = None
    currency: str | None = None
    timezone: str | None = None
    language: str | None = Field(default=None, max_length=40)
    tone: str | None = Field(default=None, max_length=400)
    date_order: str | None = None
    festival_set_id: str | None = None
    pos_connector: str | None = None
    whatsapp_rate_market: str | None = None


def _clean(config: dict) -> dict:
    cleaned = dict(config)
    for key in ("country", "currency"):
        if cleaned.get(key):
            cleaned[key] = cleaned[key].strip().upper()
    if cleaned.get("timezone"):
        cleaned["timezone"] = cleaned["timezone"].strip()
    if cleaned.get("whatsapp_rate_market"):
        cleaned["whatsapp_rate_market"] = cleaned["whatsapp_rate_market"].strip().upper()
    return cleaned


@router.put("/market", summary="Set the outlet market from a preset or from fields")
async def update_market(body: MarketBody, request: Request, user: dict = Depends(current_user)):
    repo = request.app.state.repo
    outlet_id = user["outlet_id"]
    if body.skipped:
        config = {"outlet_id": outlet_id, **empty_config()}
        await repo.replace_one("outlet_configs", {"outlet_id": outlet_id}, config, upsert=True)
        await _mark_market_answer(repo, outlet_id, "skipped", None)
        await write_audit(
            repo,
            outlet_id=outlet_id,
            user=user,
            action="settings_change",
            entity_type="market",
            entity_id=outlet_id,
            detail={"skipped": True},
            outcome="recorded",
        )
        return await load_outlet_bundle(repo, user, request.app.state.now())

    if body.preset_id:
        preset = reference.preset_by_id(body.preset_id)
        if preset is None:
            raise HTTPException(
                status_code=400,
                detail="That preset is not in market_presets.json. Add it there — no code change is required.",
            )
        config = {"outlet_id": outlet_id, **config_from_preset(preset)}
    else:
        config = _clean(
            {
                "outlet_id": outlet_id,
                "preset_id": None,
                "country": body.country,
                "currency": body.currency,
                "timezone": body.timezone,
                "language": body.language,
                "tone": body.tone,
                "date_order": body.date_order,
                "festival_set_id": body.festival_set_id,
                "pos_connector": body.pos_connector or "csv",
                "whatsapp_rate_market": body.whatsapp_rate_market,
            }
        )
    try:
        validate_config(config, connectors=reference.pos_connectors(), sets=reference.festival_sets())
    except MarketConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await repo.replace_one("outlet_configs", {"outlet_id": outlet_id}, config, upsert=True)
    status = "answered" if market_is_set(config) else "missing"
    await _mark_market_answer(repo, outlet_id, status, public_config(config))
    await write_audit(
        repo,
        outlet_id=outlet_id,
        user=user,
        action="settings_change",
        entity_type="market",
        entity_id=outlet_id,
        detail={"preset_id": config.get("preset_id"), "country": config.get("country"), "currency": config.get("currency")},
        outcome="recorded",
    )
    return await load_outlet_bundle(repo, user, request.app.state.now())


async def _mark_market_answer(repo, outlet_id: str, status: str, value) -> None:
    if status == "missing":
        return
    profile = await repo.find_one("onboarding", {"outlet_id": outlet_id}) or {
        "outlet_id": outlet_id,
        "answers": {},
    }
    answers = dict(profile.get("answers") or {})
    answers["market"] = {"status": status, "value": value, "updated_at": utcnow().isoformat()}
    profile["answers"] = answers
    profile["outlet_id"] = outlet_id
    profile["updated_at"] = utcnow().isoformat()
    await repo.replace_one("onboarding", {"outlet_id": outlet_id}, profile, upsert=True)
