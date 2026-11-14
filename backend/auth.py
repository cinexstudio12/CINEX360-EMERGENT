import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from typing import Optional

from db import get_session
import emailer
import models

JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALGORITHM = "HS256"
SESSION_DAYS = int(os.environ.get('SESSION_DAYS', '7'))
SESSION_COOKIE = "cnx_session"
# Must be true in production (HTTPS); false lets the cookie work on http://localhost
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', 'false').lower() == 'true'
# When true, unverified accounts can only use the /auth endpoints until they confirm their email
REQUIRE_EMAIL_VERIFICATION = os.environ.get('REQUIRE_EMAIL_VERIFICATION', 'false').lower() == 'true'

VERIFY_HOURS = 48
RESET_MINUTES = 30
INVITE_DAYS = 7
LIMIT_WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_EMAIL = int(os.environ.get('LOGIN_MAX_FAILURES_PER_EMAIL', '5'))
MAX_FAILURES_PER_IP = int(os.environ.get('LOGIN_MAX_FAILURES_PER_IP', '50'))
MAX_RESET_REQUESTS_PER_HOUR = 3

password_hash = PasswordHash.recommended()
# Verified against when the email is unknown, so login takes the same time either way
_DUMMY_HASH = password_hash.hash("cinex360-dummy-password")

router = APIRouter(prefix="/auth", tags=["auth"])


def normalize_email(email: str) -> str:
    return email.strip().lower()


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_token() -> tuple[str, str]:
    """A random URL-safe token and the hash we store (the raw token only ever goes in the email)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def new_public_slug() -> str:
    """Short, unguessable ID for a business's public links and QR codes."""
    return "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(10))


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


# --- Schemas -----------------------------------------------------------------

class SignupIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    business_name: str = Field(min_length=1, max_length=160)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class EmailIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(TokenIn):
    password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class AcceptInvitationIn(TokenIn):
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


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
    email_verified: bool
    verification_required: bool = False
    business: BusinessOut


class InvitationInfo(BaseModel):
    email: str
    role: str
    business_name: str
    invited_by: Optional[str]


def user_out(user: models.User) -> dict:
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
        "email_verified": user.email_verified_at is not None,
        # True when the workspace is locked until the email is confirmed (REQUIRE_EMAIL_VERIFICATION)
        "verification_required": REQUIRE_EMAIL_VERIFICATION and user.email_verified_at is None,
        "business": {"id": user.business.id, "name": user.business.name},
    }


# --- Sessions ----------------------------------------------------------------

def _set_session_cookie(response: Response, user: models.User) -> None:
    issued = now()
    token = jwt.encode(
        # "sv" ties the session to the user's session_version, so bumping it signs out everywhere
        {"sub": str(user.id), "sv": user.session_version, "iat": issued, "exp": issued + timedelta(days=SESSION_DAYS)},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_DAYS * 24 * 3600,
        httponly=True, secure=COOKIE_SECURE, samesite="lax", path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="lax")


