"""Business onboarding, invitations, roles, privilege rules, idempotency and audit."""

from __future__ import annotations

import pytest

from tests.conftest import BUSINESS, add_member, create_business, latest_email_token, role_id, signup, superuser_conn


async def test_create_business_seeds_roles_and_owner(new_client):
    c = new_client()
    await signup(c, "owner@example.com")
    biz = await create_business(c)
    assert biz["country_code"] == "NG" and biz["currency"] == "NGN"
    mine = (await c.get("/v1/businesses")).json()
    assert [(b["id"], b["role_key"]) for b in mine] == [(biz["id"], "owner")]
    roles = (await c.get(f"/v1/businesses/{biz['id']}/roles")).json()
    assert {r["key"] for r in roles} == {
        "owner",
        "admin",
        "manager",
        "finance",
        "sales",
        "support",
        "inventory",
        "readonly",
    }


@pytest.mark.parametrize(
    "override, field",
    [
        ({"country_code": "XX"}, "country_code"),
        ({"currency": "ABC"}, "currency"),
        ({"timezone": "Mars/Base"}, "timezone"),
        ({"default_language": "english"}, "default_language"),
    ],
)
async def test_business_reference_data_validated(new_client, override, field):
    c = new_client()
    await signup(c, f"ref-{field}@example.com")
    r = await c.post("/v1/businesses", json={**BUSINESS, **override})
    assert r.status_code == 422
    assert field in str(r.json()["error"]["details"])


async def test_multiple_african_markets_and_blocked_country(new_client):
    c = new_client()
    await signup(c, "multi@example.com")
    await create_business(
        c, name="Abidjan Shop", country_code="CI", currency="XOF", timezone="Africa/Abidjan", default_language="fr-CI"
    )
    await create_business(c, name="Nairobi Studio", country_code="KE", currency="KES", timezone="Africa/Nairobi")
    assert len((await c.get("/v1/businesses")).json()) == 2
    r = await c.post(
        "/v1/businesses", json={**BUSINESS, "country_code": "RW", "currency": "RWF", "timezone": "Africa/Kigali"}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "country_unavailable"


async def test_idempotent_business_creation(new_client):
    c = new_client()
    await signup(c, "idem@example.com")
    h = {"Idempotency-Key": "create-1"}
    a = await c.post("/v1/businesses", json=BUSINESS, headers=h)
    b = await c.post("/v1/businesses", json=BUSINESS, headers=h)
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] == b.json()["id"]
    assert len((await c.get("/v1/businesses")).json()) == 1
    clash = await c.post("/v1/businesses", json={**BUSINESS, "name": "Other"}, headers=h)
    assert clash.status_code == 422 and clash.json()["error"]["code"] == "idempotency_mismatch"


async def test_concurrent_duplicate_requests_create_one_business(new_client):
    import asyncio

    c = new_client()
    await signup(c, "race@example.com")
    h = {"Idempotency-Key": "race-1"}
    results = await asyncio.gather(*(c.post("/v1/businesses", json=BUSINESS, headers=h) for _ in range(5)))
    created = {r.json()["id"] for r in results if r.status_code == 201}
    assert len(created) == 1
    assert all(r.status_code in (201, 409) for r in results)
    assert len((await c.get("/v1/businesses")).json()) == 1


async def test_invitation_flow_and_permissions(new_client):
    owner, sales = new_client(), new_client()
    await signup(owner, "boss@example.com")
    await signup(sales, "rep@example.com")
    biz = await create_business(owner)
    await add_member(owner, sales, biz["id"], "rep@example.com", "sales")

    assert (await sales.get(f"/v1/businesses/{biz['id']}")).status_code == 200
    # Sales has no members.* or business.update permission.
    assert (await sales.get(f"/v1/businesses/{biz['id']}/members")).status_code == 403
    assert (await sales.patch(f"/v1/businesses/{biz['id']}", json={"name": "Hacked"})).status_code == 403
    members = (await owner.get(f"/v1/businesses/{biz['id']}/members")).json()
    assert {m["email"]: m["role_key"] for m in members} == {"boss@example.com": "owner", "rep@example.com": "sales"}


