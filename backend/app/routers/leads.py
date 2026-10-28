"""Marketing-site lead capture.

Kept from the existing site. These people do not have an outlet yet, so
the rows are not keyed by outlet_id. GET is still open, which matches the
previous server — do not expose this deployment publicly until that is closed.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field

router = APIRouter(prefix="/api", tags=["leads"])

LeadType = Literal["demo", "early_access", "get_started", "sales", "contact"]


class LeadCreate(BaseModel):
    type: LeadType
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    business: Optional[str] = Field(default=None, max_length=160)
    business_type: Optional[str] = Field(default=None, max_length=60)
    outlets: Optional[str] = Field(default=None, max_length=40)
    message: Optional[str] = Field(default=None, max_length=2000)
    source_page: Optional[str] = Field(default=None, max_length=200)


class Lead(LeadCreate):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@router.post("/leads", response_model=Lead, status_code=201)
async def create_lead(payload: LeadCreate, request: Request):
    lead = Lead(**payload.model_dump())
    await request.app.state.repo.insert("leads", lead.model_dump())
    return lead


@router.get("/leads", response_model=list[Lead])
async def list_leads(request: Request, limit: int = 100):
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=400, detail="limit must be 1-500")
    docs = await request.app.state.repo.find_many(
        "leads", {}, limit=limit, sort_key="created_at", descending=True
    )
    return docs
