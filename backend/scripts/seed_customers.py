"""Add (or remove) sample customers in a business's workspace, for trying the app locally.

Usage, from the backend folder:
    poetry run python scripts/seed_customers.py you@example.com            # add
    poetry run python scripts/seed_customers.py you@example.com --remove   # take them out again

Every sample customer is tagged "Sample data". Visit dates are relative to today, so all
segments (VIP, Regular, New, At Risk, Lost) show up. Running it twice doesn't duplicate anything.
"""
import asyncio
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select  # noqa: E402

from auth import normalize_email  # noqa: E402
from db import SessionLocal, engine  # noqa: E402
import models  # noqa: E402

SAMPLE_TAG = "Sample data"
SEED_PREFIX = "seed:"

# name, phone, email, birthday, source, tags, consents, [(days ago, hour, amount, party)]
CUSTOMERS = [
    ("Rachel Tan", "9876 0101", "rachel.tan@example.com", "1990-03-14", "instagram", ["VIP"], ["whatsapp", "email"],
     [(1, 19, 86.40, 2), (5, 12, 42.10, 1), (9, 19, 128.70, 4), (13, 20, 64.20, 2), (18, 12, 38.50, 1), (24, 19, 92.80, 3),
      (29, 13, 45.60, 2), (36, 19, 110.30, 4), (44, 20, 58.90, 2), (52, 12, 36.20, 1), (61, 19, 74.50, 2)]),
    ("Marcus Lim", "9876 0102", None, "1985-11-02", "walk_in", ["Office lunch"], ["whatsapp"],
     [(3, 12, 24.80, 1), (10, 12, 26.40, 1), (17, 13, 22.90, 1), (25, 12, 31.10, 2)]),
    ("Nur Aisyah", "9876 0103", "aisyah@example.com", None, "google", ["Family"], ["whatsapp", "sms"],
     [(6, 18, 112.60, 5), (20, 19, 96.30, 4), (27, 18, 134.20, 6)]),
    ("Daniel Koh", "9876 0104", "daniel.koh@example.com", "1979-07-21", "referral", [], ["email"],
     [(8, 20, 68.40, 2), (22, 19, 54.70, 2)]),
    ("Priya Menon", "9876 0105", None, None, "qr", [], ["whatsapp"],
     [(2, 13, 18.90, 1)]),
    ("Arjun Rao", "8765 0106", "arjun.rao@example.com", None, "facebook", [], [],
     [(0, 12, 27.50, 1)]),
    ("Sophia Lee", "9876 0107", "sophia.lee@example.com", "1996-05-30", "instagram", ["Birthday club"], ["whatsapp", "email"],
     [(38, 19, 71.20, 2), (55, 20, 63.80, 2)]),
    ("Wei Ming Ong", "9876 0108", None, None, "walk_in", [], [],
     [(47, 12, 33.60, 1), (70, 13, 29.40, 1), (82, 12, 35.10, 1)]),
    ("Hannah Goh", "9876 0109", "hannah.goh@example.com", None, "google", [], ["email"],
     [(64, 19, 88.90, 3)]),
    ("Kevin Ong", "9876 0110", None, "1988-09-09", "delivery", [], [],
     [(104, 20, 41.30, 2), (131, 19, 52.60, 2)]),
    ("Mei Ling Chua", "9876 0111", "meiling@example.com", "1992-12-18", "referral", ["VIP", "Birthday club"], ["whatsapp", "email", "sms"],
     [(4, 19, 142.50, 4), (11, 20, 98.30, 2), (16, 19, 76.40, 2), (23, 19, 118.60, 4), (30, 20, 84.20, 2), (38, 19, 92.70, 3),
      (45, 19, 66.10, 2), (53, 20, 104.90, 4), (60, 19, 71.30, 2), (68, 19, 89.40, 3)]),
    ("Ravi Kumar", "9876 0112", None, None, "walk_in", ["Office lunch"], [],
     [(15, 12, 21.40, 1), (33, 12, 19.80, 1)]),
]


