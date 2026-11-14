"""Ad spend (Meta, Google...) against the customers those ads brought in.

Ads link to the sign-up page with a tag, e.g. /join/<slug>?p=link&ref=ig_oct. Customers who sign up
through it carry signup_ref = "ig_oct", so spend tagged "ig_oct" gives cost per new customer and,
from their later visits, what they've spent since."""
import csv
import io
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from db import get_session
import models

router = APIRouter(tags=["ads"])
manager_only = require_role("owner", "manager")

# Column names seen in Meta Ads Manager and Google Ads exports (lower-cased, matched by "starts with")
COLUMNS = {
    "date": ("date", "day", "reporting starts", "reporting start", "date start"),
    "amount": ("amount spent", "spend", "cost", "amount"),
    "campaign": ("campaign name", "campaign"),
    "ref": ("ref", "tag", "utm_campaign", "utm campaign"),
    "clicks": ("link clicks", "clicks"),
    "impressions": ("impressions", "impr"),
    "platform": ("platform", "source"),
}


def normalize_ref(text: Optional[str]) -> str:
    """'IG Oct Promo' -> 'ig_oct_promo', the same shape as tags on capture links."""
    return re.sub(r"[^a-z0-9-]+", "_", (text or "").strip().lower()).strip("_")[:80]


def _num(text) -> Optional[Decimal]:
    t = re.sub(r"[^\d.\-]", "", str(text or ""))
    try:
        return Decimal(t) if t not in ("", "-", ".") else None
    except InvalidOperation:
        return None