async def signed_in_user(
    session: AsyncSession = Depends(get_session),
    cnx_session: Optional[str] = Cookie(default=None),
) -> models.User:
    """The signed-in user, verified or not. Use current_user for everything outside /auth."""
    unauthorized = HTTPException(status_code=401, detail="Not signed in")
    if not cnx_session:
        raise unauthorized
    try:
        claims = jwt.decode(cnx_session, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = uuid.UUID(claims["sub"])
        version = int(claims.get("sv", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise unauthorized
    user = await session.get(models.User, user_id)
    if user is None or user.session_version != version:
        raise unauthorized
    return user


async def current_user(user: models.User = Depends(signed_in_user)) -> models.User:
    """Dependency for any route that needs a signed-in user."""
    if REQUIRE_EMAIL_VERIFICATION and user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Confirm your email address to continue")
    return user


def require_role(*roles: str):
    """Dependency factory: the signed-in user, if their role is one of `roles`."""
    labels = " or ".join(f"{r}s" for r in roles)

    async def dependency(user: models.User = Depends(current_user)) -> models.User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail=f"Only {labels} can do this")
        return user
    return dependency


# --- Emails ------------------------------------------------------------------

async def _send_verification(session: AsyncSession, user: models.User) -> None:
    raw, hashed = new_token()
    session.add(models.AuthToken(user_id=user.id, purpose="verify_email", token_hash=hashed,
                                 expires_at=now() + timedelta(hours=VERIFY_HOURS)))
    await session.commit()
    await emailer.send(user.email, *emailer.verify_email(user.full_name.split(" ")[0], emailer.link(f"/verify-email?token={raw}")))


async def _use_token(session: AsyncSession, raw: str, purpose: str) -> models.AuthToken:
    token = await session.scalar(select(models.AuthToken).where(
        models.AuthToken.token_hash == hash_token(raw), models.AuthToken.purpose == purpose))
    if token is None or token.used_at is not None or token.expires_at < now():
        raise HTTPException(status_code=400, detail="This link is invalid or has expired. Ask for a new one.")
    token.used_at = now()
    return token


# --- Routes: sign up, log in, log out ------------------------------------------

@router.post("/signup", response_model=UserOut, status_code=201)
async def signup(payload: SignupIn, response: Response, session: AsyncSession = Depends(get_session)):
    email = normalize_email(payload.email)
    exists = await session.scalar(select(models.User.id).where(models.User.email == email))
    if exists:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    hashed = await run_in_threadpool(password_hash.hash, payload.password)
    business = models.Business(name=payload.business_name.strip(), public_slug=new_public_slug())
    # Every business starts with one outlet so visits can be recorded straight away
    outlet = models.Outlet(business=business, name=business.name)
    user = models.User(
        business=business, email=email, password_hash=hashed, full_name=payload.full_name.strip(),
        role="owner", last_login_at=now(),
    )
    session.add_all([business, outlet, user])
    try:
        await session.commit()
    except IntegrityError:
        # Two signups with the same email at the same moment
        await session.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    await session.refresh(user, ["business"])
    await _send_verification(session, user)

    _set_session_cookie(response, user)
    return user_out(user)


async def _too_many_failures(session: AsyncSession, email: str, ip: Optional[str]) -> Optional[int]:
    """Minutes to wait if this email or IP has too many recent failed logins, else None."""
    since = now() - LIMIT_WINDOW
    la = models.LoginAttempt
    base = select(func.count(), func.min(la.created_at)).where(la.kind == "login_failed", la.created_at > since)
    for cond, limit in ((la.email == email, MAX_FAILURES_PER_EMAIL), (la.ip == ip, MAX_FAILURES_PER_IP)):
        count, oldest = (await session.execute(base.where(cond))).one()
        if count >= limit:
            wait = (oldest + LIMIT_WINDOW - now()).total_seconds() / 60
            return max(1, round(wait + 0.5))
    return None


@router.post("/login", response_model=UserOut)
async def login(payload: LoginIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)):
    email = normalize_email(payload.email)
    ip = client_ip(request)
    wait = await _too_many_failures(session, email, ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many failed attempts. Try again in {wait} minute{'s' if wait != 1 else ''}, or reset your password.")

    user = await session.scalar(select(models.User).where(models.User.email == email))
    valid, new_hash = await run_in_threadpool(
        password_hash.verify_and_update, payload.password, user.password_hash if user else _DUMMY_HASH
    )
    if user is None or not valid:
        session.add(models.LoginAttempt(kind="login_failed", email=email, ip=ip))
        await session.commit()
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if new_hash:
        user.password_hash = new_hash
    user.last_login_at = now()
    await session.execute(delete(models.LoginAttempt).where(
        models.LoginAttempt.kind == "login_failed", models.LoginAttempt.email == email))
    await session.commit()

    _set_session_cookie(response, user)
    return user_out(user)


@router.post("/logout", status_code=204)
async def logout(response: Response):
    _clear_session_cookie(response)


@router.post("/logout-all", status_code=204)
async def logout_everywhere(response: Response, user: models.User = Depends(signed_in_user), session: AsyncSession = Depends(get_session)):
    """Sign out on every device, including this one."""
    user.session_version += 1
    await session.commit()
    _clear_session_cookie(response)


@router.get("/me", response_model=UserOut)
async def me(user: models.User = Depends(signed_in_user)):
    return user_out(user)


# --- Routes: email verification ----------------------------------------------

@router.post("/verify-email", response_model=UserOut)
async def verify_email(payload: TokenIn, session: AsyncSession = Depends(get_session)):
    token = await _use_token(session, payload.token, "verify_email")
    user = await session.get(models.User, token.user_id)
    user.email_verified_at = user.email_verified_at or now()
    await session.commit()
    return user_out(user)


@router.post("/resend-verification", status_code=202)
async def resend_verification(user: models.User = Depends(signed_in_user), session: AsyncSession = Depends(get_session)):
    if user.email_verified_at:
        raise HTTPException(status_code=400, detail="Your email is already confirmed")
    last = await session.scalar(select(func.max(models.AuthToken.created_at)).where(
        models.AuthToken.user_id == user.id, models.AuthToken.purpose == "verify_email"))
    if last and now() - last < timedelta(minutes=1):
        raise HTTPException(status_code=429, detail="We just sent one. Check your inbox, or try again in a minute.")
    await _send_verification(session, user)
    return {"sent": True}


# --- Routes: passwords -------------------------------------------------------

@router.post("/forgot-password", status_code=202)
async def forgot_password(payload: EmailIn, request: Request, session: AsyncSession = Depends(get_session)):
    """Always answers the same way, so it can't be used to find out who has an account."""
    email = normalize_email(payload.email)
    user = await session.scalar(select(models.User).where(models.User.email == email))
    if user:
        la = models.LoginAttempt
        recent = await session.scalar(select(func.count()).where(
            la.kind == "reset_request", la.email == email, la.created_at > now() - timedelta(hours=1)))
        session.add(la(kind="reset_request", email=email, ip=client_ip(request)))
        if recent < MAX_RESET_REQUESTS_PER_HOUR:
            # Only the newest link works
            await session.execute(update(models.AuthToken).where(
                models.AuthToken.user_id == user.id, models.AuthToken.purpose == "reset_password",
                models.AuthToken.used_at.is_(None)).values(used_at=now()))
            raw, hashed = new_token()
            session.add(models.AuthToken(user_id=user.id, purpose="reset_password", token_hash=hashed,
                                         expires_at=now() + timedelta(minutes=RESET_MINUTES)))
            await session.commit()
            await emailer.send(user.email, *emailer.reset_password(user.full_name.split(" ")[0], emailer.link(f"/reset-password?token={raw}")))
        else:
            await session.commit()
    return {"sent": True}


@router.post("/reset-password", status_code=204)
async def reset_password(payload: ResetPasswordIn, session: AsyncSession = Depends(get_session)):
    token = await _use_token(session, payload.token, "reset_password")
    user = await session.get(models.User, token.user_id)
    user.password_hash = await run_in_threadpool(password_hash.hash, payload.password)
    user.session_version += 1  # sign out everywhere
    user.email_verified_at = user.email_verified_at or now()  # they just proved they own the inbox
    await session.execute(delete(models.LoginAttempt).where(
        models.LoginAttempt.kind == "login_failed", models.LoginAttempt.email == user.email))
    await session.commit()


@router.post("/change-password", response_model=UserOut)
async def change_password(payload: ChangePasswordIn, response: Response, user: models.User = Depends(signed_in_user),
                          session: AsyncSession = Depends(get_session)):
    valid = await run_in_threadpool(password_hash.verify, payload.current_password, user.password_hash)
    if not valid:
        raise HTTPException(status_code=400, detail="Your current password is incorrect")
    user.password_hash = await run_in_threadpool(password_hash.hash, payload.new_password)
    user.session_version += 1  # other devices are signed out; this one gets a fresh session below
    await session.commit()
    _set_session_cookie(response, user)
    return user_out(user)


# --- Routes: invitations -----------------------------------------------------

async def _open_invitation(session: AsyncSession, raw: str) -> models.Invitation:
    inv = await session.scalar(select(models.Invitation).where(models.Invitation.token_hash == hash_token(raw)))
    if inv is None or inv.accepted_at or inv.revoked_at or inv.expires_at < now():
        raise HTTPException(status_code=400, detail="This invitation is invalid or has expired. Ask for a new one.")
    return inv


@router.get("/invitations/{token}", response_model=InvitationInfo)
async def invitation_info(token: str, session: AsyncSession = Depends(get_session)):
    inv = await _open_invitation(session, token)
    business = await session.get(models.Business, inv.business_id)
    inviter = await session.get(models.User, inv.invited_by_user_id) if inv.invited_by_user_id else None
    return {"email": inv.email, "role": inv.role, "business_name": business.name,
            "invited_by": inviter.full_name if inviter else None}


@router.post("/accept-invitation", response_model=UserOut, status_code=201)
async def accept_invitation(payload: AcceptInvitationIn, response: Response, session: AsyncSession = Depends(get_session)):
    inv = await _open_invitation(session, payload.token)
    if await session.scalar(select(models.User.id).where(models.User.email == inv.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Log in instead.")
    user = models.User(
        business_id=inv.business_id, email=inv.email, full_name=payload.full_name.strip(), role=inv.role,
        password_hash=await run_in_threadpool(password_hash.hash, payload.password),
        email_verified_at=now(),  # the invitation link proves they own the inbox
        last_login_at=now(),
    )
    session.add(user)
    inv.accepted_at = now()
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists. Log in instead.")
    await session.refresh(user, ["business"])
    _set_session_cookie(response, user)
    return user_out(user)
