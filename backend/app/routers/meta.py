"""Health and integration status. Neither one calls an outside service."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.integrations.status import integration_status
from app.repo import storage_name

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/", summary="Process health")
async def root(request: Request):
    return {
        "service": "cinex360",
        "status": "ok",
        "mode": "sprint1",
        "storage": storage_name(request.app.state.repo),
    }


@router.get("/integrations/status", summary="Stub status for Meta, WhatsApp, Google and POS")
async def integrations(request: Request):
    return integration_status(request.app.state.settings)
