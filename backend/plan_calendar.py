"""The 30-day calendar (F10): festivals and holidays that matter to this restaurant, the owner's own events,
quiet days (from POS sales, or what the owner told us), and the posts and campaigns already planned."""
import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import now, require_role
from capture import SG
from db import get_session
import market
import models
from onboarding import DAYS, profile_of

router = APIRouter(tags=["calendar"])
manager_only = require_role("owner", "manager")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


async def quiet_weekdays(session, b: models.Business, today: date) -> dict:
    """{weekday: why} for the restaurant's quiet days: from 8 weeks of sales, else from the onboarding answers."""
    from reports import daily_sales
    sales = await daily_sales(session, b.id, today - timedelta(days=56), today)
    by_day = defaultdict(list)
    for d, x in sales.items():
        by_day[d.weekday()].append(x)
    out = {}
    if len(sales) >= 15 and len(by_day) >= 5:
        avgs = {wd: sum(v) / len(v) for wd, v in by_day.items()}
        overall = sum(avgs.values()) / len(avgs)
        wd = min(avgs, key=avgs.get)
        if avgs[wd] < 0.8 * overall:
            out[wd] = f"{DAY_NAMES[wd]}s average S${avgs[wd]:,.0f} in sales, {round((1 - avgs[wd] / overall) * 100)}% below your other days"
    for q in profile_of(b).get("quiet_times", []):
        wd = DAYS.index(q["day"])
        out.setdefault(wd, f"You said {DAY_NAMES[wd]} {q['period'].replace('_', ' ')} is quiet")
    return out


async def build(session, b: models.Business, start: date, days: int) -> list[dict]:
    end = start + timedelta(days=days - 1)
    tags = profile_of(b).get("cuisine_tags")
    items = []
    for o in market.occasions(start, end):
        items.append({"date": o["date"], "type": o["kind"], "key": o["key"], "title": o["name"], "relevant": market.relevant(o, tags),
                      "idea": o["idea"], "promote_from": o["date"] - timedelta(days=o["lead_days"])})
    ev = models.CalendarEvent
    for e in await session.scalars(select(ev).where(ev.business_id == b.id, ev.event_date <= end,
                                                    (ev.end_date.is_(None) & (ev.event_date >= start)) | (ev.end_date >= start))):
        items.append({"date": e.event_date, "end_date": e.end_date, "type": e.kind, "key": f"event:{e.id}", "id": e.id,
                      "title": e.title, "notes": e.notes, "relevant": True})
    quiet = await quiet_weekdays(session, b, now().astimezone(SG).date())
    for i in range(days):
        d = start + timedelta(days=i)
        if d.weekday() in quiet:
            items.append({"date": d, "type": "quiet", "key": f"quiet:{d.isoformat()}", "title": "Quiet day", "reason": quiet[d.weekday()],
                          "relevant": True})
    cp = models.ContentPost
    for p in await session.scalars(select(cp).where(cp.business_id == b.id, cp.status.in_(("approved", "scheduled", "published")))):
        when = (p.scheduled_for or p.published_at or p.approved_at)
        if when and start <= when.astimezone(SG).date() <= end:
            items.append({"date": when.astimezone(SG).date(), "type": "post", "key": f"post:{p.id}", "id": p.id,
                          "title": p.caption[:60], "status": p.status, "relevant": True})
    c = models.Campaign
    for camp in await session.scalars(select(c).where(c.business_id == b.id, c.status == "active", c.automatic.is_(True))):
        items.append({"date": start, "type": "campaign", "key": f"campaign:{camp.id}", "id": camp.id, "title": f"{camp.name} (runs daily)",
                      "relevant": True})
    return sorted(items, key=lambda x: (x["date"], x["type"] != "public_holiday"))


@router.get("/calendar")
async def get_calendar(start: Optional[date] = None, days: int = Query(30, ge=1, le=120), user: models.User = Depends(manager_only),
                       session: AsyncSession = Depends(get_session)):
    start = start or now().astimezone(SG).date()
    return {"start": start, "days": days, "items": await build(session, user.business, start, days)}


class EventIn(BaseModel):
    event_date: date
    end_date: Optional[date] = None
    title: str = Field(min_length=1, max_length=160)
    kind: Literal["event", "closure", "promo"] = "event"
    notes: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def order(self):
        if self.end_date and self.end_date < self.event_date:
            raise ValueError("The end date must be on or after the start date")
        return self


@router.post("/calendar/events", status_code=201)
async def add_event(payload: EventIn, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    e = models.CalendarEvent(id=uuid.uuid4(), business_id=user.business_id, **payload.model_dump())
    session.add(e)
    await session.commit()
    return {"id": e.id, **payload.model_dump()}


@router.delete("/calendar/events/{event_id}", status_code=204)
async def delete_event(event_id: uuid.UUID, user: models.User = Depends(manager_only), session: AsyncSession = Depends(get_session)):
    e = await session.get(models.CalendarEvent, event_id)
    if e is None or e.business_id != user.business_id:
        raise HTTPException(status_code=404, detail="Not found")
    await session.delete(e)
    await session.commit()
