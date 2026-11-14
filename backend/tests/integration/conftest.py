"""Integration test fixtures: the real FastAPI app, called in-process, on the test database.

Emails are captured in `outbox` instead of being sent. Each client gets its own fake IP address,
so rate limits in one test can't affect another.
"""
import random
import re
import uuid
from contextlib import AsyncExitStack

import httpx
import pytest

PASSWORD = "correct-horse-battery"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def outbox(monkeypatch):
    import emailer
    sent = []

    async def capture(to, subject, text):
        sent.append({"to": to, "subject": subject, "text": text})

    monkeypatch.setattr(emailer, "send", capture)
    return sent


@pytest.fixture
async def make_client(outbox):
    """Factory for API clients; each keeps its own cookies (one per signed-in person)."""
    from server import app
    async with AsyncExitStack() as stack:
        async def factory(ip=None):
            ip = ip or f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
            transport = httpx.ASGITransport(app=app, client=(ip, 50000))
            return await stack.enter_async_context(httpx.AsyncClient(transport=transport, base_url="http://test"))
        yield factory


@pytest.fixture
async def client(make_client):
    return await make_client()


def unique_email(prefix="test"):
    return f"{prefix}_{uuid.uuid4().hex[:12]}@example.com"


async def signup(client, email=None, password=PASSWORD, name="TEST Owner", business="TEST Bistro"):
    r = await client.post("/api/auth/signup", json={
        "full_name": name, "email": email or unique_email(), "password": password, "business_name": business,
    })
    assert r.status_code == 201, r.text
    return r.json()


def link_token(outbox, to, path):
    """The token from the most recent email to `to` containing a link to `path`."""
    for mail in reversed(outbox):
        if mail["to"] == to:
            m = re.search(rf"{re.escape(path)}\?token=([\w-]+)", mail["text"])
            if m:
                return m.group(1)
    raise AssertionError(f"No email to {to} with a {path} link; outbox: {[m['subject'] for m in outbox]}")