async def test_invitation_bound_to_invited_email(new_client):
    owner, intruder = new_client(), new_client()
    await signup(owner, "o2@example.com")
    await signup(intruder, "intruder@example.com")
    biz = await create_business(owner)
    rid = await role_id(owner, biz["id"], "manager")
    await owner.post(f"/v1/businesses/{biz['id']}/invitations", json={"email": "friend@example.com", "role_id": rid})
    token = latest_email_token("friend@example.com", "invited")
    r = await intruder.post("/v1/invitations/accept", json={"token": token})
    assert r.status_code == 422
    assert (await intruder.get(f"/v1/businesses/{biz['id']}")).status_code == 404


async def test_admin_cannot_grant_owner_or_change_own_role(new_client):
    owner, admin, staff = new_client(), new_client(), new_client()
    await signup(owner, "own@example.com")
    await signup(admin, "adm@example.com")
    await signup(staff, "staff@example.com")
    biz = await create_business(owner)
    await add_member(owner, admin, biz["id"], "adm@example.com", "admin")
    await add_member(owner, staff, biz["id"], "staff@example.com", "readonly")
    members = {m["email"]: m["id"] for m in (await owner.get(f"/v1/businesses/{biz['id']}/members")).json()}
    owner_role = await role_id(owner, biz["id"], "owner")

    r = await admin.patch(
        f"/v1/businesses/{biz['id']}/members/{members['staff@example.com']}", json={"role_id": owner_role}
    )
    assert r.status_code == 403
    r = await admin.patch(
        f"/v1/businesses/{biz['id']}/members/{members['adm@example.com']}", json={"role_id": owner_role}
    )
    assert r.status_code == 403
    r = await admin.post(
        f"/v1/businesses/{biz['id']}/invitations", json={"email": "x@example.com", "role_id": owner_role}
    )
    assert r.status_code == 403
    r = await admin.delete(f"/v1/businesses/{biz['id']}/members/{members['own@example.com']}")
    assert r.status_code == 403


async def test_last_owner_is_protected(new_client):
    owner, co = new_client(), new_client()
    await signup(owner, "solo@example.com")
    await signup(co, "co@example.com")
    biz = await create_business(owner)
    await add_member(owner, co, biz["id"], "co@example.com", "owner")
    members = {m["email"]: m["id"] for m in (await owner.get(f"/v1/businesses/{biz['id']}/members")).json()}
    readonly = await role_id(owner, biz["id"], "readonly")
    # Two owners: demoting one is allowed.
    r = await owner.patch(f"/v1/businesses/{biz['id']}/members/{members['co@example.com']}", json={"role_id": readonly})
    assert r.status_code == 204
    # The remaining sole owner cannot leave.
    r = await owner.delete(f"/v1/businesses/{biz['id']}/members/{members['solo@example.com']}")
    assert r.status_code == 409


async def test_role_changes_require_recent_password(new_client):
    owner, staff = new_client(), new_client()
    await signup(owner, "re@example.com")
    await signup(staff, "re-staff@example.com")
    biz = await create_business(owner)
    await add_member(owner, staff, biz["id"], "re-staff@example.com", "readonly")
    with superuser_conn() as conn:
        conn.execute("update sessions set reauthenticated_at = now() - interval '1 hour'")
    members = {m["email"]: m["id"] for m in (await owner.get(f"/v1/businesses/{biz['id']}/members")).json()}
    manager = await role_id(owner, biz["id"], "manager")
    url = f"/v1/businesses/{biz['id']}/members/{members['re-staff@example.com']}"
    r = await owner.patch(url, json={"role_id": manager})
    assert r.status_code == 403 and r.json()["error"]["code"] == "reauth_required"
    assert (await owner.post("/v1/auth/reauthenticate", json={"password": "wrong password!!"})).status_code == 401
    assert (
        await owner.post("/v1/auth/reauthenticate", json={"password": "correct horse battery staple"})
    ).status_code == 200
    assert (await owner.patch(url, json={"role_id": manager})).status_code == 204


