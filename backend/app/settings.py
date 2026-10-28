"""Environment settings.

Every secret and every market-specific value stays out of code. Market
values (currency, time zone, festivals, POS choices, WhatsApp rates) live in
app/data/*.json and on the outlet. This module only reads process env.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

# Loaded once so `uvicorn server:app` picks up backend/.env and a repo-root .env.
load_dotenv(REPO_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env")

logger = logging.getLogger(__name__)

# Obvious on purpose. Refused when ENV=production.
LOCAL_DEV_JWT_SECRET = "local-dev-only-change-me-not-for-production"
LOCAL_DEV_PHONE_PEPPER = "local-dev-phone-pepper-change-me"


@dataclass(frozen=True)
class Settings:
    env: str
    auth_provider: str
    jwt_secret: str
    jwt_expire_hours: int
    auth_expose_reset_token: bool
    phone_hash_pepper: str
    mongo_url: str
    db_name: str
    data_dir: Path
    cors_origins: list[str]
    meta_app_id: str
    meta_app_secret: str
    whatsapp_token: str
    whatsapp_phone_number_id: str
    google_client_id: str
    google_client_secret: str
    pos_api_key: str
    llm_api_key: str
    email_provider: str

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get("ENV", "local").strip().lower()
        jwt_secret = os.environ.get("JWT_SECRET", "").strip() or LOCAL_DEV_JWT_SECRET
        pepper = os.environ.get("PHONE_HASH_PEPPER", "").strip() or LOCAL_DEV_PHONE_PEPPER
        if env == "production":
            if jwt_secret == LOCAL_DEV_JWT_SECRET or pepper == LOCAL_DEV_PHONE_PEPPER:
                raise RuntimeError(
                    "ENV=production requires JWT_SECRET and PHONE_HASH_PEPPER to be set "
                    "to real values. Refusing to start with the local defaults."
                )
        expose_default = "false" if env == "production" else "true"
        expose = os.environ.get("AUTH_EXPOSE_RESET_TOKEN", expose_default).strip().lower() in {
            "1",
            "true",
            "yes",
        }
        data_dir = Path(os.environ.get("DATA_DIR", str(BACKEND_DIR / "var"))).expanduser()
        origins = [
            item.strip()
            for item in os.environ.get(
                "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
            ).split(",")
            if item.strip()
        ]
        return cls(
            env=env,
            auth_provider=os.environ.get("AUTH_PROVIDER", "local").strip().lower() or "local",
            jwt_secret=jwt_secret,
            jwt_expire_hours=int(os.environ.get("JWT_EXPIRE_HOURS", "168")),
            auth_expose_reset_token=expose,
            phone_hash_pepper=pepper,
            mongo_url=os.environ.get("MONGO_URL", "").strip(),
            db_name=os.environ.get("DB_NAME", "cinex360").strip() or "cinex360",
            data_dir=data_dir,
            cors_origins=origins,
            meta_app_id=os.environ.get("META_APP_ID", "").strip(),
            meta_app_secret=os.environ.get("META_APP_SECRET", "").strip(),
            whatsapp_token=os.environ.get("WHATSAPP_TOKEN", "").strip(),
            whatsapp_phone_number_id=os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
            google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
            pos_api_key=os.environ.get("POS_API_KEY", "").strip(),
            llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
            email_provider=os.environ.get("EMAIL_PROVIDER", "log").strip().lower() or "log",
        )


def warn_about_local_defaults(settings: Settings) -> None:
    """Say, in the server log, what this process will not do."""
    if settings.auth_provider != "local":
        logger.warning(
            "AUTH_PROVIDER=%s is not implemented. Sprint 1 only includes the local provider.",
            settings.auth_provider,
        )
    else:
        logger.warning(
            "AUTH_PROVIDER=local stores passwords itself. The spec asks for a managed "
            "auth provider once one is chosen. No email is sent."
        )
    if settings.jwt_secret == LOCAL_DEV_JWT_SECRET:
        logger.warning("JWT_SECRET is the local default. Fine on a laptop, not on a server.")
    logger.warning(
        "Meta, WhatsApp, Google Business Profile, live POS and the LLM are stubs. "
        "This process does not send messages or publish posts."
    )
