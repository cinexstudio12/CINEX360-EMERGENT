"""Reference data for markets, and the sample POS file.

The lists are the JSON files in app/data. Adding a market is a data change.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import reference
from app.services.clock import utcnow
from app.services.market import as_of_date, config_from_preset, summarize

router = APIRouter(prefix="/api", tags=["reference"])

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "sample_pos_export.csv"


def _preset_view(preset: dict, now) -> dict:
    config = config_from_preset(preset)
    on_date, basis = as_of_date(now, config.get("timezone"))
    summary = summarize(
        config,
        connectors=reference.pos_connectors(),
        cards=reference.rate_cards(),
        sets=reference.festival_sets(),
        on_date=on_date,
        date_basis=basis,
    )
    return {"id": preset["id"], "label": preset["label"], "summary": summary}


@router.get("/reference", summary="Market presets and the lists they point at")
async def get_reference():
    now = utcnow()
    options = reference.onboarding_file()
    return {
        "presets": [_preset_view(preset, now) for preset in reference.presets()],
        "onboarding": {
            "goals": options["goals"],
            "peak_day_options": options["peak_day_options"],
            "steps": options["steps"],
            "evidence_limits": options["evidence_limits"],
        },
        "guardrail_policy": {
            "always_block_phrases": reference.guardrail_file().get("always_block_phrases") or [],
        },
        "festival_sets": [
            {"id": item["id"], "label": item.get("label") or item["id"], "market": item.get("market")}
            for item in reference.festival_sets()
        ],
        "pos_connectors": [
            {
                "id": item["id"],
                "label": item["label"],
                "markets": item.get("markets") or [],
                "status": item["status"],
                "notes": item.get("notes") or "",
            }
            for item in reference.pos_connectors()
        ],
    }


@router.get("/fixtures/sample-pos.csv", summary="A small sample POS export")
async def sample_csv():
    if not FIXTURE.exists():
        raise HTTPException(status_code=404, detail="Sample file is missing.")
    return FileResponse(FIXTURE, media_type="text/csv", filename="sample-pos.csv")
