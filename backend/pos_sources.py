"""Automatic POS imports, so nobody has to upload a file every day.

  url     A link to the POS export (e.g. a Google Sheet published as CSV, a Dropbox link), fetched daily.
  email   The POS emails its daily report to pos-<token>@<INBOUND_EMAIL_DOMAIN>. An inbound email service
          (Postmark, Mailgun, SendGrid...) posts it to /api/webhooks/inbound-email.
  square  Square's Payments API, read daily. Connected with "Connect with Square" (OAuth, square_oauth.py), or
          with an access token pasted from Square's Developer Dashboard (Advanced).

Files are read with the column layout saved the first time that file layout was imported by hand
(POS → Import a file, with "remember this layout" ticked). A file with an unknown layout is staged
and the source is marked "needs_mapping", so the owner maps it once in the app.
Bills already imported are skipped, so fetching the same file twice is harmless."""
import base64
import hmac
import ipaddress
import logging
import os
import secrets
import socket
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Literal, Optional
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from db import get_session
import models
import pos
import pos_profile
import secretbox
import square_oauth

logger = logging.getLogger(__name__)
router = APIRouter(tags=["pos-sources"])
manager_only = require_role("owner", "manager")

MAX_BYTES = 10_000_000
SQUARE_HOSTS = square_oauth.SQUARE_HOSTS
SQUARE_VERSION = "2024-10-17"
FILE_TYPES = (".csv", ".xlsx", ".xls", ".txt")


class SourceError(Exception):
    pass


def inbound_domain() -> str:
    return os.environ.get("INBOUND_EMAIL_DOMAIN", "import.cinex360.local")


def inbound_address(token: str) -> str:
    return f"pos-{token}@{inbound_domain()}"


# --- Fetching a file link safely ----------------------------------------------------

def check_public_url(url: str) -> None:
    """Only fetch http(s) links to public addresses, so a link can't reach internal services."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise SourceError("The link must start with http:// or https://")
    if os.environ.get("ALLOW_PRIVATE_IMPORT_URLS", "false").lower() == "true":
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except socket.gaierror:
        raise SourceError("Couldn't find that web address")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise SourceError("That link points to a private network address")


async def fetch_url(url: str) -> tuple[str, bytes]:
    check_public_url(url)
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
        for _ in range(5):  # follow redirects ourselves, checking each hop
            r = await client.get(url)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = str(r.url.join(r.headers["location"]))
                check_public_url(url)
                continue
            break
    if r.status_code >= 400:
        raise SourceError(f"The link returned an error ({r.status_code})")
    if len(r.content) > MAX_BYTES:
        raise SourceError("The file is larger than 10 MB")
    name = urlparse(url).path.rsplit("/", 1)[-1] or "export.csv"
    if "csv" in r.headers.get("content-type", "") and not name.lower().endswith(".csv"):
        name += ".csv"
    return name, r.content


# --- Importing a file with its saved layout -------------------------------------------

def _actor(source: models.PosSource):
    """commit_bills records who imported; for automatic imports it's whoever set the source up."""
    return SimpleNamespace(business_id=source.business_id, id=source.created_by_user_id)


async def import_file(session, source: models.PosSource, filename: str, data: bytes) -> dict:
    """Import one file. Returns {"status", "message", ...}. Caller commits."""
    try:
        file_format, table = pos_profile.read_table(data, filename)
        headers, rows, skipped = pos_profile.split_table(table)
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    if not rows:
        return {"status": "no_new", "message": "The file had no rows"}
    fp = pos_profile.fingerprint(headers)
    layout = await session.scalar(select(models.PosImportLayout).where(
        models.PosImportLayout.business_id == source.business_id, models.PosImportLayout.fingerprint == fp))
    if layout is None:
        staged = models.PosImportFile(business_id=source.business_id, filename=filename, file_format=file_format,
                                      fingerprint=fp, headers=headers, rows=rows[:pos_profile.MAX_ROWS], skipped=skipped,
                                      created_by_user_id=source.created_by_user_id)
        session.add(staged)
        return {"status": "needs_mapping", "message": f"New file layout: import {filename} once by hand (POS → Import a file) "
                                                     "and tick 'remember this layout'. Later files will then import automatically."}
    outlet = await session.get(models.Outlet, source.outlet_id)
    saved = layout.mapping
    try:
        bills, errors, warnings = pos_profile.interpret(headers, rows, saved["mapping"], saved.get("options", {}),
                                                        ZoneInfo(outlet.timezone), None, datetime.now(timezone.utc) + timedelta(days=1))
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    result = await pos.commit_bills(session, _actor(source), outlet, bills, kind="csv", filename=f"{source.name}: {filename}",
                                    rows_total=len(rows), errors=errors, warnings=warnings, create_customers=source.create_customers)
    return _summary(result)


