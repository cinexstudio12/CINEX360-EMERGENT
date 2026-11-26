from contextlib import asynccontextmanager
from fastapi import FastAPI, APIRouter, Depends, HTTPException
from starlette.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
import os
import logging
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Literal
import uuid
from datetime import datetime

from db import engine, get_session
import models
import auth
import crm
import pos
import team
import capture
import counter
import campaigns
import reports
import ads
import jobs
import wifi
import pos_sources
import square_oauth
import inventory
import autonomy
import market
import onboarding
import credits
import media
import content
import reviews
import plan_calendar
import growth
import today
import secretbox
import privacy


@asynccontextmanager
async def lifespan(app: FastAPI):
    secretbox.check_configured()  # production refuses to start without SECRETS_KEY
    task = jobs.start()
    yield
    if task:
        task.cancel()
    await engine.dispose()


# The interactive API docs are handy locally; production turns them off (DOCS_ENABLED=false)
_docs = os.environ.get("DOCS_ENABLED", "true").lower() == "true"
app = FastAPI(title="Cinex360 API", lifespan=lifespan, docs_url="/docs" if _docs else None,
              redoc_url="/redoc" if _docs else None, openapi_url="/openapi.json" if _docs else None)
api_router = APIRouter(prefix="/api")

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
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


@api_router.get("/")
async def root():
    return {"service": "cinex360", "status": "ok"}


@api_router.get("/health")
async def health(session: AsyncSession = Depends(get_session)):
    """For the container health check: the API is up and the database answers."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}


def admin_only(user: models.User = Depends(auth.signed_in_user)) -> models.User:
    """Cinex360 staff, listed by email in ADMIN_EMAILS (comma separated)."""
    admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
    if user.email.lower() not in admins:
        raise HTTPException(status_code=403, detail="Not allowed")
    return user


@api_router.post("/leads", response_model=Lead, status_code=201)
async def create_lead(payload: LeadCreate, session: AsyncSession = Depends(get_session)):
    lead = models.Lead(**payload.model_dump())
    session.add(lead)
    await session.commit()
    await session.refresh(lead)
    return lead


@api_router.get("/leads", response_model=List[Lead])
async def list_leads(limit: int = 100, admin: models.User = Depends(admin_only),
                     session: AsyncSession = Depends(get_session)):
    """Demo and early-access requests from the website. Only for Cinex360 admins."""
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=400, detail="limit must be 1-500")
    result = await session.scalars(
        select(models.Lead).order_by(models.Lead.created_at.desc()).limit(limit)
    )
    return result.all()


api_router.include_router(auth.router)
api_router.include_router(crm.router)
api_router.include_router(pos.router)
api_router.include_router(team.router)
api_router.include_router(capture.router)
api_router.include_router(counter.router)
api_router.include_router(campaigns.router)
api_router.include_router(reports.router)
api_router.include_router(ads.router)
api_router.include_router(jobs.router)
api_router.include_router(wifi.router)
api_router.include_router(pos_sources.router)
api_router.include_router(square_oauth.router)
api_router.include_router(inventory.router)
api_router.include_router(autonomy.router)
api_router.include_router(market.router)
api_router.include_router(onboarding.router)
api_router.include_router(credits.router)
api_router.include_router(media.router)
api_router.include_router(content.router)
api_router.include_router(reviews.router)
api_router.include_router(plan_calendar.router)
api_router.include_router(growth.router)
api_router.include_router(today.router)
api_router.include_router(privacy.router)
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
