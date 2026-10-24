"""Set a new password for an existing account (local admin tool).

Usage, from the backend folder:
    poetry run python scripts/set_password.py you@example.com

You are asked for the new password twice; it is never shown or stored in plain text.
"""
import asyncio
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from auth import normalize_email, password_hash  # noqa: E402
from db import SessionLocal, engine  # noqa: E402
import models  # noqa: E402


def read_password() -> str:
    if not sys.stdin.isatty():  # piped input, e.g. in automated tests
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("New password (at least 8 characters): ")
    if getpass.getpass("Type it again: ") != first:
        sys.exit("Passwords don't match. Nothing was changed.")
    return first


async def main(email: str) -> None:
    async with SessionLocal() as session:
        user = await session.scalar(select(models.User).where(models.User.email == normalize_email(email)))
        if user is None:
            sys.exit(f"No account with the email {email}.")
        password = read_password()
        if not 8 <= len(password) <= 128:
            sys.exit("Password must be 8 to 128 characters. Nothing was changed.")
        user.password_hash = password_hash.hash(password)
        await session.commit()
    await engine.dispose()
    print(f"Password updated for {user.email}. You can log in now.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1]))