async def test_custom_roles_cannot_exceed_creator(new_client):
    owner, manager = new_client(), new_client()
    await signup(owner, "cr@example.com")
    await signup(manager, "cr-mgr@example.com")
    biz = await create_business(owner)
    r = await owner.post(f"/v1/businesses/{biz['id']}/roles", json={"name": "Bad", "permissions": ["payments.refund"]})
    assert r.status_code == 422
    r = await owner.post(
        f"/v1/businesses/{biz['id']}/roles", json={"name": "Viewer+", "permissions": ["business.read", "members.read"]}
    )
    assert r.status_code == 201
    # Give a manager roles.manage via a custom role, then check they cannot escalate beyond it.
    r = await owner.post(
        f"/v1/businesses/{biz['id']}/roles",
        json={"name": "Role admin", "permissions": ["business.read", "roles.read", "roles.manage"]},
    )
    role_admin = r.json()["id"]
    rid_inv = await role_id(owner, biz["id"], "readonly")
    await owner.post(
        f"/v1/businesses/{biz['id']}/invitations", json={"email": "cr-mgr@example.com", "role_id": rid_inv}
    )
    await manager.post("/v1/invitations/accept", json={"token": latest_email_token("cr-mgr@example.com", "invited")})
    members = {m["email"]: m["id"] for m in (await owner.get(f"/v1/businesses/{biz['id']}/members")).json()}
    await owner.patch(
        f"/v1/businesses/{biz['id']}/members/{members['cr-mgr@example.com']}", json={"role_id": role_admin}
    )
    r = await manager.post(
        f"/v1/businesses/{biz['id']}/roles", json={"name": "Escalate", "permissions": ["members.manage"]}
    )
    assert r.status_code == 403
    system = await role_id(owner, biz["id"], "admin")
    r = await manager.patch(f"/v1/businesses/{biz['id']}/roles/{system}", json={"permissions": ["business.read"]})
    assert r.status_code == 403


async def test_audit_log_records_and_chain_verifies(new_client):
    c = new_client()
    await signup(c, "audit@example.com")
    biz = await create_business(c)
    await c.patch(f"/v1/businesses/{biz['id']}", json={"name": "Renamed"})
    page = (await c.get(f"/v1/businesses/{biz['id']}/audit-events?verify=true")).json()
    actions = [e["action"] for e in page["items"]]
    assert "business.created" in actions and "business.updated" in actions
    assert page["chain_intact"] is True

    # Tampering (only possible for a superuser bypassing the trigger) is detected.
    with superuser_conn() as conn:
        conn.execute("set session_replication_role = replica")
        conn.execute("update audit_events set data = '{\"name\": \"forged\"}' where action = 'business.updated'")
    page = (await c.get(f"/v1/businesses/{biz['id']}/audit-events?verify=true")).json()
    assert page["chain_intact"] is False


async def test_audit_pagination(new_client):
    c = new_client()
    await signup(c, "page@example.com")
    biz = await create_business(c)
    for i in range(5):
        await c.patch(f"/v1/businesses/{biz['id']}", json={"name": f"Name {i}"})
    first = (await c.get(f"/v1/businesses/{biz['id']}/audit-events?limit=3")).json()
    second = (await c.get(f"/v1/businesses/{biz['id']}/audit-events?limit=3&cursor={first['next_cursor']}")).json()
    ids = [e["id"] for e in first["items"] + second["items"]]
    assert len(ids) == len(set(ids)) == 6


async def test_my_access_reports_role_and_permissions(new_client):
    owner, rep = new_client(), new_client()
    await signup(owner, "acc@example.com")
    await signup(rep, "acc-rep@example.com")
    biz = await create_business(owner)
    await add_member(owner, rep, biz["id"], "acc-rep@example.com", "sales")
    mine = (await owner.get(f"/v1/businesses/{biz['id']}/me")).json()
    assert mine["role_key"] == "owner" and "roles.manage" in mine["permissions"]
    theirs = (await rep.get(f"/v1/businesses/{biz['id']}/me")).json()
    assert theirs["role_key"] == "sales"
    assert set(theirs["permissions"]) == {"business.read", "catalog.read", "customers.read", "customers.manage"}
