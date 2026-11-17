"""Guest WiFi sign-up (captive portal / splash page).

The restaurant's access points send new guests to /wifi/<slug> with the device's details in the URL.
The guest enters a phone number or email (checked with a one-time code), and can separately tick
marketing consent; WiFi access never depends on it (PDPA). We then record the customer and a visit,
and tell the WiFi system to let the device online:

  generic  the browser is sent to the gateway's own "grant" URL (OpenNDS, MikroTik, many others)
  unifi    Ubiquiti UniFi controller API: authorize-guest
  omada    TP-Link Omada controller: external portal auth

Controller passwords sit in the business settings for now; see GO_LIVE.md (move to Secret Manager)."""
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import timedelta
from typing import List, Literal, Optional
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import auth
from auth import client_ip, now, require_role
from capture import (_business, _limit, _merge, deliver_voucher, find_or_create_customer, record_consents,
                     settings_of, today_sg)
from crm import normalize_phone
from db import get_session
import messaging
import models
import offers
import secretbox

logger = logging.getLogger(__name__)
router = APIRouter(tags=["wifi"])
manager_only = require_role("owner", "manager")

CODE_MINUTES = 10
MAX_CODE_ATTEMPTS = 5
BRANDS = ("generic", "unifi", "omada")

DEFAULTS = {
    "enabled": False, "brand": "generic", "require_code": True, "session_minutes": 240, "outlet_id": None,
    "network_name": None, "success_url": None, "terms": "Free WiFi for customers. Please use it fairly.",
    "generic": {"grant_url": None},
    "unifi": {"controller_url": None, "site": "default", "username": None, "password": None, "unifi_os": True, "verify_tls": False},
    "omada": {"controller_url": None, "omadac_id": None, "site": None, "username": None, "password": None, "verify_tls": False},
}
SECRETS = ("password",)


class WifiError(Exception):
    pass


def wifi_settings(b: models.Business) -> dict:
    """The business's WiFi settings, with controller passwords decrypted."""
    cfg = _merge(DEFAULTS, (b.settings or {}).get("wifi", {}))
    for brand in ("unifi", "omada"):
        try:
            cfg[brand]["password"] = secretbox.unseal(cfg[brand].get("password"))
        except secretbox.SecretError:
            logger.error("WiFi controller password for business %s can't be decrypted", b.id)
            cfg[brand]["password"] = None  # shows as not saved, so the owner re-enters it
    return cfg


def hash_code(login_id: uuid.UUID, code: str) -> str:
    return hmac.new(auth.JWT_SECRET.encode(), f"wifi:{login_id}:{code}".encode(), hashlib.sha256).hexdigest()


def public_settings(cfg: dict) -> dict:
    """Settings for the workspace, with passwords replaced by whether one is saved."""
    out = _merge(cfg, {})
    for brand in ("unifi", "omada"):
        out[brand]["password_set"] = bool(out[brand].pop("password", None))
    return out


# --- Connectors ------------------------------------------------------------------

def generic_redirect(cfg: dict, device: dict, minutes: int) -> Optional[str]:
    """Fill the gateway's grant URL, e.g. http://192.168.1.1:2050/opennds_auth/?tok={token}&redir={redirect_url}"""
    tpl = cfg["generic"].get("grant_url")
    if not tpl:
        return None
    values = {k: quote(str(device.get(k) or ""), safe="") for k in ("mac", "ap", "ssid", "token", "gateway", "redirect_url", "site", "radio_id")}
    values["minutes"] = str(minutes)
    for k, v in values.items():
        tpl = tpl.replace("{" + k + "}", v)
    return tpl


async def unifi_authorize(cfg: dict, device: dict, minutes: int) -> None:
    u = cfg["unifi"]
    if not (u.get("controller_url") and u.get("username") and u.get("password")):
        raise WifiError("UniFi controller details are missing")
    if not device.get("mac"):
        raise WifiError("The access point didn't send the device's MAC address")
    base = u["controller_url"].rstrip("/")
    api = f"{base}/proxy/network" if u.get("unifi_os") else base
    async with httpx.AsyncClient(timeout=10, verify=bool(u.get("verify_tls"))) as client:
        r = await client.post(f"{base}/api/auth/login" if u.get("unifi_os") else f"{base}/api/login",
                              json={"username": u["username"], "password": u["password"]})
        if r.status_code >= 400:
            raise WifiError(f"UniFi login failed ({r.status_code})")
        headers = {"X-CSRF-Token": r.headers["x-csrf-token"]} if r.headers.get("x-csrf-token") else {}
        body = {"cmd": "authorize-guest", "mac": device["mac"].lower(), "minutes": minutes}
        if device.get("ap"):
            body["ap_mac"] = device["ap"].lower()
        r = await client.post(f"{api}/api/s/{u.get('site') or 'default'}/cmd/stamgr", json=body, headers=headers)
        if r.status_code >= 400 or (r.json().get("meta", {}).get("rc") not in (None, "ok")):
            raise WifiError(f"UniFi didn't authorise the device ({r.status_code})")


