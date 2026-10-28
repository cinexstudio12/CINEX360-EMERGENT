"""FastAPI application factory.

`server.py` calls create_app() with environment settings. Tests call it with
a temporary data directory so they never touch a developer’s JSON files.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.repo import build_repo
from app.routers import auth, bills, leads, market, meta, onboarding, reference
from app.routers import settings as settings_router
from app.services.clock import utcnow
from app.settings import Settings, warn_about_local_defaults


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        warn_about_local_defaults(app.state.settings)
        repo = app.state.repo
        ensure = getattr(repo, "ensure_indexes", None)
        if ensure:
            await ensure()
        bills.cleanup_old_uploads(app.state.settings)
        yield
        close = getattr(repo, "close", None)
        if close:
            await close()

    app = FastAPI(title="CINEX360 API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.repo = build_repo(settings)
    app.state.now = utcnow

    app.add_middleware(
        CORSMiddleware,
        allow_credentials=True,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for module in (meta, auth, reference, leads, market, onboarding, bills, settings_router):
        app.include_router(module.router)
    return app
