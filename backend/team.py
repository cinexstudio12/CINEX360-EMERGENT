"""Team (members, roles, invitations) and outlet management for a business."""
import uuid
from datetime import datetime, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth import INVITE_DAYS, current_user, new_token, normalize_email, now, require_role
from db import get_session
import emailer
import models

router = APIRouter(tags=["team"])

owner_only = require_role("owner")
owner_or_manager = require_role("owner", "manager")


# --- Schemas -----------------------------------------------------------------

class MemberOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: str
    created_at: datetime
    last_login_at: Optional[datetime]
    is_you: bool


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    invited_by: Optional[str]
    created_at: datetime
    expires_at: datetime


class TeamOut(BaseModel):
    members: List[MemberOut]
    invitations: List[InvitationOut]


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["manager", "staff"]


class RoleIn(BaseModel):
    role: Literal["owner", "manager", "staff"]


class OutletIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    address: Optional[str] = Field(default=None, max_length=300)


class OutletUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    address: Optional[str] = Field(default=None, max_length=300)
    archived: Optional[bool] = None


class OutletOut(BaseModel):
    id: uuid.UUID
    name: str
    address: Optional[str]
    archived: bool
    created_at: datetime


def _outlet_out(o: models.Outlet) -> dict:
    return {"id": o.id, "name": o.name, "address": o.address, "archived": o.archived_at is not None, "created_at": o.created_at}


# --- Team --------------------------------------------------------------------

async def _team(session: AsyncSession, user: models.User) -> dict:
    members = await session.scalars(
        select(models.User).where(models.User.business_id == user.business_id).order_by(models.User.created_at))
    inviter = models.User.__table__.alias("inviter")
    invites = await session.execute(
        select(models.Invitation, inviter.c.full_name)
        .outerjoin(inviter, inviter.c.id == models.Invitation.invited_by_user_id)
        .where(models.Invitation.business_id == user.business_id, models.Invitation.accepted_at.is_(None),
               models.Invitation.revoked_at.is_(None), models.Invitation.expires_at > now())
        .order_by(models.Invitation.created_at.desc())
    )
    return {
        "members": [
            {"id": m.id, "full_name": m.full_name, "email": m.email, "role": m.role, "created_at": m.created_at,
             "last_login_at": m.last_login_at, "is_you": m.id == user.id}
            for m in members
        ],
        "invitations": [
            {"id": i.id, "email": i.email, "role": i.role, "invited_by": name, "created_at": i.created_at, "expires_at": i.expires_at}
            for i, name in invites
        ],
    }


async def _member(session: AsyncSession, user: models.User, member_id: uuid.UUID) -> models.User:
    member = await session.scalar(select(models.User).where(
        models.User.id == member_id, models.User.business_id == user.business_id))
    if member is None:
        raise HTTPException(status_code=404, detail="Team member not found")
    return member


@router.get("/team", response_model=TeamOut)
async def get_team(user: models.User = Depends(owner_or_manager), session: AsyncSession = Depends(get_session)):
    return await _team(session, user)


@router.post("/team/invitations", response_model=TeamOut, status_code=201)
async def invite(payload: InviteIn, user: models.User = Depends(owner_only), session: AsyncSession = Depends(get_session)):
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Confirm your own email address before inviting people")
    email = normalize_email(payload.email)
    if await session.scalar(select(models.User.id).where(models.User.email == email)):
        raise HTTPException(status_code=409, detail="This person already has a Cinex360 account")
    # Re-inviting replaces any earlier pending invitation for the same email
    await session.execute(update(models.Invitation).where(
        models.Invitation.business_id == user.business_id, models.Invitation.email == email,
        models.Invitation.accepted_at.is_(None), models.Invitation.revoked_at.is_(None)).values(revoked_at=now()))
    raw, hashed = new_token()
    session.add(models.Invitation(
        business_id=user.business_id, email=email, role=payload.role, token_hash=hashed,
        invited_by_user_id=user.id, expires_at=now() + timedelta(days=INVITE_DAYS),
    ))
    await session.commit()
    await emailer.send(email, *emailer.invitation(user.full_name, user.business.name, payload.role,
                                                  emailer.link(f"/accept-invite?token={raw}")))
    return await _team(session, user)


