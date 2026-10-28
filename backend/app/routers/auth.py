"""Signup, login, logout and password reset.

One call to signup creates one user and one outlet. There is no endpoint
to create a second outlet. That is the MVP 1 rule; the documents are still
keyed by outlet_id so a later version can add outlets without a migration.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, model_validator

from app.auth_provider import AuthError, build_auth_provider
from app.deps import current_user, issue_token, load_outlet_bundle
from app.services.audit import write_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    outlet_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=8, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None

    @model_validator(mode="after")
    def identifier(self):
        if not self.email and not (self.phone and self.phone.strip()):
            raise ValueError("Enter an email or a phone number.")
        return self


class LoginBody(BaseModel):
    identifier: str = Field(min_length=3, max_length=200, description="Email or phone")
    password: str = Field(min_length=1, max_length=200)


class ForgotBody(BaseModel):
    identifier: str = Field(min_length=3, max_length=200)


class ResetBody(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    password: str = Field(min_length=8, max_length=200)


def _provider(request: Request):
    return build_auth_provider(request.app.state.repo, request.app.state.settings)


def _auth_error(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/signup", status_code=201, summary="Create one owner and one outlet")
async def signup(body: SignupBody, request: Request):
    try:
        user = await _provider(request).create_account(
            name=body.name,
            outlet_name=body.outlet_name,
            password=body.password,
            email=str(body.email) if body.email else None,
            phone=body.phone,
        )
    except AuthError as exc:
        raise _auth_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await write_audit(
        request.app.state.repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="signup",
        entity_type="account",
        entity_id=user["id"],
        detail={"outlet_id": user["outlet_id"]},
        outcome="recorded",
    )
    token = issue_token(request.app.state.settings, user["id"])
    account = await load_outlet_bundle(request.app.state.repo, user, request.app.state.now())
    return {"token": token, "account": account}


@router.post("/login", summary="Log in with email or phone")
async def login(body: LoginBody, request: Request):
    try:
        user = await _provider(request).authenticate(body.identifier, body.password)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    await write_audit(
        request.app.state.repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="login",
        entity_type="account",
        entity_id=user["id"],
        detail={},
        outcome="recorded",
    )
    token = issue_token(request.app.state.settings, user["id"])
    account = await load_outlet_bundle(request.app.state.repo, user, request.app.state.now())
    return {"token": token, "account": account}


@router.post("/logout", summary="Record a logout. The browser must also drop the token.")
async def logout(request: Request, user: dict = Depends(current_user)):
    await write_audit(
        request.app.state.repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="logout",
        entity_type="account",
        entity_id=user["id"],
        detail={},
        outcome="recorded",
    )
    return {"ok": True}


@router.get("/me", summary="The signed-in owner, outlet, market and mode")
async def me(request: Request, user: dict = Depends(current_user)):
    return await load_outlet_bundle(request.app.state.repo, user, request.app.state.now())


@router.post("/forgot", summary="Start a password reset")
async def forgot(body: ForgotBody, request: Request):
    """Always returns the same sentence.

    In local development the reset token is included so the flow works
    without an email provider. Production must set AUTH_EXPOSE_RESET_TOKEN=false.
    The token is still written to the local outbox either way, and nowhere else.
    """
    token = await _provider(request).start_reset(body.identifier)
    payload = {
        "message": "If an account exists, a reset token has been created. No email was sent.",
    }
    if token and request.app.state.settings.auth_expose_reset_token:
        payload["reset_token"] = token
        payload["dev_note"] = "Shown only because AUTH_EXPOSE_RESET_TOKEN is on. This is the local auth stub."
    return payload


@router.post("/reset", summary="Set a new password with a reset token")
async def reset_password(body: ResetBody, request: Request):
    try:
        user = await _provider(request).complete_reset(body.token, body.password)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    await write_audit(
        request.app.state.repo,
        outlet_id=user["outlet_id"],
        user=user,
        action="reset_access",
        entity_type="account",
        entity_id=user["id"],
        detail={},
        outcome="recorded",
    )
    token = issue_token(request.app.state.settings, user["id"])
    account = await load_outlet_bundle(request.app.state.repo, user, request.app.state.now())
    return {"token": token, "account": account}