def _date(text) -> Optional[date]:
    t = str(text or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%b %d, %Y", "%d %b %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def map_columns(headers: List[str]) -> dict:
    found = {}
    for field, names in COLUMNS.items():
        for i, h in enumerate(headers):
            hl = h.strip().lower()
            if i not in found.values() and any(hl.startswith(n) for n in names):
                found[field] = i
                break
    return found


def parse_csv(text: str, platform: str) -> tuple[list, list]:
    """Rows of a Meta/Google export -> ad spend rows, plus the problems found."""
    rows = list(csv.reader(io.StringIO(text)))
    # Exports sometimes have title lines above the header; use the first line that has date and spend columns
    for h, header in enumerate(rows[:10]):
        cols = map_columns(header)
        if "date" in cols and "amount" in cols:
            break
    else:
        raise ValueError("Couldn't find the date and amount spent columns. Export a daily breakdown with those columns.")
    out, problems = [], []
    for n, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(x.strip() for x in r):
            continue
        get = lambda f: r[cols[f]] if f in cols and cols[f] < len(r) else None  # noqa: E731
        d, amount = _date(get("date")), _num(get("amount"))
        if d is None or amount is None:
            if any(x.strip().lower().startswith("total") for x in r):  # the export's summary row
                continue
            problems.append(f"Row {n}: couldn't read the date or amount")
            continue
        p = (get("platform") or platform).strip().lower()
        out.append({"spend_date": d, "amount": amount, "campaign_name": (get("campaign") or "").strip()[:200] or None,
                    "ref": normalize_ref(get("ref") or get("campaign")),
                    "clicks": int(_num(get("clicks"))) if _num(get("clicks")) is not None else None,
                    "impressions": int(_num(get("impressions"))) if _num(get("impressions")) is not None else None,
                    "platform": p if p in models.AD_PLATFORMS else platform})
    return out, problems


async def upsert(session, business_id, rows: list) -> int:
    # Rows for the same day, platform and tag (several ad sets in one campaign) are added together
    merged = {}
    for r in rows:
        key = (r["platform"], r["spend_date"], r["ref"])
        if key in merged:
            m = merged[key]
            m["amount"] += r["amount"]
            for k in ("clicks", "impressions"):
                m[k] = (m[k] or 0) + (r[k] or 0) if (m[k] is not None or r[k] is not None) else None
        else:
            merged[key] = dict(r)
    for r in merged.values():
        stmt = insert(models.AdSpend).values(business_id=business_id, **r)
        await session.execute(stmt.on_conflict_do_update(
            constraint="uq_ad_spend_day",
            set_={"amount": stmt.excluded.amount, "clicks": stmt.excluded.clicks, "impressions": stmt.excluded.impressions,
                  "campaign_name": stmt.excluded.campaign_name}))
    return len(merged)


async def summary(session, business_id, start: date, end: date) -> dict:
    """Spend per platform and tag, with new customers from that tag and what they've spent since."""
    a, c, v = models.AdSpend, models.Customer, models.Visit
    from reports import sg_midnight  # avoid a circular import
    spend = (await session.execute(
        select(a.platform, a.ref, func.max(a.campaign_name), func.sum(a.amount), func.sum(a.clicks), func.sum(a.impressions))
        .where(a.business_id == business_id, a.spend_date >= start, a.spend_date < end).group_by(a.platform, a.ref))).all()
    t0, t1 = sg_midnight(start), sg_midnight(end)
    ref = func.lower(c.signup_ref)
    new = dict((await session.execute(select(ref, func.count()).where(
        c.business_id == business_id, c.signup_ref.is_not(None), c.created_at >= t0, c.created_at < t1).group_by(ref))).all())
    later = dict((await session.execute(
        select(ref, func.coalesce(func.sum(v.amount), 0)).join(v, v.customer_id == c.id)
        .where(c.business_id == business_id, c.signup_ref.is_not(None), c.created_at >= t0, c.created_at < t1).group_by(ref))).all())
    rows, seen = [], set()
    for platform, r, name, amt, clicks, impr in spend:
        n = new.get(r, 0) if r and r not in seen else 0
        rev = float(later.get(r, 0)) if r and r not in seen else 0.0
        seen.add(r)
        rows.append({"platform": platform, "ref": r or None, "campaign_name": name, "spend": round(float(amt), 2),
                     "clicks": clicks, "impressions": impr, "new_customers": n,
                     "cost_per_new_customer": round(float(amt) / n, 2) if n else None,
                     "their_spend": round(rev, 2), "return_on_spend": round(rev / float(amt), 2) if amt else None})
    total_spend = round(sum(x["spend"] for x in rows), 2)
    total_new = sum(x["new_customers"] for x in rows)
    total_rev = round(sum(x["their_spend"] for x in rows), 2)
    # Tagged sign-ups with no matching spend (organic posts, untracked ads)
    untracked = {k: n for k, n in new.items() if k not in seen}
    return {"start": start, "end": end, "rows": rows, "untracked_tags": untracked,
            "total": {"spend": total_spend, "new_customers": total_new, "their_spend": total_rev,
                      "cost_per_new_customer": round(total_spend / total_new, 2) if total_new else None,
                      "return_on_spend": round(total_rev / total_spend, 2) if total_spend else None}}


# --- Routes ---------------------------------------------------------------------

class SpendIn(BaseModel):
    platform: Literal[models.AD_PLATFORMS]  # type: ignore[valid-type]
    spend_date: date
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    ref: Optional[str] = Field(default=None, max_length=80)
    campaign_name: Optional[str] = Field(default=None, max_length=200)
    clicks: Optional[int] = Field(default=None, ge=0)
    impressions: Optional[int] = Field(default=None, ge=0)

    @field_validator("ref")
    @classmethod
    def norm(cls, v):
        return normalize_ref(v)


@router.post("/ads/spend", status_code=201)
async def add_spend(payload: SpendIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    row = payload.model_dump()
    row["ref"] = row["ref"] or normalize_ref(row["campaign_name"])
    await upsert(session, user.business_id, [row])
    await session.commit()
    return {"saved": 1}


@router.post("/ads/spend/import")
async def import_spend(platform: Literal[models.AD_PLATFORMS] = Query(...), file: UploadFile = File(...),  # type: ignore[valid-type]
                       user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=413, detail="The file is too large (max 5 MB)")
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        rows, problems = parse_csv(text, platform)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not rows:
        raise HTTPException(status_code=422, detail="No spend rows found in the file")
    saved = await upsert(session, user.business_id, rows)
    await session.commit()
    return {"rows": len(rows), "saved": saved, "problems": problems[:20],
            "total": round(float(sum(r["amount"] for r in rows)), 2)}


@router.get("/ads/spend")
async def list_spend(days: int = Query(90, ge=1, le=730), user: models.User = Depends(manager_only),
                     session: AsyncSession = Depends(get_session)):
    a = models.AdSpend
    rows = await session.scalars(select(a).where(a.business_id == user.business_id, a.spend_date >= date.today() - timedelta(days=days))
                                 .order_by(a.spend_date.desc(), a.platform).limit(1000))
    return [{"id": r.id, "platform": r.platform, "spend_date": r.spend_date, "ref": r.ref or None, "campaign_name": r.campaign_name,
             "amount": float(r.amount), "clicks": r.clicks, "impressions": r.impressions} for r in rows]


@router.delete("/ads/spend/{spend_id}", status_code=204)
async def delete_spend(spend_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    res = await session.execute(delete(models.AdSpend).where(models.AdSpend.id == spend_id, models.AdSpend.business_id == user.business_id))
    if not res.rowcount:
        raise HTTPException(status_code=404, detail="Not found")
    await session.commit()


@router.get("/ads/summary")
async def summary_route(days: int = Query(30, ge=1, le=730), user: models.User = Depends(manager_only),
                        session: AsyncSession = Depends(get_session)):
    from reports import SG
    today = now().astimezone(SG).date()
    return await summary(session, user.business_id, today - timedelta(days=days - 1), today + timedelta(days=1))