@router.delete("/team/invitations/{invitation_id}", response_model=TeamOut)
async def revoke_invitation(invitation_id: uuid.UUID, user: models.User = Depends(owner_only), session: AsyncSession = Depends(get_session)):
    inv = await session.scalar(select(models.Invitation).where(
        models.Invitation.id == invitation_id, models.Invitation.business_id == user.business_id))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    inv.revoked_at = inv.revoked_at or now()
    await session.commit()
    return await _team(session, user)


@router.patch("/team/members/{member_id}", response_model=TeamOut)
async def change_role(member_id: uuid.UUID, payload: RoleIn, user: models.User = Depends(owner_only), session: AsyncSession = Depends(get_session)):
    member = await _member(session, user, member_id)
    if member.id == user.id:
        raise HTTPException(status_code=400, detail="You can't change your own role")
    member.role = payload.role
    await session.commit()
    return await _team(session, user)


@router.delete("/team/members/{member_id}", response_model=TeamOut)
async def remove_member(member_id: uuid.UUID, user: models.User = Depends(owner_only), session: AsyncSession = Depends(get_session)):
    """Removing a member deletes their account, which also ends all their sessions."""
    member = await _member(session, user, member_id)
    if member.id == user.id:
        raise HTTPException(status_code=400, detail="You can't remove yourself")
    await session.delete(member)
    await session.commit()
    return await _team(session, user)


# --- Outlets -----------------------------------------------------------------

async def _outlet(session: AsyncSession, user: models.User, outlet_id: uuid.UUID) -> models.Outlet:
    outlet = await session.scalar(select(models.Outlet).where(
        models.Outlet.id == outlet_id, models.Outlet.business_id == user.business_id))
    if outlet is None:
        raise HTTPException(status_code=404, detail="Outlet not found")
    return outlet


@router.get("/outlets", response_model=List[OutletOut])
async def list_outlets(include_archived: bool = False, user: models.User = Depends(current_user),
                       session: AsyncSession = Depends(get_session)):
    q = select(models.Outlet).where(models.Outlet.business_id == user.business_id)
    if not include_archived:
        q = q.where(models.Outlet.archived_at.is_(None))
    return [_outlet_out(o) for o in await session.scalars(q.order_by(models.Outlet.created_at))]


@router.post("/outlets", response_model=OutletOut, status_code=201)
async def add_outlet(payload: OutletIn, user: models.User = Depends(owner_or_manager), session: AsyncSession = Depends(get_session)):
    outlet = models.Outlet(business_id=user.business_id, name=payload.name.strip(),
                           address=(payload.address or "").strip() or None)
    session.add(outlet)
    await session.commit()
    await session.refresh(outlet)
    return _outlet_out(outlet)


@router.patch("/outlets/{outlet_id}", response_model=OutletOut)
async def update_outlet(outlet_id: uuid.UUID, payload: OutletUpdate, user: models.User = Depends(owner_or_manager),
                        session: AsyncSession = Depends(get_session)):
    outlet = await _outlet(session, user, outlet_id)
    if payload.name is not None:
        outlet.name = payload.name.strip()
    if "address" in payload.model_fields_set:
        outlet.address = (payload.address or "").strip() or None
    if payload.archived is True and outlet.archived_at is None:
        active = await session.scalar(select(func.count()).where(
            models.Outlet.business_id == user.business_id, models.Outlet.archived_at.is_(None)))
        if active <= 1:
            raise HTTPException(status_code=400, detail="You can't archive your only active outlet")
        outlet.archived_at = now()
    elif payload.archived is False:
        outlet.archived_at = None
    await session.commit()
    return _outlet_out(outlet)
