"""Auth provider seam.

The spec asks for a managed provider (Clerk, Supabase, or similar — not
chosen yet). Sprint 1 ships LocalDevAuthProvider so signup, login, logout
and password reset work on a phone with no third-party account.

The HTTP routes talk to this class. Swapping the provider later should not
require a new data model: users still belong to one outlet_id.

Reset mail is not sent. The log email provider writes an outbox row. When
AUTH_EXPOSE_RESET_TOKEN is true (the local default) the reset token is also
returned to the browser so the flow can be completed without reading the
outbox file.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import timedelta

from app.services.clock import utcnow
from app.services.passwords import hash_password, verify_password
from app.services.phones import normalize_phone


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now_iso() -> str:
    return utcnow().isoformat()


def public_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user.get("email"),
        "phone": user.get("phone"),
        "outlet_id": user["outlet_id"],
    }


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LocalDevAuthProvider:
    name = "local"

    def __init__(self, repo, settings):
        self.repo = repo
        self.settings = settings

    async def _find_identifier(self, email: str | None, phone: str | None) -> dict | None:
        if email:
            found = await self.repo.find_one("users", {"email": email.lower()})
            if found:
                return found
        if phone:
            return await self.repo.find_one("users", {"phone": phone})
        return None

    async def create_account(self, *, name: str, outlet_name: str, password: str, email: str | None, phone: str | None) -> dict:
        from app.services.market import empty_config
        from app import reference

        email_norm = email.lower() if email else None
        phone_norm = normalize_phone(phone) if phone else None
        if await self._find_identifier(email_norm, None):
            raise AuthError("An account with that email already exists.", 409)
        if phone_norm and await self._find_identifier(None, phone_norm):
            raise AuthError("An account with that phone number already exists.", 409)

        user_id = str(uuid.uuid4())
        outlet_id = str(uuid.uuid4())
        now = _now_iso()
        outlet = {
            "id": outlet_id,
            "owner_user_id": user_id,
            "name": outlet_name.strip(),
            "created_at": now,
        }
        config = {"outlet_id": outlet_id, **empty_config()}
        policy = reference.guardrail_file()
        settings_doc = {
            "outlet_id": outlet_id,
            "mode": "copilot",
            "paused": False,
            "max_discount_pct": None,
            "banned_words": [],
            "banned_claims": list(policy.get("starter_banned_claims") or []),
            "posting_hours": None,
            "updated_at": now,
        }
        onboarding = {"outlet_id": outlet_id, "answers": {}, "updated_at": now, "completed_at": None}
        user = {
            "id": user_id,
            "name": name.strip(),
            "email": email_norm,
            "phone": phone_norm,
            "password_hash": hash_password(password),
            "outlet_id": outlet_id,
            "reset_token_hash": None,
            "reset_token_expires": None,
            "created_at": now,
        }
        # Outlet first so a user row never points at a missing outlet.
        await self.repo.insert("outlets", outlet)
        await self.repo.insert("outlet_configs", config)
        await self.repo.insert("outlet_settings", settings_doc)
        await self.repo.insert("onboarding", onboarding)
        await self.repo.insert("users", user)
        return user

    async def authenticate(self, identifier: str, password: str) -> dict:
        ident = identifier.strip()
        email = ident.lower() if "@" in ident else None
        phone = None
        if email is None:
            try:
                phone = normalize_phone(ident)
            except ValueError as exc:
                raise AuthError("Email or phone, and password, did not match.", 401) from exc
        user = await self._find_identifier(email, phone)
        if not user or not verify_password(password, user.get("password_hash") or ""):
            raise AuthError("Email or phone, and password, did not match.", 401)
        return user

    async def start_reset(self, identifier: str) -> str | None:
        """Create a reset token. Returns the raw token only when the account exists.

        The router decides whether the browser is allowed to see it.
        """
        ident = identifier.strip()
        email = ident.lower() if "@" in ident else None
        phone = None
        if email is None:
            try:
                phone = normalize_phone(ident)
            except ValueError:
                return None
        user = await self._find_identifier(email, phone)
        if not user:
            return None
        token = secrets.token_urlsafe(32)
        expires = (utcnow() + timedelta(hours=1)).isoformat()
        await self.repo.update_one(
            "users",
            {"id": user["id"]},
            {"reset_token_hash": _token_hash(token), "reset_token_expires": expires},
        )
        await self.repo.insert(
            "email_outbox",
            {
                "id": str(uuid.uuid4()),
                "outlet_id": user["outlet_id"],
                "to": user.get("email") or user.get("phone"),
                "subject": "Reset your CINEX360 access",
                "body": (
                    "This is the local email outbox. No message was sent. "
                    f"Reset token (valid for one hour): {token}"
                ),
                "created_at": _now_iso(),
                "provider": "log",
            },
        )
        return token

    async def complete_reset(self, token: str, new_password: str) -> dict:
        if not token or len(new_password) < 8:
            raise AuthError("Enter the reset token and a password of at least 8 characters.")
        user = await self.repo.find_one("users", {"reset_token_hash": _token_hash(token.strip())})
        if not user:
            raise AuthError("This reset link is not valid. Request a new one.")
        expires = user.get("reset_token_expires")
        if not expires or expires < _now_iso():
            raise AuthError("This reset link has expired. Request a new one.")
        updated = await self.repo.update_one(
            "users",
            {"id": user["id"]},
            {
                "password_hash": hash_password(new_password),
                "reset_token_hash": None,
                "reset_token_expires": None,
            },
        )
        return updated or user


def build_auth_provider(repo, settings) -> LocalDevAuthProvider:
    if settings.auth_provider != "local":
        raise RuntimeError(
            f"AUTH_PROVIDER={settings.auth_provider} is not implemented. "
            "Use AUTH_PROVIDER=local until a managed provider is chosen."
        )
    return LocalDevAuthProvider(repo, settings)
