"""Integration tests: invitations, roles, removing team members, and who can do what."""
import pytest

from .conftest import PASSWORD, link_token, signup, unique_email

pytestmark = pytest.mark.anyio


async def verified_owner(make_client, outbox, business="TEST Bistro"):
    owner = await make_client()
    email = unique_email("owner")
    await signup(owner, email=email, business=business)
    await owner.post("/api/auth/verify-email", json={"token": link_token(outbox, email, "/verify-email")})
    return owner


async def invite_and_join(owner, make_client, outbox, role="staff", name="TEST Staff"):
    email = unique_email(role)
    r = await owner.post("/api/team/invitations", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    member = await make_client()
    r = await member.post("/api/auth/accept-invitation", json={
        "token": link_token(outbox, email, "/accept-invite"), "full_name": name, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return member, r.json()


async def test_invite_and_accept(make_client, outbox):
    owner = await verified_owner(make_client, outbox, business="TEST Noodle Bar")
    email = unique_email("staff")
    r = await owner.post("/api/team/invitations", json={"email": email.upper(), "role": "manager"})
    assert r.status_code == 201
    assert [(i["email"], i["role"]) for i in r.json()["invitations"]] == [(email, "manager")]
    mail = outbox[-1]
    assert mail["to"] == email and "TEST Noodle Bar" in mail["subject"]

    token = link_token(outbox, email, "/accept-invite")
    anon = await make_client()
    info = (await anon.get(f"/api/auth/invitations/{token}")).json()
    assert info == {"email": email, "role": "manager", "business_name": "TEST Noodle Bar", "invited_by": "TEST Owner"}

    r = await anon.post("/api/auth/accept-invitation", json={"token": token, "full_name": "Daniel Tan", "password": PASSWORD})
    assert r.status_code == 201
    joined = r.json()
    assert joined["role"] == "manager" and joined["email_verified"] is True
    assert joined["business"]["name"] == "TEST Noodle Bar"
    # Signed in straight away, and the invitation can't be used again
    assert (await anon.get("/api/auth/me")).json()["email"] == email
    assert (await anon.post("/api/auth/accept-invitation", json={"token": token, "full_name": "X", "password": PASSWORD})).status_code == 400

    team = (await owner.get("/api/team")).json()
    assert sorted(m["role"] for m in team["members"]) == ["manager", "owner"]
    assert team["invitations"] == []


async def test_invite_rules(make_client, outbox):
    owner = await verified_owner(make_client, outbox)
    # Unverified owners can't invite
    unverified = await make_client()
    await signup(unverified)
    assert (await unverified.post("/api/team/invitations", json={"email": unique_email(), "role": "staff"})).status_code == 403
    # Only manager or staff can be invited
    assert (await owner.post("/api/team/invitations", json={"email": unique_email(), "role": "owner"})).status_code == 422
    # People with an account already can't be invited
    existing = unique_email()
    await signup(await make_client(), email=existing)
    r = await owner.post("/api/team/invitations", json={"email": existing, "role": "staff"})
    assert r.status_code == 409


async def test_reinvite_replaces_old_link_and_revoke(make_client, outbox):
    owner = await verified_owner(make_client, outbox)
    email = unique_email()
    await owner.post("/api/team/invitations", json={"email": email, "role": "staff"})
    first = link_token(outbox, email, "/accept-invite")
    r = await owner.post("/api/team/invitations", json={"email": email, "role": "manager"})
    second = link_token(outbox, email, "/accept-invite")
    assert len(r.json()["invitations"]) == 1 and r.json()["invitations"][0]["role"] == "manager"
    anon = await make_client()
    assert (await anon.get(f"/api/auth/invitations/{first}")).status_code == 400
    assert (await anon.get(f"/api/auth/invitations/{second}")).status_code == 200

    inv_id = r.json()["invitations"][0]["id"]
    assert (await owner.delete(f"/api/team/invitations/{inv_id}")).json()["invitations"] == []
    assert (await anon.get(f"/api/auth/invitations/{second}")).status_code == 400


async def test_roles_limit_what_people_can_do(make_client, outbox):
    owner = await verified_owner(make_client, outbox)
    staff, _ = await invite_and_join(owner, make_client, outbox, "staff")
    manager, _ = await invite_and_join(owner, make_client, outbox, "manager", name="TEST Manager")

    # Staff: customers yes, POS imports and team no
    r = await staff.post("/api/customers", json={"phone": "91112222"})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert (await staff.post(f"/api/customers/{cid}/visits", json={"amount": 12})).status_code == 201
    assert (await staff.get("/api/pos/imports")).status_code == 403
    assert (await staff.get("/api/team")).status_code == 403
    assert (await staff.delete(f"/api/customers/{cid}")).status_code == 403
    assert (await staff.post("/api/outlets", json={"name": "New"})).status_code == 403

    # Manager: POS and outlets yes, team changes no
    assert (await manager.get("/api/pos/imports")).status_code == 200
    assert (await manager.get("/api/team")).status_code == 200
    assert (await manager.post("/api/team/invitations", json={"email": unique_email(), "role": "staff"})).status_code == 403
    assert (await manager.post("/api/outlets", json={"name": "TEST Tampines"})).status_code == 201

    # Everyone in the business sees the same customers
    assert (await manager.get("/api/customers")).json()["total"] == 1


async def test_change_role_and_remove_member(make_client, outbox):
    owner = await verified_owner(make_client, outbox)
    staff, joined = await invite_and_join(owner, make_client, outbox, "staff")
    me = next(m for m in (await owner.get("/api/team")).json()["members"] if m["is_you"])

    assert (await owner.patch(f"/api/team/members/{me['id']}", json={"role": "staff"})).status_code == 400
    r = await owner.patch(f"/api/team/members/{joined['id']}", json={"role": "manager"})
    assert next(m for m in r.json()["members"] if m["id"] == joined["id"])["role"] == "manager"
    assert (await staff.get("/api/pos/imports")).status_code == 200  # new role applies immediately

    assert (await owner.delete(f"/api/team/members/{me['id']}")).status_code == 400
    r = await owner.delete(f"/api/team/members/{joined['id']}")
    assert [m["role"] for m in r.json()["members"]] == ["owner"]
    # Removing someone ends their session
    assert (await staff.get("/api/auth/me")).status_code == 401


async def test_other_business_cannot_manage_team(make_client, outbox):
    owner = await verified_owner(make_client, outbox)
    _, joined = await invite_and_join(owner, make_client, outbox, "staff")
    stranger = await verified_owner(make_client, outbox, business="TEST Other")
    assert (await stranger.delete(f"/api/team/members/{joined['id']}")).status_code == 404
    assert (await stranger.patch(f"/api/team/members/{joined['id']}", json={"role": "owner"})).status_code == 404
    assert len((await stranger.get("/api/team")).json()["members"]) == 1
