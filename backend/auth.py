import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from typing import Optional

from db import get_session
import models

JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALGORITHM = "HS256"
SESSION_DAYS = int(os.environ.get('SESSION_DAYS', '7'))
SESSION_COOKIE = "cnx_session"
# Must be true in production (HTTPS); false lets the cookie work on http://localhost
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', 'false').lower() == 'true'

password_hash = PasswordHash.recommended()
# Verified against when the email is unknown, so login takes the same time either way
_DUMMY_HASH = password_hash.hash("cinex360-dummy-password")

router = APIRouter(prefix="/auth", tags=["auth"])


def normalize_email(email: str) -> str:
    return email.strip().lower()


class SignupIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    business_name: str = Field(min_length=1, max_length=160)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    business: BusinessOut


def _set_session_cookie(response: Response, user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(days=SESSION_DAYS)},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


async def current_user(
    session: AsyncSession = Depends(get_session),
    cnx_session: Optional[str] = Cookie(default=None),
) -> models.User:
    """Dependency for any route that needs a signed-in user."""
    unauthorized = HTTPException(status_code=401, detail="Not signed in")
    if not cnx_session:
        raise unauthorized
    try:
        claims = jwt.decode(cnx_session, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = await session.get(models.User, user_id)
    if user is None:
        raise unauthorized
    return user


@router.post("/signup", response_model=UserOut, status_code=201)
async def signup(payload: SignupIn, response: Response, session: AsyncSession = Depends(get_session)):
    email = normalize_email(payload.email)
    exists = await session.scalar(select(models.User.id).where(models.User.email == email))
    if exists:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    hashed = await run_in_threadpool(password_hash.hash, payload.password)
    business = models.Business(name=payload.business_name.strip())
    # Every business starts with one outlet so visits can be recorded straight away
    outlet = models.Outlet(business=business, name=business.name)
    user = models.User(
        business=business,
        email=email,
        password_hash=hashed,
        full_name=payload.full_name.strip(),
        role="owner",
        last_login_at=datetime.now(timezone.utc),
    )
    session.add_all([business, outlet, user])
    try:
        await session.commit()
    except IntegrityError:
        # Two signups with the same email at the same moment
        await session.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    await session.refresh(user, ["business"])

    _set_session_cookie(response, user.id)
    return user


@router.post("/login", response_model=UserOut)
async def login(payload: LoginIn, response: Response, session: AsyncSession = Depends(get_session)):
    user = await session.scalar(
        select(models.User).where(models.User.email == normalize_email(payload.email))
    )
    valid, new_hash = await run_in_threadpool(
        password_hash.verify_and_update, payload.password, user.password_hash if user else _DUMMY_HASH
    )
    if user is None or not valid:
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if new_hash:
        user.password_hash = new_hash
    user.last_login_at = datetime.now(timezone.utc)
    await session.commit()

    _set_session_cookie(response, user.id)
    return user


@router.post("/logout", status_code=204)
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="lax")


@router.get("/me", response_model=UserOut)
async def me(user: models.User = Depends(current_user)):
    return user
