"""Results: monthly report for the owner, before-and-after comparisons and the analytics overview.

Sales come from two places: bills (visits: counter entries and POS imports) and day totals
(photographed Z reports or typed in). For each outlet and day, the day total wins when there is one,
since it covers bills that weren't imported."""
import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import SG, settings_of, _merge
from db import get_session
import ads
import campaigns
import emailer
import messaging
import models

logger = logging.getLogger(__name__)
router = APIRouter(tags=["reports"])
manager_only = require_role("owner", "manager")

DEFAULT_REPORT_SETTINGS = {"auto_send": True, "email_to": [], "whatsapp_to": None, "last_sent_month": None}


def sg_midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=SG).astimezone(timezone.utc)


def month_bounds(month: str) -> tuple[date, date]:
    """'2026-10' -> (1 Oct 2026, 1 Nov 2026)"""
    try:
        y, m = (int(x) for x in month.split("-"))
        start = date(y, m, 1)
    except ValueError:
        raise HTTPException(status_code=422, detail="Month must look like 2026-10")
    return start, date(y + (m == 12), m % 12 + 1, 1)


def previous_month(today: date) -> str:
    first = today.replace(day=1) - timedelta(days=1)
    return f"{first.year}-{first.month:02d}"


async def daily_sales(session, business_id, start: date, end: date, hours: Optional[tuple[int, int]] = None) -> dict:
    """{date: revenue} for start <= date < end, Singapore days. With hours, only bills in those hours count."""
    v, s = models.Visit, models.PosDailySummary
    local = func.timezone("Asia/Singapore", v.visited_at)
    q = (select(v.outlet_id, func.date(local), func.coalesce(func.sum(v.amount), 0))
         .where(v.business_id == business_id, v.visited_at >= sg_midnight(start), v.visited_at < sg_midnight(end))
         .group_by(v.outlet_id, func.date(local)))
    if hours:
        q = q.where(func.extract("hour", local) >= hours[0], func.extract("hour", local) < hours[1])
    per = {(o, d): float(x) for o, d, x in (await session.execute(q)).all()}
    if not hours:  # day totals have no times, so they can't be used for an hours comparison
        for o, d, x in (await session.execute(select(s.outlet_id, s.business_date, s.gross_sales).where(
                s.business_id == business_id, s.business_date >= start, s.business_date < end))).all():
            per[(o, d)] = float(x)
    out = defaultdict(float)
    for (_, d), x in per.items():
        out[d] += x
    return dict(out)


# --- Before and after --------------------------------------------------------------

async def before_after(session, business_id, start: date, weeks: int, days: Optional[list[int]], hours: Optional[tuple[int, int]]) -> dict:
    span = timedelta(weeks=weeks)
    today = now().astimezone(SG).date()
    sales = await daily_sales(session, business_id, start - span, min(start + span, today + timedelta(days=1)), hours)

    def avg(a: date, b: date):
        ds = [d for d in sales if a <= d < b and (days is None or d.weekday() in days)]
        return (round(sum(sales[d] for d in ds) / len(ds), 2) if ds else None), len(ds)

    before, nb = avg(start - span, start)
    after, na = avg(start, start + span)
    change = round((after - before) / before * 100, 1) if before and after is not None else None
    return {"start": start, "weeks": weeks, "days": days, "hours": list(hours) if hours else None,
            "before_avg": before, "after_avg": after, "before_days": nb, "after_days": na, "change_pct": change,
            "note": "Only days with sales data are counted. Seasons, holidays and other changes also affect sales, "
                    "so treat this as a guide; the control group comparison is the stronger proof."}