async def add(email: str) -> None:
    async with SessionLocal() as session:
        user = await session.scalar(select(models.User).where(models.User.email == normalize_email(email)))
        if user is None:
            sys.exit(f"No account with the email {email}.")
        bid = user.business_id
        outlet = await session.scalar(
            select(models.Outlet).where(models.Outlet.business_id == bid).order_by(models.Outlet.created_at).limit(1)
        )

        tags = {t.name: t for t in await session.scalars(select(models.Tag).where(models.Tag.business_id == bid))}
        for name in {SAMPLE_TAG, *[t for c in CUSTOMERS for t in c[5]]}:
            if name not in tags:
                tags[name] = models.Tag(business_id=bid, name=name)
                session.add(tags[name])
        await session.flush()

        from crm import normalize_phone
        now = datetime.now(timezone.utc)
        added = skipped = 0
        for name, phone, mail, birthday, source, tag_names, consents, visits in CUSTOMERS:
            phone = normalize_phone(phone)
            exists = await session.scalar(
                select(models.Customer.id).where(models.Customer.business_id == bid, models.Customer.phone == phone)
            )
            if exists:
                skipped += 1
                continue
            customer = models.Customer(
                business_id=bid, phone=phone, email=mail, full_name=name, acquisition_channel=source,
                birthday=date.fromisoformat(birthday) if birthday else None,
            )
            session.add(customer)
            await session.flush()
            # Backdate the profile to the first visit so "Customer since" looks right
            first = max(v[0] for v in visits)
            customer.created_at = now - timedelta(days=first, hours=1)
            for t in [SAMPLE_TAG, *tag_names]:
                session.add(models.CustomerTag(business_id=bid, customer_id=customer.id, tag_id=tags[t].id))
            for ch in consents:
                session.add(models.CustomerConsent(
                    business_id=bid, customer_id=customer.id, channel=ch, status="granted", source="staff_entry",
                    evidence="Sample data", captured_by_user_id=user.id, captured_at=now - timedelta(days=first),
                ))
            for i, (days_ago, hour, amount, party) in enumerate(visits):
                when = (now - timedelta(days=days_ago)).replace(hour=hour - 8 if hour >= 8 else hour, minute=15 + i % 40, second=0, microsecond=0)
                session.add(models.Visit(
                    business_id=bid, outlet_id=outlet.id, customer_id=customer.id, visited_at=min(when, now),
                    amount=Decimal(str(amount)), party_size=party, source="staff_entry",
                    dedupe_key=f"{SEED_PREFIX}{phone}:{i}", recorded_by_user_id=user.id,
                ))
            added += 1
        await session.commit()
    await engine.dispose()
    print(f"Added {added} sample customers to {user.business.name}" + (f" ({skipped} were already there)" if skipped else "") + ".")


async def remove(email: str) -> None:
    async with SessionLocal() as session:
        user = await session.scalar(select(models.User).where(models.User.email == normalize_email(email)))
        if user is None:
            sys.exit(f"No account with the email {email}.")
        bid = user.business_id
        tag = await session.scalar(select(models.Tag).where(models.Tag.business_id == bid, models.Tag.name == SAMPLE_TAG))
        ids = list(await session.scalars(
            select(models.CustomerTag.customer_id).where(models.CustomerTag.tag_id == tag.id)
        )) if tag else []
        await session.execute(delete(models.Visit).where(models.Visit.business_id == bid, models.Visit.dedupe_key.like(f"{SEED_PREFIX}%")))
        if ids:
            # Visits recorded on these customers outside the seed are kept, just unlinked
            await session.execute(models.Visit.__table__.update().where(models.Visit.customer_id.in_(ids)).values(customer_id=None))
            await session.execute(delete(models.Customer).where(models.Customer.id.in_(ids)))
        if tag:
            await session.delete(tag)
        await session.commit()
    await engine.dispose()
    print(f"Removed {len(ids)} sample customers.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--remove"):
        sys.exit(__doc__)
    asyncio.run(remove(sys.argv[1]) if len(sys.argv) == 3 else add(sys.argv[1]))