def _summary(result: dict) -> dict:
    n = result["imported"]
    msg = (f"{n} new bill{'s' if n != 1 else ''} (S${result['revenue']:,.2f})" if n else "No new bills") + \
          (f", {result['duplicates']} already imported" if result["duplicates"] else "") + \
          (f", {result['error_count']} rows skipped" if result["error_count"] else "")
    return {"status": "ok" if n else "no_new", "message": msg, "imported": n, "revenue": result["revenue"],
            "import_id": result["import_id"]}


# --- Square ---------------------------------------------------------------------------------

def square_bills(payments: list, tz) -> list:
    """Square payments -> bills in the importer's shape. Refunds are taken off; failed payments skipped."""
    bills = []
    for p in payments:
        if p.get("status") != "COMPLETED":
            continue
        paid = Decimal(p.get("amount_money", {}).get("amount", 0)) - Decimal(p.get("refunded_money", {}).get("amount", 0))
        bills.append({
            "rows": [], "visited_at": datetime.fromisoformat(p["created_at"].replace("Z", "+00:00")),
            "amount": (paid / 100).quantize(Decimal("0.01")), "bill_ref": p.get("receipt_number") or p["id"][:20],
            "phone": None, "email": (p.get("buyer_email_address") or "").lower() or None,
            "customer_ref": p.get("customer_id"), "customer_name": None, "party_size": None,
            "payment_method": (p.get("source_type") or "").lower() or None, "items": None,
            "dedupe_key": f"square:{p['id']}"[:80],
        })
    return bills


async def fetch_square(config: dict, since: datetime, until: datetime) -> list:
    host = SQUARE_HOSTS.get(config.get("environment", "production"))
    if not config.get("access_token"):
        raise SourceError("Press Connect with Square" if config.get("oauth") else "Add the Square access token")
    params = {"begin_time": since.isoformat(), "end_time": until.isoformat(), "sort_order": "ASC", "limit": 100}
    if config.get("location_id"):
        params["location_id"] = config["location_id"]
    try:
        token = secretbox.unseal(config["access_token"])
    except secretbox.SecretError:
        raise SourceError("The saved Square access token can't be read. Paste it again")
    headers = {"Authorization": f"Bearer {token}", "Square-Version": SQUARE_VERSION}
    out = []
    async with httpx.AsyncClient(timeout=30) as client:
        for _ in range(50):  # up to 5,000 payments per run
            r = await client.get(f"{host}/v2/payments", params=params, headers=headers)
            if r.status_code == 401:
                if config.get("oauth"):
                    raise square_oauth.ReconnectNeeded("Square no longer accepts the connection")
                raise SourceError("Square rejected the access token")
            if r.status_code >= 400:
                raise SourceError(f"Square returned an error ({r.status_code})")
            data = r.json()
            out += data.get("payments", [])
            if not data.get("cursor"):
                break
            params["cursor"] = data["cursor"]
    return out


async def import_square(session, source: models.PosSource, at: Optional[datetime] = None) -> dict:
    at = at or now()
    since = (source.last_run_at or at - timedelta(days=30)) - timedelta(hours=12)  # overlap; duplicates are skipped
    await square_oauth.ensure_fresh(session, source, at)
    try:
        payments = await fetch_square(source.config, since, at)
    except square_oauth.ReconnectNeeded as e:
        await square_oauth.mark_reconnect(session, source, str(e), at)
        raise
    outlet = await session.get(models.Outlet, source.outlet_id)
    bills = square_bills(payments, ZoneInfo(outlet.timezone))
    if not bills:
        return {"status": "no_new", "message": "No new Square payments"}
    result = await pos.commit_bills(session, _actor(source), outlet, bills, kind="api", filename=f"{source.name}: Square",
                                    rows_total=len(payments), errors=[], warnings=[], create_customers=source.create_customers)
    return _summary(result)


# --- Running a source ---------------------------------------------------------------------

async def run_source(session, source: models.PosSource, at: Optional[datetime] = None) -> dict:
    try:
        if source.kind == "url":
            name, data = await fetch_url(source.config.get("url", ""))
            out = await import_file(session, source, name, data)
        elif source.kind == "square":
            out = await import_square(session, source, at)
        else:
            return {"status": source.last_status, "message": "Emailed reports are imported when they arrive"}
    except square_oauth.ReconnectNeeded as e:
        out = {"status": "reconnect", "message": f"Reconnect Square: {e}"}
    except (SourceError, httpx.HTTPError) as e:
        out = {"status": "error", "message": str(e) or e.__class__.__name__}
    source.last_run_at, source.last_status, source.last_message = at or now(), out["status"], out["message"][:500]
    return out


