"""Shared test setup.

Unit and integration tests run against a separate database, `cinex360_test`, which is created
(if needed) and migrated to the latest schema before any test runs. The development database
is never touched by them. The older tests in tests/*.py still call a running server on
localhost:8001 and use whatever database that server uses.
"""
import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parent.parent
# Parallel work (several checkouts at once) can give each its own database with TEST_DB=cinex360_test_<name>
TEST_DB = os.environ.get("TEST_DB", "cinex360_test")

_dev_url = os.environ.get("DATABASE_URL") or dotenv_values(BACKEND / ".env")["DATABASE_URL"]
_base, _, _ = _dev_url.rpartition("/")
TEST_DATABASE_URL = f"{_base}/{TEST_DB}"

# Must be set before the app (db.py) is imported anywhere in the test process
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["DB_NULL_POOL"] = "1"
os.environ["JOBS_ENABLED"] = "false"
# Tests never call paid AI services, even when keys are configured; AI code paths are tested with fakes
os.environ["AI_TEXT"] = "off"
os.environ["IMAGE_PROVIDER"] = "none"
os.environ["CREDITS_MONTHLY_ALLOWANCE"] = "20"
os.environ["MEDIA_DIR"] = os.path.join(tempfile.gettempdir(), "cinex360-test-media")


async def _ensure_database() -> None:
    import asyncpg
    admin_url = _base.replace("postgresql+asyncpg://", "postgresql://") + "/postgres"
    conn = await asyncpg.connect(admin_url)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB):
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


def pytest_configure(config):
    # Only the main process prepares the database; xdist workers start after this
    if hasattr(config, "workerinput"):
        return
    asyncio.run(_ensure_database())
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND, env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migrating the test database failed:\n{result.stderr}")
