"""Connect with Square: OAuth instead of a pasted access token.

Flow (Square's "code flow", https://developer.squareup.com/docs/oauth-api/overview):
  1. GET /api/pos/square/connect (owner/manager) returns Square's authorize URL with a `state`.
  2. The owner approves on Square, which sends the browser to /api/pos/square/callback?code=...&state=...
     (or ?error=access_denied&state=... when they press Deny).
  3. We swap the code for an access token (30 days) and a refresh token (code flow: reusable, no expiry),
     store both encrypted on a Square POS source, and send the browser back to POS → Automatic.

`state` is a short-lived JWT naming the business and user, plus a random nonce whose hash is kept in the
business's settings until it's used, so a state works once, only for the person who started it, for 10 minutes.

Access tokens are refreshed once they're more than 7 days old (Square's advice), before each import and in
the daily job. If Square refuses the refresh, the source is marked "reconnect" and the owners are notified.

Settings: SQUARE_APP_ID, SQUARE_APP_SECRET, SQUARE_ENVIRONMENT (production | sandbox). Without the first two,
"Connect with Square" says it isn't set up yet and the pasted-token form still works.
"""
import hashlib
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import auth
import models
import pos
import secretbox
from auth import now, require_role
from db import get_session

logger = logging.getLogger(__name__)
router = APIRouter(tags=["pos-sources"])
manager_only = require_role("owner", "manager")

SQUARE_HOSTS = {"production": "https://connect.squareup.com", "sandbox": "https://connect.squareupsandbox.com"}
# PAYMENTS_READ for ListPayments; MERCHANT_PROFILE_READ for the business name and ListLocations
SCOPES = ("PAYMENTS_READ", "MERCHANT_PROFILE_READ")
STATE_MINUTES = 10
REFRESH_WHEN_LEFT = timedelta(days=23)  # tokens last 30 days; refresh once they're a week old
OAUTH_KEYS = ("oauth", "refresh_token", "expires_at", "merchant_id", "merchant_name", "reconnect_needed")


class ReconnectNeeded(Exception):
    """Square no longer accepts this connection: the owner has to press Connect again."""


def app_id() -> str:
    return os.environ.get("SQUARE_APP_ID", "").strip()


def app_secret() -> str:
    return os.environ.get("SQUARE_APP_SECRET", "").strip()


def environment() -> str:
    env = os.environ.get("SQUARE_ENVIRONMENT", "production").strip().lower()
    return env if env in SQUARE_HOSTS else "production"


def configured() -> bool:
    return bool(app_id() and app_secret())


def host(env: Optional[str] = None) -> str:
    return SQUARE_HOSTS[env if env in SQUARE_HOSTS else environment()]


def _app_url() -> str:
    return os.environ.get("APP_URL", "http://localhost:3000").rstrip("/")


def _back(result: str) -> RedirectResponse:
    """Back to POS → Automatic, with the outcome for the screen to show."""
    return RedirectResponse(f"{_app_url()}/?m=pos&t=auto&square={result}", status_code=303)


def _parse_time(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode()).hexdigest()


# --- Talking to Square ----------------------------------------------------------------------

async def _obtain_token(env: str, **grant) -> dict:
    """POST /oauth2/token. Returns Square's response, or raises ReconnectNeeded (refused) / httpx.HTTPError (down)."""
    body = {"client_id": app_id(), "client_secret": app_secret(), **grant}
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"{host(env)}/oauth2/token", json=body, headers={"Content-Type": "application/json"})
    if r.status_code >= 500:
        raise httpx.HTTPError(f"Square returned an error ({r.status_code})")
    data = r.json() if r.status_code < 400 else {}
    if r.status_code >= 400 or not data.get("access_token"):
        raise ReconnectNeeded(f"Square refused the connection ({r.status_code})")
    return data


async def _get(env: str, path: str, token: str) -> Optional[dict]:
    import pos_sources
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{host(env)}{path}", headers={"Authorization": f"Bearer {token}",
                                                            "Square-Version": pos_sources.SQUARE_VERSION})
    return r.json() if r.status_code < 400 else None


def _store_tokens(cfg: dict, data: dict) -> dict:
    cfg["access_token"] = secretbox.seal(data["access_token"])
    if data.get("refresh_token"):
        cfg["refresh_token"] = secretbox.seal(data["refresh_token"])
    cfg["expires_at"] = data.get("expires_at")
    cfg.pop("reconnect_needed", None)
    return cfg


# --- Keeping tokens fresh ---------------------------------------------------------------------

async def mark_reconnect(session, source: models.PosSource, reason: str, at: Optional[datetime] = None) -> None:
    """Flag the source and tell the owners, once a day at most. Caller commits."""
    import autonomy
    at = at or now()
    source.config = {**(source.config or {}), "reconnect_needed": True}
    source.last_status, source.last_message = "reconnect", f"Reconnect Square: {reason}"[:500]
    await autonomy.notify(session, source.business_id, "pos.square_reconnect", "Square needs reconnecting",
                          f"{source.name}: sales can't be imported until you press Connect with Square again.",
                          module="pos", tab="auto", dedupe_key=f"square-reconnect:{source.id}:{at:%Y-%m-%d}")


