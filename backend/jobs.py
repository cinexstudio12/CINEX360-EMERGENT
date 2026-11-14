"""Background jobs: automatic campaigns, monthly reports, scheduled POS imports and stock reminders.

Locally they run in a loop inside the API process (JOBS_ENABLED, every JOBS_INTERVAL_SECONDS).
On a server with several API workers, run them in their own process instead (`python jobs.py`,
the "jobs" service in deploy/docker-compose.prod.yml) and set JOBS_ENABLED=false for the API.
On Cloud Run, where instances sleep between requests, Cloud Scheduler calls
POST /api/internal/jobs/run every 15 minutes with the X-Jobs-Token header instead.
Every job is safe to run repeatedly: each checks what is already done."""
import asyncio
import hmac
import logging
import os
from typing import Awaitable, Callable

from fastapi import APIRouter, Header, HTTPException

from db import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["jobs"])

JOBS: list[tuple[str, Callable[..., Awaitable[int]]]] = []


def job(name: str):
    def wrap(fn):
        JOBS.append((name, fn))
        return fn
    return wrap


async def run_all(at=None) -> dict:
    out = {}
    for name, fn in JOBS:
        async with SessionLocal() as session:
            try:
                out[name] = await fn(session, at)
            except Exception:
                logger.exception("Job %s failed", name)
                out[name] = "failed"
    return out


async def loop(interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await run_all()
        except Exception:  # pragma: no cover - keep the loop alive
            logger.exception("Job loop error")


def start() -> "asyncio.Task | None":
    if os.environ.get("JOBS_ENABLED", "true").lower() != "true":
        return None
    return asyncio.create_task(loop(int(os.environ.get("JOBS_INTERVAL_SECONDS", "900"))))


@router.post("/internal/jobs/run")
async def run_route(x_jobs_token: str = Header(default="")):
    expected = os.environ.get("JOBS_TOKEN")
    if not expected or not hmac.compare_digest(x_jobs_token, expected):
        raise HTTPException(status_code=403, detail="Forbidden")
    return await run_all()


# --- Registered jobs ---------------------------------------------------------------

@job("automatic_campaigns")
async def _campaigns(session, at=None):
    import campaigns
    return await campaigns.run_automatic(session, at)


@job("monthly_reports")
async def _reports(session, at=None):
    import reports
    return await reports.send_due_reports(session, at)


@job("pos_imports")
async def _pos(session, at=None):
    import pos_sources
    return await pos_sources.run_due(session, at)


@job("stock_usage_estimates")
async def _stock_estimates(session, at=None):
    import inventory
    return await inventory.estimate_from_averages(session, at)


@job("stock_reminders")
async def _stock_reminders(session, at=None):
    import inventory
    return await inventory.send_reminders(session, at)


@job("credit_allowances")
async def _credits(session, at=None):
    import credits
    return await credits.grant_monthly(session, at)


@job("today_actions")
async def _today(session, at=None):
    import today
    return await today.prepare_all(session, at)


@job("data_retention")
async def _retention(session, at=None):
    """Delete raw POS uploads kept in staging (they hold customers' names and numbers) after
    STAGED_UPLOAD_DAYS, and rate-limit records after 30 days."""
    from datetime import timedelta

    from sqlalchemy import delete

    import models
    from auth import now
    at = at or now()
    days = int(os.environ.get("STAGED_UPLOAD_DAYS", "90"))
    files = await session.execute(delete(models.PosImportFile).where(models.PosImportFile.created_at < at - timedelta(days=days)))
    attempts = await session.execute(delete(models.LoginAttempt).where(models.LoginAttempt.created_at < at - timedelta(days=30)))
    await session.commit()
    return files.rowcount + attempts.rowcount


if __name__ == "__main__":
    # Standalone job runner: python jobs.py
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    interval = int(os.environ.get("JOBS_INTERVAL_SECONDS", "900"))
    logger.info("Job runner started; running every %s seconds", interval)

    async def main():
        while True:
            logger.info("Jobs: %s", await run_all())
            await asyncio.sleep(interval)

    asyncio.run(main())