async def run_due(session, at: Optional[datetime] = None, business_ids: Optional[list] = None) -> int:
    """Daily: fetch each enabled link and API source not run in the last 20 hours."""
    at = at or now()
    await square_oauth.refresh_due(session, at, business_ids)  # keeps Square tokens alive, even for sources turned off
    s = models.PosSource
    q = select(s).where(s.enabled.is_(True), s.kind.in_(("url", "square")))         .where((s.last_run_at.is_(None)) | (s.last_run_at < at - timedelta(hours=20)))
    if business_ids is not None:
        q = q.where(s.business_id.in_(business_ids))
    due = (await session.scalars(q)).all()
    for source in due:
        try:
            await run_source(session, source, at)
            await session.commit()
        except Exception:
            logger.exception("POS source %s failed", source.id)
            await session.rollback()
    return len(due)


# --- Routes ---------------------------------------------------------------------------------

class SquareConfig(BaseModel):
    access_token: Optional[str] = Field(default=None, max_length=300)  # empty keeps the saved one
    location_id: Optional[str] = Field(default=None, max_length=60)
    environment: Literal["production", "sandbox"] = "production"


class SourceIn(BaseModel):
    kind: Literal[models.POS_SOURCE_KINDS]  # type: ignore[valid-type]
    name: str = Field(min_length=1, max_length=120)
    outlet_id: Optional[uuid.UUID] = None
    url: Optional[str] = Field(default=None, max_length=1000)
    square: Optional[SquareConfig] = None
    create_customers: bool = True
    enabled: bool = True


def source_out(s: models.PosSource) -> dict:
    cfg = dict(s.config or {})
    if "access_token" in cfg or cfg.get("oauth"):
        cfg["access_token_set"] = bool(cfg.pop("access_token", None))
    if "refresh_token" in cfg:
        cfg["refresh_token_set"] = bool(cfg.pop("refresh_token"))
    return {"id": s.id, "kind": s.kind, "name": s.name, "outlet_id": s.outlet_id, "config": cfg, "enabled": s.enabled,
            "create_customers": s.create_customers, "email_address": inbound_address(s.inbound_token) if s.inbound_token else None,
            "last_run_at": s.last_run_at, "last_status": s.last_status, "last_message": s.last_message, "created_at": s.created_at}


async def _outlet_id(session, business_id, outlet_id):
    o = await pos._outlet(session, business_id, outlet_id)
    return o.id


def _config(payload: SourceIn, current: dict) -> dict:
    if payload.kind == "url":
        if not payload.url:
            raise HTTPException(status_code=422, detail="Paste the link to the export file")
        try:
            u = urlparse(payload.url)
            if u.scheme not in ("http", "https") or not u.hostname:
                raise SourceError("The link must start with http:// or https://")
        except SourceError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return {"url": payload.url}
    if payload.kind == "square":
        sq = payload.square or SquareConfig()
        cfg = dict(current)
        cfg["location_id"] = sq.location_id or None
        if sq.access_token:  # a pasted token replaces a Square connection
            for k in square_oauth.OAUTH_KEYS:
                cfg.pop(k, None)
            cfg["access_token"] = secretbox.seal(sq.access_token)
        if not cfg.get("oauth"):  # a connected source stays on the server's Square environment
            cfg["environment"] = sq.environment
        if not cfg.get("access_token") and not cfg.get("oauth"):
            raise HTTPException(status_code=422, detail="Add the Square access token")
        return cfg
    return {}


async def _source(session, user, source_id) -> models.PosSource:
    s = await session.get(models.PosSource, source_id)
    if s is None or s.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Not found")
    return s