async def omada_authorize(cfg: dict, device: dict, minutes: int) -> None:
    o = cfg["omada"]
    if not (o.get("controller_url") and o.get("omadac_id") and o.get("username") and o.get("password")):
        raise WifiError("Omada controller details are missing")
    if not (device.get("mac") and device.get("ap")):
        raise WifiError("The access point didn't send the device and access point MAC addresses")
    base = f"{o['controller_url'].rstrip('/')}/{o['omadac_id']}/api/v2/hotspot"
    async with httpx.AsyncClient(timeout=10, verify=bool(o.get("verify_tls"))) as client:
        r = await client.post(f"{base}/login", json={"name": o["username"], "password": o["password"]})
        data = r.json() if r.status_code < 400 else {}
        token = (data.get("result") or {}).get("token")
        if data.get("errorCode") not in (0, None) or not token:
            raise WifiError("Omada operator login failed")
        body = {"clientMac": device["mac"], "apMac": device["ap"], "ssidName": device.get("ssid") or "",
                "radioId": int(device.get("radio_id") or 0), "site": device.get("site") or o.get("site") or "",
                "time": minutes * 60 * 1_000_000, "authType": 4}
        r = await client.post(f"{base}/extPortal/auth", json=body, headers={"Csrf-Token": token})
        if r.status_code >= 400 or r.json().get("errorCode") not in (0, None):
            raise WifiError("Omada didn't authorise the device")


async def authorize(cfg: dict, device: dict) -> dict:
    """Let the device online. Returns {"authorized", "redirect", "error"}."""
    minutes = int(cfg["session_minutes"])
    brand = cfg["brand"]
    try:
        if brand == "unifi":
            await unifi_authorize(cfg, device, minutes)
            return {"authorized": True, "redirect": None, "error": None}
        if brand == "omada":
            await omada_authorize(cfg, device, minutes)
            return {"authorized": True, "redirect": None, "error": None}
        url = generic_redirect(cfg, device, minutes)
        return {"authorized": url is not None, "redirect": url, "error": None if url else "No grant URL set"}
    except (WifiError, httpx.HTTPError, ValueError, KeyError) as e:
        logger.warning("WiFi authorisation failed: %s", e)
        return {"authorized": False, "redirect": None, "error": str(e)[:300] or e.__class__.__name__}


# --- Public portal ------------------------------------------------------------------

class Device(BaseModel):
    mac: Optional[str] = Field(default=None, max_length=40)
    ap: Optional[str] = Field(default=None, max_length=40)
    ssid: Optional[str] = Field(default=None, max_length=64)
    redirect_url: Optional[str] = Field(default=None, max_length=1000)
    token: Optional[str] = Field(default=None, max_length=200)
    gateway: Optional[str] = Field(default=None, max_length=200)
    site: Optional[str] = Field(default=None, max_length=100)
    radio_id: Optional[str] = Field(default=None, max_length=5)