async def ensure_fresh(session, source: models.PosSource, at: Optional[datetime] = None, force: bool = False) -> None:
    """Refresh a connected Square source's access token if it's due. Pasted tokens are left alone.
    Raises ReconnectNeeded (after flagging the source) when Square refuses. Caller commits."""
    cfg = dict(source.config or {})
    if not cfg.get("oauth"):
        return
    at = at or now()
    expires = _parse_time(cfg.get("expires_at"))
    if not cfg.get("access_token"):
        return  # disconnected on purpose: the import says "Press Connect with Square"
    if not cfg.get("refresh_token"):
        await mark_reconnect(session, source, "Square isn't connected", at)
        raise ReconnectNeeded("Square isn't connected. Press Connect with Square")
    if not force and expires and expires - at > REFRESH_WHEN_LEFT:
        return
    still_valid = expires is not None and expires > at + timedelta(minutes=5)
    if not configured():
        if still_valid:
            return
        await mark_reconnect(session, source, "Square sign-in isn't set up on this server", at)
        raise ReconnectNeeded("Square sign-in isn't set up on this server")
    try:
        refresh = secretbox.unseal(cfg["refresh_token"])
        data = await _obtain_token(cfg.get("environment"), grant_type="refresh_token", refresh_token=refresh)
    except (ReconnectNeeded, secretbox.SecretError) as e:
        await mark_reconnect(session, source, str(e), at)
        raise ReconnectNeeded(f"{e}. Press Connect with Square again")
    except httpx.HTTPError:
        logger.warning("Square token refresh failed for source %s; will retry", source.id)
        if still_valid:
            return
        raise
    source.config = _store_tokens(cfg, data)


async def refresh_due(session, at: Optional[datetime] = None, business_ids: Optional[list] = None) -> int:
    """Daily: refresh every connected Square source whose token is due, enabled or not. Returns how many refreshed."""
    at = at or now()
    q = select(models.PosSource).where(models.PosSource.kind == "square")
    if business_ids is not None:
        q = q.where(models.PosSource.business_id.in_(business_ids))
    done = 0
    for source in (await session.scalars(q)).all():
        cfg = source.config or {}
        if not cfg.get("oauth") or cfg.get("reconnect_needed") or not cfg.get("refresh_token"):
            continue
        expires = _parse_time(cfg.get("expires_at"))
        if expires and expires - at > REFRESH_WHEN_LEFT:
            continue
        try:
            await ensure_fresh(session, source, at)
            done += 1
        except ReconnectNeeded:
            pass
        except Exception:
            logger.exception("Square token refresh failed for source %s", source.id)
            await session.rollback()
            continue
        await session.commit()
    return done


# --- Routes ----------------------------------------------------------------------------------

@router.get("/pos/square/status")
async def square_status(user: models.User = Depends(manager_only)):
    return {"configured": configured(), "environment": environment()}