@router.get("/pos/sources")
async def list_sources(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    rows = await session.scalars(select(models.PosSource).where(models.PosSource.business_id == user.business_id)
                                 .order_by(models.PosSource.created_at))
    return [source_out(s) for s in rows]


@router.post("/pos/sources", status_code=201)
async def create_source(payload: SourceIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    s = models.PosSource(id=uuid.uuid4(), business_id=user.business_id, kind=payload.kind, name=payload.name,
                         outlet_id=await _outlet_id(session, user.business_id, payload.outlet_id), config=_config(payload, {}),
                         create_customers=payload.create_customers, enabled=payload.enabled, created_by_user_id=user.id,
                         inbound_token=secrets.token_hex(10) if payload.kind == "email" else None)
    session.add(s)
    await session.commit()
    await session.refresh(s)
    return source_out(s)


@router.put("/pos/sources/{source_id}")
async def update_source(source_id: uuid.UUID, payload: SourceIn, user: models.User = Depends(manager_only),
                        session: AsyncSession = Depends(get_session)):
    s = await _source(session, user, source_id)
    if payload.kind != s.kind:
        raise HTTPException(status_code=422, detail="The kind of source can't be changed")
    s.name, s.enabled, s.create_customers = payload.name, payload.enabled, payload.create_customers
    s.outlet_id = await _outlet_id(session, user.business_id, payload.outlet_id)
    s.config = _config(payload, s.config or {})
    await session.commit()
    return source_out(s)


@router.delete("/pos/sources/{source_id}", status_code=204)
async def delete_source(source_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    await session.delete(await _source(session, user, source_id))
    await session.commit()


@router.post("/pos/sources/{source_id}/run")
async def run_now(source_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    s = await _source(session, user, source_id)
    out = await run_source(session, s)
    await session.commit()
    return {**out, "source": source_out(s)}


# --- Inbound email ---------------------------------------------------------------------------

def _field(d: dict, *names):
    for n in names:
        if d.get(n) not in (None, ""):
            return d[n]
    return None


@router.post("/webhooks/inbound-email")
async def inbound_email(request: Request, x_inbound_secret: str = Header(default=""), session: AsyncSession = Depends(get_session)):
    """An emailed POS report. Accepts Postmark-style JSON ("To", "Attachments": [{"Name", "Content"}])
    and the same with lower-case keys. Every recipient address is checked for a pos-<token>@ address."""
    expected = os.environ.get("INBOUND_EMAIL_SECRET")
    if not expected or not hmac.compare_digest(x_inbound_secret, expected):
        raise HTTPException(status_code=403, detail="Forbidden")
    data = await request.json()
    to = str(_field(data, "To", "to", "recipient") or "")
    tokens = [part.split("@")[0][4:] for part in to.replace(",", " ").replace("<", " ").replace(">", " ").split()
              if part.lower().startswith("pos-") and "@" in part]
    if not tokens:
        return {"handled": 0, "reason": "no import address"}
    source = await session.scalar(select(models.PosSource).where(models.PosSource.inbound_token.in_(tokens),
                                                                 models.PosSource.kind == "email"))
    if source is None or not source.enabled:
        return {"handled": 0, "reason": "unknown or turned off"}
    results = []
    for att in _field(data, "Attachments", "attachments") or []:
        name = str(_field(att, "Name", "filename", "name") or "")
        if not name.lower().endswith(FILE_TYPES):
            continue
        try:
            content = base64.b64decode(_field(att, "Content", "content") or "")
        except ValueError:
            continue
        if len(content) > MAX_BYTES:
            results.append({"status": "error", "message": f"{name} is larger than 10 MB"})
            continue
        results.append(await import_file(session, source, name, content))
    if not results:
        results = [{"status": "error", "message": "The email had no CSV or Excel attachment"}]
    last = next((r for r in results if r["status"] in ("error", "needs_mapping")), results[-1])
    source.last_run_at, source.last_status = now(), last["status"]
    source.last_message = "; ".join(r["message"] for r in results)[:500]
    await session.commit()
    return {"handled": len(results), "results": [{k: v for k, v in r.items() if k != "import_id"} for r in results]}


# --- What's connected ----------------------------------------------------------------------

@router.get("/integrations/status")
async def integrations_status(user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Which services are connected, for the Integrations page. No secrets are returned."""
    import messaging
    import wifi
    sources = (await session.scalars(select(models.PosSource).where(models.PosSource.business_id == user.business_id))).all()
    cfg = wifi.wifi_settings(user.business)
    wa = (user.business.settings or {}).get("whatsapp", {})
    return {
        "messaging": {
            "whatsapp": {"provider": messaging.WHATSAPP_PROVIDER, "live": messaging.WHATSAPP_PROVIDER != "log",
                         "opt_in_number": wa.get("number"), "webhook_connected": bool(wa.get("phone_number_id"))},
            "sms": {"provider": messaging.SMS_PROVIDER, "live": messaging.SMS_PROVIDER != "log"},
            "email": {"provider": "smtp", "live": bool(os.environ.get("SMTP_HOST"))},
        },
        "pos": {"sources": [source_out(x) for x in sources],
                "inbound_email_ready": bool(os.environ.get("INBOUND_EMAIL_SECRET"))},
        "wifi": {"enabled": cfg["enabled"], "brand": cfg["brand"]},
        "scheduler": {"in_process": os.environ.get("JOBS_ENABLED", "true").lower() == "true",
                      "external_trigger": bool(os.environ.get("JOBS_TOKEN"))},
    }
