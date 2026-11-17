"""Encrypt (or re-encrypt) every stored connected-account secret with the current SECRETS_KEY.

Run it once after upgrading from a version that stored them in plain text, and after rotating the key
(SECRETS_KEY=new,old, run this, then remove the old key). Safe to run again.

Usage, from the backend folder:
    poetry run python scripts/encrypt_secrets.py
On the server:
    sudo docker compose -f docker-compose.prod.yml run --rm api python scripts/encrypt_secrets.py
"""
import asyncio
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from db import SessionLocal, engine  # noqa: E402
import models  # noqa: E402
import secretbox  # noqa: E402


async def main() -> None:
    changed = 0
    async with SessionLocal() as session:
        for b in (await session.scalars(select(models.Business))).all():
            settings = copy.deepcopy(b.settings or {})
            wifi = settings.get("wifi") or {}
            touched = False
            for brand in ("unifi", "omada"):
                pw = (wifi.get(brand) or {}).get("password")
                if pw:
                    wifi[brand]["password"] = secretbox.reseal(pw)
                    touched = True
            if touched:
                b.settings = settings
                changed += 1
        for s in (await session.scalars(select(models.PosSource))).all():
            cfg = dict(s.config or {})
            if cfg.get("access_token"):
                cfg["access_token"] = secretbox.reseal(cfg["access_token"])
                s.config = cfg
                changed += 1
        await session.commit()
    await engine.dispose()
    print(f"Encrypted secrets in {changed} records")


if __name__ == "__main__":
    asyncio.run(main())
