from contextlib import asynccontextmanager
from fastapi import FastAPI, APIRouter, Depends, HTTPException
from starlette.middleware.cors import CORSMiddleware
from sqlalchemy import select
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title="Cinex360 API", lifespan=lifespan)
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
    return {"service": "cinex360", "status": "ok", "mode": "demo"}


@api_router.post("/leads", response_model=Lead, status_code=201)
async def create_lead(payload: LeadCreate, session: AsyncSession = Depends(get_session)):
    lead = models.Lead(**payload.model_dump())
    session.add(lead)
    await session.commit()
    await session.refresh(lead)
    return lead


@api_router.get("/leads", response_model=List[Lead])
async def list_leads(limit: int = 100, session: AsyncSession = Depends(get_session)):
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=400, detail="limit must be 1-500")
    result = await session.scalars(
        select(models.Lead).order_by(models.Lead.created_at.desc()).limit(limit)
    )
    return result.all()


api_router.include_router(auth.router)
api_router.include_router(crm.router)
api_router.include_router(pos.router)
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
