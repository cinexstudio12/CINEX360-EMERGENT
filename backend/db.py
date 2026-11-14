import os
from pathlib import Path
from typing import AsyncIterator

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# e.g. postgresql+asyncpg://user:password@localhost:5432/cinex360
DATABASE_URL = os.environ['DATABASE_URL']

# Tests run each case in its own event loop, so they use one connection per use instead of a pool
_pool = {"poolclass": NullPool} if os.environ.get("DB_NULL_POOL") == "1" else {}
engine = create_async_engine(DATABASE_URL, pool_pre_ping=True, **_pool)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
