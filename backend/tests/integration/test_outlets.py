"""Integration tests: adding, renaming and archiving outlets."""
import pytest

from .conftest import signup

pytestmark = pytest.mark.anyio


async def test_signup_creates_first_outlet(client):
    await signup(client, business="TEST Kopi Corner")
    outlets = (await client.get("/api/outlets")).json()
    assert [(o["name"], o["archived"]) for o in outlets] == [("TEST Kopi Corner", False)]


async def test_add_rename_and_archive(client):
    await signup(client)
    first = (await client.get("/api/outlets")).json()[0]
    r = await client.post("/api/outlets", json={"name": "  TEST Tampines  ", "address": "1 Tampines Ave"})
    assert r.status_code == 201
    tampines = r.json()
    assert tampines["name"] == "TEST Tampines" and tampines["address"] == "1 Tampines Ave"

    r = await client.patch(f"/api/outlets/{tampines['id']}", json={"name": "TEST Tampines Hub", "address": None})
    assert r.json()["name"] == "TEST Tampines Hub" and r.json()["address"] is None

    assert (await client.patch(f"/api/outlets/{first['id']}", json={"archived": True})).json()["archived"] is True
    assert [o["name"] for o in (await client.get("/api/outlets")).json()] == ["TEST Tampines Hub"]
    assert len((await client.get("/api/outlets", params={"include_archived": True})).json()) == 2

    # The last active outlet can't be archived
    r = await client.patch(f"/api/outlets/{tampines['id']}", json={"archived": True})
    assert r.status_code == 400 and "only active outlet" in r.json()["detail"]

    # Archived outlets can't take new visits; the default outlet skips them
    cid = (await client.post("/api/customers", json={"phone": "93334444"})).json()["id"]
    assert (await client.post(f"/api/customers/{cid}/visits", json={"outlet_id": first["id"]})).status_code == 422
    r = await client.post(f"/api/customers/{cid}/visits", json={"amount": 10})
    assert r.json()["visits"][0]["outlet_name"] == "TEST Tampines Hub"

    # Restoring works
    assert (await client.patch(f"/api/outlets/{first['id']}", json={"archived": False})).json()["archived"] is False


async def test_outlets_are_private_to_the_business(make_client):
    a, b = await make_client(), await make_client()
    await signup(a)
    await signup(b)
    a_outlet = (await a.get("/api/outlets")).json()[0]["id"]
    assert (await b.patch(f"/api/outlets/{a_outlet}", json={"name": "Hacked"})).status_code == 404
    assert (await a.get("/api/outlets")).json()[0]["name"] == "TEST Bistro"