@router.get("/pos/square/connect")
async def connect(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    if not configured():
        raise HTTPException(status_code=409, detail="Connect with Square isn't set up yet. Paste an access token under Advanced for now.")
    nonce = secrets.token_urlsafe(24)
    expires = now() + timedelta(minutes=STATE_MINUTES)
    state = jwt.encode({"aud": "square-oauth", "sub": str(user.id), "bid": str(user.business_id), "n": nonce,
                        "exp": expires}, auth.JWT_SECRET, algorithm=auth.JWT_ALGORITHM)
    business = await session.get(models.Business, user.business_id)
    settings = dict(business.settings or {})
    pending = {k: v for k, v in (settings.get("square_oauth_states") or {}).items()
               if (_parse_time(v.get("expires")) or now()) > now()}  # drop stale ones
    pending[str(user.id)] = {"hash": _hash(nonce), "expires": expires.isoformat()}
    business.settings = {**settings, "square_oauth_states": pending}
    await session.commit()
    url = f"{host()}/oauth2/authorize?" + urlencode({"client_id": app_id(), "scope": " ".join(SCOPES), "session": "false",
                                                    "state": state})
    return {"url": url}


async def _take_state(session, state: str, cnx_session: Optional[str]):
    """Check the state and use it up. Returns (business, user) or a result code for the redirect."""
    try:
        claims = jwt.decode(state or "", auth.JWT_SECRET, algorithms=[auth.JWT_ALGORITHM], audience="square-oauth")
        user_id, business_id, nonce = uuid.UUID(claims["sub"]), uuid.UUID(claims["bid"]), claims["n"]
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return "expired"
    business = await session.get(models.Business, business_id)
    if business is None:
        return "expired"
    settings = dict(business.settings or {})
    pending = dict(settings.get("square_oauth_states") or {})
    entry = pending.get(str(user_id))
    if not entry or not secrets.compare_digest(entry.get("hash", ""), _hash(nonce)):
        return "expired"  # used already, or replaced by a newer Connect
    pending.pop(str(user_id))
    business.settings = {**settings, "square_oauth_states": pending}
    await session.commit()  # single use, whatever happens next
    try:  # the browser coming back must be the person who started it
        user = await auth.signed_in_user(session=session, cnx_session=cnx_session)
    except HTTPException:
        return "signin"
    if user.id != user_id or user.business_id != business_id or user.role not in ("owner", "manager"):
        return "signin"
    return business, user


@router.get("/pos/square/callback")
async def callback(state: str = "", code: str = "", error: str = "", cnx_session: Optional[str] = Cookie(default=None),
                   session: AsyncSession = Depends(get_session)):
    taken = await _take_state(session, state, cnx_session)
    if isinstance(taken, str):
        return _back(taken)
    business, user = taken
    if error or not code:
        return _back("denied" if error == "access_denied" or not code else "error")
    if not configured():
        return _back("not_setup")
    env = environment()
    try:
        data = await _obtain_token(env, grant_type="authorization_code", code=code)
    except (ReconnectNeeded, httpx.HTTPError, ValueError):
        logger.warning("Square code exchange failed for business %s", business.id)
        return _back("error")
    merchant_id = data.get("merchant_id")
    merchant_name = None
    try:
        me = await _get(env, "/v2/merchants/me", data["access_token"])
        merchant_name = ((me or {}).get("merchant") or {}).get("business_name")
    except httpx.HTTPError:
        pass

    sources = (await session.scalars(select(models.PosSource).where(
        models.PosSource.business_id == business.id, models.PosSource.kind == "square"))).all()
    source = next((s for s in sources if merchant_id and (s.config or {}).get("merchant_id") == merchant_id), None)
    if source is None:
        outlet = await pos._outlet(session, business.id, None)
        source = models.PosSource(id=uuid.uuid4(), business_id=business.id, kind="square", name="Square", outlet_id=outlet.id,
                                  config={}, create_customers=True, enabled=True, created_by_user_id=user.id)
        session.add(source)
    cfg = {k: v for k, v in (source.config or {}).items() if k not in ("access_token", "refresh_token")}
    cfg.update({"oauth": True, "environment": env, "merchant_id": merchant_id, "merchant_name": merchant_name})
    source.config = _store_tokens(cfg, data)
    source.enabled = True
    source.last_status = None
    source.last_message = f"Connected to Square{f' ({merchant_name})' if merchant_name else ''}. Sales import every night, or press Run now."
    await session.commit()
    return _back("connected")


async def _own_square(session, user, source_id) -> models.PosSource:
    s = await session.get(models.PosSource, source_id)
    if s is None or s.business_id != user.business_id or s.kind != "square":
        raise HTTPException(status_code=404, detail="Not found")
    return s


@router.post("/pos/sources/{source_id}/disconnect")
async def disconnect(source_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Revoke our access at Square (for a connected source) and forget the tokens."""
    import pos_sources
    s = await _own_square(session, user, source_id)
    cfg = dict(s.config or {})
    revoked = None
    if cfg.get("oauth") and cfg.get("access_token") and configured():
        try:
            token = secretbox.unseal(cfg["access_token"])
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(f"{host(cfg.get('environment'))}/oauth2/revoke",
                                      json={"client_id": app_id(), "access_token": token},
                                      headers={"Authorization": f"Client {app_secret()}", "Content-Type": "application/json"})
            revoked = r.status_code < 400
        except (httpx.HTTPError, secretbox.SecretError):
            revoked = False
    for k in ("access_token", "refresh_token", "expires_at", "reconnect_needed"):
        cfg.pop(k, None)
    s.config, s.enabled, s.last_status = cfg, False, None
    s.last_message = "Disconnected from Square" + ("" if revoked is not False else
                                                    ". Square couldn't be reached to confirm; you can also remove Cinex360 in Square's App Marketplace settings")
    await session.commit()
    return {"revoked": revoked, "source": pos_sources.source_out(s)}


@router.get("/pos/sources/{source_id}/square/locations")
async def locations(source_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """The merchant's active locations, so the owner can import just one."""
    s = await _own_square(session, user, source_id)
    try:
        await ensure_fresh(session, s)
    except ReconnectNeeded as e:
        await session.commit()
        raise HTTPException(status_code=409, detail=str(e))
    await session.commit()
    if not (s.config or {}).get("access_token"):
        raise HTTPException(status_code=409, detail="Square isn't connected")
    try:
        data = await _get(s.config.get("environment"), "/v2/locations", secretbox.unseal(s.config["access_token"]))
    except (httpx.HTTPError, secretbox.SecretError):
        data = None
    if data is None:
        raise HTTPException(status_code=502, detail="Couldn't load your Square locations")
    return [{"id": loc["id"], "name": loc.get("name") or loc["id"]} for loc in data.get("locations", [])
            if loc.get("status", "ACTIVE") == "ACTIVE"]