class StartIn(BaseModel):
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    name: Optional[str] = Field(default=None, max_length=120)
    consents: List[Literal["whatsapp", "sms", "email"]] = Field(default_factory=list)
    accept_terms: bool
    device: Device = Field(default_factory=Device)

    @field_validator("phone", "name", mode="before")
    @classmethod
    def blank(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("phone")
    @classmethod
    def phone_e164(cls, v):
        return normalize_phone(v) if v else v

    @model_validator(mode="after")
    def check(self):
        if not self.accept_terms:
            raise ValueError("Please accept the WiFi terms")
        if not self.phone and not self.email:
            raise ValueError("Enter your mobile number or email")
        return self


class VerifyIn(BaseModel):
    login_id: uuid.UUID
    code: str = Field(min_length=4, max_length=8)


async def _enabled(session, slug):
    b = await _business(session, slug)
    cfg = wifi_settings(b)
    if not cfg["enabled"]:
        raise HTTPException(status_code=404, detail="Guest WiFi sign-up isn't set up here")
    return b, cfg


@router.get("/public/{slug}/wifi")
async def portal_info(slug: str, session: AsyncSession = Depends(get_session)):
    from capture import consent_text
    b, cfg = await _enabled(session, slug)
    return {"business_name": b.name, "network_name": cfg["network_name"], "terms": cfg["terms"],
            "require_code": cfg["require_code"], "consent_text": consent_text(b),
            "welcome_offer": settings_of(b)["welcome_offer"]["title"] if settings_of(b)["welcome_offer"]["enabled"] else None}


@router.post("/public/{slug}/wifi/start", status_code=201)
async def start(slug: str, payload: StartIn, request: Request, session: AsyncSession = Depends(get_session)):
    b, cfg = await _enabled(session, slug)
    contact = payload.phone or payload.email
    await _limit(b, request, "public_wifi", contact)
    login = models.WifiLogin(id=uuid.uuid4(), business_id=b.id, contact=contact, name=payload.name, consents=payload.consents,
                             expires_at=now() + timedelta(minutes=CODE_MINUTES), device=payload.device.model_dump(exclude_none=True),
                             client_ip=client_ip(request))
    session.add(login)
    if not cfg["require_code"]:
        await session.flush()
        result = await _complete(session, b, cfg, login)
        await session.commit()
        return result
    code = f"{secrets.randbelow(1_000_000):06d}"
    login.code_hash = hash_code(login.id, code)
    await session.flush()
    text = f"{code} is your WiFi code for {b.name}. It expires in {CODE_MINUTES} minutes."
    msg = await messaging.send(session, b.id, "sms" if payload.phone else "email", contact, text, subject=f"Your WiFi code for {b.name}")
    await session.commit()
    if msg.status == "failed":
        raise HTTPException(status_code=502, detail="We couldn't send the code. Please try again or ask the staff.")
    return {"code_required": True, "login_id": login.id, "sent_to": "sms" if payload.phone else "email"}


@router.post("/public/{slug}/wifi/verify")
async def verify(slug: str, payload: VerifyIn, request: Request, session: AsyncSession = Depends(get_session)):
    b, cfg = await _enabled(session, slug)
    login = await session.get(models.WifiLogin, payload.login_id)
    if login is None or login.business_id != b.id:
        raise HTTPException(status_code=404, detail="Start again")
    if login.verified_at:
        raise HTTPException(status_code=409, detail="This code has already been used")
    if login.expires_at <= now() or login.attempts >= MAX_CODE_ATTEMPTS:
        raise HTTPException(status_code=410, detail="The code has expired. Ask for a new one.")
    login.attempts += 1
    if not hmac.compare_digest(login.code_hash or "", hash_code(login.id, payload.code.strip())):
        await session.commit()
        left = MAX_CODE_ATTEMPTS - login.attempts
        raise HTTPException(status_code=400, detail=f"That code isn't right. {left} tr{'y' if left == 1 else 'ies'} left." if left else "Too many tries. Ask for a new code.")
    result = await _complete(session, b, cfg, login)
    await session.commit()
    return result


async def _complete(session, b: models.Business, cfg: dict, login: models.WifiLogin) -> dict:
    """The contact is confirmed: record the customer and a visit, then let the device online."""
    login.verified_at = now()
    is_phone = login.contact.startswith("+")
    customer, created = await find_or_create_customer(session, b, phone=login.contact if is_phone else None,
                                                      email=None if is_phone else login.contact, name=login.name, placement="wifi")
    login.customer_id = customer.id
    await record_consents(session, b, customer, login.consents, "wifi",
                          evidence=f'"{settings_of(b)["consent_text"].replace("{business}", b.name)}" (ticked at WiFi sign-in, separate from WiFi access)')
    # One WiFi visit per customer per day
    day = today_sg()
    key = f"wifi:{customer.id}:{day.isoformat()}"
    if not await session.scalar(select(models.Visit.id).where(models.Visit.business_id == b.id, models.Visit.dedupe_key == key)):
        q = select(models.Outlet.id).where(models.Outlet.business_id == b.id, models.Outlet.archived_at.is_(None))
        outlet = await session.scalar(q.where(models.Outlet.id == uuid.UUID(cfg["outlet_id"])) if cfg.get("outlet_id") else q.order_by(models.Outlet.created_at).limit(1))
        if outlet:
            session.add(models.Visit(business_id=b.id, outlet_id=outlet, customer_id=customer.id, visited_at=now(), source="wifi", dedupe_key=key))
    voucher = None
    welcome = settings_of(b)["welcome_offer"]
    if welcome["enabled"] and login.consents:
        had = await session.scalar(select(models.Voucher.id).where(models.Voucher.customer_id == customer.id, models.Voucher.kind == "welcome"))
        if not had:
            voucher = await offers.issue(session, b.id, customer.id, welcome, "welcome")
            await session.flush()
            await deliver_voucher(session, b, customer, voucher, f"Thanks for joining {b.name}!", login.consents)
    auth_result = await authorize(cfg, login.device or {})
    login.authorized, login.error = auth_result["authorized"], auth_result["error"]
    return {"connected": auth_result["authorized"], "redirect": auth_result["redirect"],
            "continue_url": cfg["success_url"] or (login.device or {}).get("redirect_url"),
            "first_name": (customer.full_name or "").split(" ")[0] or None, "new_member": created,
            "voucher": offers.voucher_out(voucher) if voucher else None,
            "message": None if auth_result["authorized"] else "You're signed in, but we couldn't switch the WiFi on automatically. Please ask the staff."}


# --- Workspace ------------------------------------------------------------------------

class GenericIn(BaseModel):
    grant_url: Optional[str] = Field(default=None, max_length=1000)


class UnifiIn(BaseModel):
    controller_url: Optional[str] = Field(default=None, max_length=300)
    site: str = Field(default="default", max_length=100)
    username: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = Field(default=None, max_length=200)  # leave empty to keep the saved one
    unifi_os: bool = True
    verify_tls: bool = False


class OmadaIn(BaseModel):
    controller_url: Optional[str] = Field(default=None, max_length=300)
    omadac_id: Optional[str] = Field(default=None, max_length=100)
    site: Optional[str] = Field(default=None, max_length=100)
    username: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = Field(default=None, max_length=200)
    verify_tls: bool = False


class WifiSettingsIn(BaseModel):
    enabled: bool
    brand: Literal[BRANDS]  # type: ignore[valid-type]
    require_code: bool = True
    session_minutes: int = Field(default=240, ge=15, le=1440)
    outlet_id: Optional[uuid.UUID] = None
    network_name: Optional[str] = Field(default=None, max_length=64)
    success_url: Optional[str] = Field(default=None, max_length=500)
    terms: str = Field(default=DEFAULTS["terms"], min_length=5, max_length=2000)
    generic: GenericIn = Field(default_factory=GenericIn)
    unifi: UnifiIn = Field(default_factory=UnifiIn)
    omada: OmadaIn = Field(default_factory=OmadaIn)

    @field_validator("success_url")
    @classmethod
    def http_only(cls, v):
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("The page after sign-in must start with http:// or https://")
        return v or None


@router.get("/wifi/settings")
async def get_wifi(user: models.User = Depends(manager_only)):
    return {"public_slug": user.business.public_slug, "settings": public_settings(wifi_settings(user.business))}


@router.put("/wifi/settings")
async def put_wifi(payload: WifiSettingsIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    current = wifi_settings(b)
    new = payload.model_dump(mode="json")
    for brand in ("unifi", "omada"):
        if not new[brand]["password"]:
            new[brand]["password"] = current[brand].get("password")
        new[brand]["password"] = secretbox.seal(new[brand]["password"])
    if new["outlet_id"] and not await session.scalar(select(models.Outlet.id).where(
            models.Outlet.id == payload.outlet_id, models.Outlet.business_id == b.id)):
        raise HTTPException(status_code=422, detail="Unknown outlet")
    b.settings = {**(b.settings or {}), "wifi": new}
    await session.commit()
    return {"public_slug": b.public_slug, "settings": public_settings(wifi_settings(b))}


@router.post("/wifi/test")
async def test_connection(user: models.User = Depends(manager_only)):
    """Check the controller login works, without authorising anything."""
    cfg = wifi_settings(user.business)
    brand = cfg["brand"]
    try:
        if brand == "generic":
            ok = bool(cfg["generic"]["grant_url"])
            return {"ok": ok, "message": "Grant URL set" if ok else "Add the gateway's grant URL"}
        c = cfg[brand]
        async with httpx.AsyncClient(timeout=10, verify=bool(c.get("verify_tls"))) as client:
            if brand == "unifi":
                base = (c.get("controller_url") or "").rstrip("/")
                r = await client.post(f"{base}/api/auth/login" if c.get("unifi_os") else f"{base}/api/login",
                                      json={"username": c.get("username"), "password": c.get("password")})
                ok = r.status_code < 400
            else:
                r = await client.post(f"{(c.get('controller_url') or '').rstrip('/')}/{c.get('omadac_id')}/api/v2/hotspot/login",
                                      json={"name": c.get("username"), "password": c.get("password")})
                ok = r.status_code < 400 and r.json().get("errorCode") == 0
        return {"ok": ok, "message": "Connected to the controller" if ok else f"Login failed ({r.status_code})"}
    except (httpx.HTTPError, ValueError) as e:
        return {"ok": False, "message": f"Couldn't reach the controller: {e.__class__.__name__}"}


@router.get("/wifi/logins")
async def logins(limit: int = 100, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    w, c = models.WifiLogin, models.Customer
    rows = await session.execute(select(w, c.full_name).outerjoin(c, c.id == w.customer_id)
                                 .where(w.business_id == user.business_id).order_by(w.created_at.desc()).limit(max(1, min(limit, 500))))
    return [{"id": x.id, "contact": x.contact, "customer": name, "verified": bool(x.verified_at), "authorized": x.authorized,
             "error": x.error, "marketing": x.consents, "created_at": x.created_at} for x, name in rows]
