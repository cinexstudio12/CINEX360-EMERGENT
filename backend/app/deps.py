"""Request dependencies.

The outlet id always comes from the logged-in user. Routes do not take an
outlet id in the URL, so one account cannot read another outlet by guessing
an id. When multi-outlet arrives, this is the function that should check
membership instead.
"""

from __future__ import annotations

from fastapi import HTTPException, Request
import jwt

from app.auth_provider import public_user


def _token_from_header(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Log in to continue.")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Log in to continue.")
    return token


async def current_user(request: Request) -> dict:
    token = _token_from_header(request.headers.get("authorization"))
    settings = request.app.state.settings
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Your session has expired. Log in again.")
    user = await request.app.state.repo.find_one("users", {"id": payload.get("sub")})
    if not user:
        raise HTTPException(status_code=401, detail="Your session has expired. Log in again.")
    return user


def issue_token(settings, user_id: str) -> str:
    from datetime import timedelta

    from app.services.clock import utcnow

    now = utcnow()
    payload = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(hours=settings.jwt_expire_hours),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return token if isinstance(token, str) else token.decode("utf-8")


async def load_outlet_bundle(repo, user: dict, now) -> dict:
    """The shell's bootstrap payload. Scoped to this user's outlet only."""
    from app import reference
    from app.services.market import as_of_date, summarize
    from app.services.onboarding import next_step

    outlet = await repo.find_one("outlets", {"id": user["outlet_id"]})
    config = await repo.find_one("outlet_configs", {"outlet_id": user["outlet_id"]}) or {}
    settings_doc = await repo.find_one("outlet_settings", {"outlet_id": user["outlet_id"]}) or {}
    profile = await repo.find_one("onboarding", {"outlet_id": user["outlet_id"]}) or {"answers": {}}
    step = next_step(profile.get("answers") or {})
    on_date, basis = as_of_date(now, config.get("timezone"))
    resolved = summarize(
        config,
        connectors=reference.pos_connectors(),
        cards=reference.rate_cards(),
        sets=reference.festival_sets(),
        on_date=on_date,
        date_basis=basis,
    )
    return {
        "user": public_user(user),
        "outlet": {"id": outlet["id"], "name": outlet["name"], "created_at": outlet["created_at"]} if outlet else None,
        "market": _public_market(config),
        "resolved_market": resolved,
        "settings": _public_settings(settings_doc),
        "onboarding_complete": step == "done",
        "next_onboarding_step": step,
    }


def _public_market(config: dict) -> dict:
    keys = (
        "preset_id",
        "country",
        "currency",
        "timezone",
        "language",
        "tone",
        "date_order",
        "festival_set_id",
        "pos_connector",
        "whatsapp_rate_market",
    )
    return {key: config.get(key) for key in keys}


def _public_settings(doc: dict) -> dict:
    return {
        "mode": doc.get("mode") or "copilot",
        "paused": bool(doc.get("paused")),
        "max_discount_pct": doc.get("max_discount_pct"),
        "banned_words": list(doc.get("banned_words") or []),
        "banned_claims": list(doc.get("banned_claims") or []),
        "posting_hours": doc.get("posting_hours"),
    }