@router.get("/results/before-after")
async def before_after_route(start: Optional[date] = None, weeks: int = Query(4, ge=1, le=26), days: Optional[str] = None,
                             hour_from: Optional[int] = Query(None, ge=0, le=23), hour_to: Optional[int] = Query(None, ge=1, le=24),
                             campaign_id: Optional[uuid.UUID] = None,
                             user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    """Average daily sales before vs after a date (or a campaign's first send), optionally for some days/hours only."""
    day_list = [int(x) for x in days.split(",")] if days else None
    hours = (hour_from, hour_to) if hour_from is not None and hour_to is not None else None
    if campaign_id:
        c = await session.get(models.Campaign, campaign_id)
        if c is None or c.business_id != user.business_id:
            raise HTTPException(status_code=404, detail="Campaign not found")
        first = await session.scalar(select(func.min(models.CampaignRecipient.sent_at)).where(models.CampaignRecipient.campaign_id == c.id))
        if first is None:
            raise HTTPException(status_code=422, detail="This campaign hasn't been sent yet")
        start = first.astimezone(SG).date()
        o = c.offer or {}
        if day_list is None and o.get("valid_days") is not None:
            day_list = o["valid_days"]
        if hours is None and o.get("valid_from"):
            hours = (int(o["valid_from"][:2]), int(o["valid_to"][:2]) + (1 if o["valid_to"][3:] != "00" else 0))
    if start is None:
        raise HTTPException(status_code=422, detail="Pick a start date or a campaign")
    if hours and hours[0] >= hours[1]:
        raise HTTPException(status_code=422, detail="The end hour must be after the start hour")
    return await before_after(session, user.business_id, start, weeks, day_list, hours)


# --- Monthly report -------------------------------------------------------------------

async def monthly(session, business: models.Business, month: str) -> dict:
    start, end = month_bounds(month)
    t0, t1 = sg_midnight(start), sg_midnight(end)
    bid = business.id
    c, v, vo, m, cr = models.Customer, models.Visit, models.Voucher, models.OutboundMessage, models.CampaignRecipient

    source = func.coalesce(c.signup_placement, c.acquisition_channel, "other").label("source")
    by_source = dict((await session.execute(select(source, func.count()).where(
        c.business_id == bid, c.created_at >= t0, c.created_at < t1).group_by(source))).all())

    sales = await daily_sales(session, bid, start, end)
    visits = (await session.execute(select(func.count(), func.count(func.distinct(v.customer_id))).where(
        v.business_id == bid, v.visited_at >= t0, v.visited_at < t1))).one()
    earlier = select(v.customer_id).where(v.business_id == bid, v.visited_at < t0, v.customer_id.is_not(None))
    returning = await session.scalar(select(func.count(func.distinct(v.customer_id))).where(
        v.business_id == bid, v.visited_at >= t0, v.visited_at < t1, v.customer_id.in_(earlier)))

    # Vouchers redeemed this month, by kind (welcome, campaign, stamp reward, feedback...)
    red_rows = (await session.execute(
        select(vo.kind, func.count(vo.id), func.coalesce(func.sum(v.amount), 0), func.coalesce(func.sum(vo.discount_given), 0))
        .select_from(vo).outerjoin(v, v.id == vo.redeemed_visit_id)
        .where(vo.business_id == bid, vo.redeemed_at >= t0, vo.redeemed_at < t1).group_by(vo.kind))).all()
    redemptions = {k: {"count": n, "revenue": round(float(r), 2), "discount": round(float(d), 2)} for k, n, r, d in red_rows}

    # Campaigns that sent this month, measured on this month's sends
    camp_ids = (await session.scalars(select(func.distinct(cr.campaign_id)).where(
        cr.business_id == bid, cr.sent_at >= t0, cr.sent_at < t1))).all()
    camps = []
    for cid in camp_ids:
        camp = await session.get(models.Campaign, cid)
        r = await campaigns.results(session, camp, t0, t1)
        camps.append({"id": camp.id, "name": camp.name, **{k: r[k] for k in (
            "recipients", "control", "returned", "return_rate", "control_return_rate", "lift", "confident", "extra_visits",
            "redemption_revenue", "revenue_caused", "cost", "return_on_cost", "has_control", "still_measuring")}})

    message_cost = float(await session.scalar(select(func.coalesce(func.sum(m.cost), 0)).where(
        m.business_id == bid, m.created_at >= t0, m.created_at < t1)))
    discounts = sum(x["discount"] for x in redemptions.values())
    ad = await ads.summary(session, bid, start, end)
    campaign_revenue = sum(x["revenue_caused"] for x in camps)
    # Offers outside campaigns (welcome, stamp rewards, feedback) are credited with the bills they were used on
    other_offer_revenue = sum(x["revenue"] for k, x in redemptions.items() if k != "campaign")
    marketing_revenue = round(campaign_revenue + other_offer_revenue, 2)
    total_cost = round(message_cost + discounts + ad["total"]["spend"], 2)

    return {
        "month": month, "business_name": business.name, "start": start, "end": end,
        "new_customers": sum(by_source.values()), "new_customers_by_source": by_source,
        "sales": round(sum(sales.values()), 2), "sales_days": len(sales),
        "visits": visits[0], "known_customers_visiting": visits[1], "returning_customers": returning,
        "brought_back": sum(x["returned"] for x in camps),
        "extra_visits_caused": round(sum(x["extra_visits"] or 0 for x in camps), 1),
        "redemptions": redemptions,
        "redemption_revenue": round(sum(x["revenue"] for x in redemptions.values()), 2),
        "campaigns": camps,
        "costs": {"messages": round(message_cost, 2), "discounts": round(discounts, 2), "ads": ad["total"]["spend"], "total": total_cost},
        "ads": ad["total"],
        "marketing_revenue": marketing_revenue,
        "return_on_cost": round(marketing_revenue / total_cost, 2) if total_cost > 0 else None,
        "notes": [n for n in (
            "Some campaigns are still inside their measuring window, so their numbers will grow." if any(x["still_measuring"] for x in camps) else None,
            "Campaigns without a control group are credited only with bills where their voucher was used." if any(not x["has_control"] for x in camps) else None,
        ) if n],
    }


def money(x) -> str:
    return f"S${x:,.2f}"


def report_text(r: dict) -> tuple[str, str]:
    start = r["start"]
    title = f"{r['business_name']}: your results for {start:%B %Y}"
    lines = [
        title, "",
        f"New customers captured: {r['new_customers']}",
        *[f"  - {k}: {n}" for k, n in sorted(r["new_customers_by_source"].items(), key=lambda kv: -kv[1])],
        f"Customers brought back by campaigns: {r['brought_back']}",
        f"Extra visits caused (vs. control groups): {r['extra_visits_caused']}",
        f"Revenue from vouchers redeemed: {money(r['redemption_revenue'])}",
        f"Revenue earned by marketing: {money(r['marketing_revenue'])}",
        f"Costs: {money(r['costs']['total'])} (messages {money(r['costs']['messages'])}, discounts {money(r['costs']['discounts'])}, ads {money(r['costs']['ads'])})",
        f"Return: {r['return_on_cost']}x what you spent" if r["return_on_cost"] else "Return: no costs recorded this month",
        "", f"Sales recorded: {money(r['sales'])} over {r['sales_days']} days; {r['returning_customers']} returning customers.",
    ]
    if r["campaigns"]:
        lines += ["", "Campaigns:"]
        for x in r["campaigns"]:
            lift = f", {round((x['return_rate'] or 0) * 100)}% came back vs {round((x['control_return_rate'] or 0) * 100)}% without the offer" if x["has_control"] else ""
            lines.append(f"  - {x['name']}: {x['recipients']} sent{lift}; revenue {money(x['revenue_caused'])}, cost {money(x['cost'])}")
    lines += ["", *r["notes"], "", f"See the full report: {emailer.link('/?m=analytics')}"]
    return title, "\n".join(lines) + emailer.SIGNATURE


async def send_report(session, business: models.Business, month: str) -> dict:
    """Email the report to the owners (and any extra addresses), and WhatsApp a summary if a number is set."""
    r = await monthly(session, business, month)
    subject, text = report_text(r)
    cfg = settings_of(business).get("reports", DEFAULT_REPORT_SETTINGS) | {}
    owners = (await session.scalars(select(models.User.email).where(
        models.User.business_id == business.id, models.User.role == "owner"))).all()
    to = sorted(set(owners) | set(cfg.get("email_to") or []))
    for addr in to:
        await emailer.send(addr, subject, text)
    if cfg.get("whatsapp_to"):
        short = (f"{subject}\nNew customers {r['new_customers']}, brought back {r['brought_back']}, "
                 f"marketing revenue {money(r['marketing_revenue'])}, return {r['return_on_cost'] or '-'}x.")
        await messaging.send(session, business.id, "whatsapp", cfg["whatsapp_to"], short)
    business.settings = _merge(business.settings or {}, {"reports": {"last_sent_month": month}})
    return {"month": month, "emailed": to, "whatsapp": bool(cfg.get("whatsapp_to"))}


@router.get("/reports/monthly")
async def monthly_route(month: Optional[str] = None, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    month = month or f"{now().astimezone(SG):%Y-%m}"
    return await monthly(session, user.business, month)


@router.post("/reports/monthly/send")
async def send_route(month: Optional[str] = None, user: models.User = Depends(require_role("owner")),
                     session: AsyncSession = Depends(get_session)):
    b = await session.get(models.Business, user.business_id)
    out = await send_report(session, b, month or previous_month(now().astimezone(SG).date()))
    await session.commit()
    return out


@router.get("/reports/settings")
async def get_report_settings(user: models.User = Depends(manager_only)):
    return DEFAULT_REPORT_SETTINGS | (user.business.settings or {}).get("reports", {})


class ReportSettingsIn(BaseModel):
    auto_send: bool = True
    email_to: list[EmailStr] = Field(default_factory=list, max_length=10)
    whatsapp_to: Optional[str] = Field(default=None, max_length=30)


@router.put("/reports/settings")
async def put_report_settings(payload: ReportSettingsIn, user: models.User = Depends(require_role("owner")),
                              session: AsyncSession = Depends(get_session)):
    from crm import normalize_phone
    wa = None
    if payload.whatsapp_to and payload.whatsapp_to.strip():
        try:
            wa = normalize_phone(payload.whatsapp_to)
        except ValueError:
            raise HTTPException(status_code=422, detail="Enter a valid WhatsApp number")
    b = await session.get(models.Business, user.business_id)
    current = (b.settings or {}).get("reports", {})
    b.settings = {**(b.settings or {}), "reports": current | {"auto_send": payload.auto_send,
                  "email_to": [e.lower() for e in payload.email_to], "whatsapp_to": wa}}
    await session.commit()
    return DEFAULT_REPORT_SETTINGS | b.settings["reports"]


async def send_due_reports(session, at: Optional[datetime] = None, business_ids: Optional[list] = None) -> int:
    """From the 1st (9am Singapore time), send last month's report to each business that hasn't had it yet."""
    local = (at or now()).astimezone(SG)
    if local.hour < 9:
        return 0
    month = previous_month(local.date())
    sent = 0
    q = select(models.Business)
    if business_ids is not None:
        q = q.where(models.Business.id.in_(business_ids))
    for b in (await session.scalars(q)).all():
        cfg = DEFAULT_REPORT_SETTINGS | (b.settings or {}).get("reports", {})
        if not cfg["auto_send"] or cfg["last_sent_month"] == month or b.created_at >= sg_midnight(month_bounds(month)[1]):
            continue
        try:
            await send_report(session, b, month)
            await session.commit()
            sent += 1
        except Exception:
            logger.exception("Monthly report for %s failed", b.id)
            await session.rollback()
    return sent


# --- Analytics overview ----------------------------------------------------------------

@router.get("/analytics/overview")
async def overview(days: int = Query(30, ge=7, le=365), user: models.User = Depends(manager_only),
                   session: AsyncSession = Depends(get_session)):
    today = now().astimezone(SG).date()
    start, end = today - timedelta(days=days - 1), today + timedelta(days=1)
    prev_start = start - timedelta(days=days)
    bid = user.business_id
    sales = await daily_sales(session, bid, prev_start, end)
    series = [{"date": start + timedelta(days=i), "sales": round(sales.get(start + timedelta(days=i), 0), 2)} for i in range(days)]
    cur = sum(x["sales"] for x in series)
    prev = sum(x for d, x in sales.items() if d < start)
    v, c = models.Visit, models.Customer
    t0 = sg_midnight(start)
    visits = (await session.execute(select(func.count(), func.count(func.distinct(v.customer_id)), func.coalesce(func.avg(v.amount), 0))
                                    .where(v.business_id == bid, v.visited_at >= t0))).one()
    new = await session.scalar(select(func.count()).where(c.business_id == bid, c.created_at >= t0))
    by_weekday = defaultdict(list)
    for d, x in sales.items():
        if d >= start:
            by_weekday[d.weekday()].append(x)
    return {
        "days": days, "series": series, "sales": round(cur, 2), "previous_sales": round(prev, 2),
        "change_pct": round((cur - prev) / prev * 100, 1) if prev else None,
        "visits": visits[0], "customers_visiting": visits[1], "avg_bill": round(float(visits[2]), 2), "new_customers": new,
        "by_weekday": [{"day": i, "avg_sales": round(sum(by_weekday[i]) / len(by_weekday[i]), 2) if by_weekday[i] else None} for i in range(7)],
    }
