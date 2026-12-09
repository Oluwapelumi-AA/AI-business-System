"""Cross-tenant access suite.

Enumerates every tenant-scoped route automatically, so a new endpoint is covered
without anyone remembering to add a test. A user who is a full owner of business A
must get 404 for business B's resources, both via B's URL and by smuggling B's
resource IDs into A's URL.
"""

from __future__ import annotations

import re

from tests.conftest import (
    add_member,
    create_business,
    create_category,
    create_customer,
    create_product,
    latest_email_token,
    role_id,
    signup,
)

BODIES = {
    ("PATCH", "/v1/businesses/{business_id}"): {"name": "pwned"},
    ("POST", "/v1/businesses/{business_id}/invitations"): {"email": "evil@example.com", "role_id": "{role_id}"},
    ("PATCH", "/v1/businesses/{business_id}/members/{member_id}"): {"role_id": "{role_id}"},
    ("POST", "/v1/businesses/{business_id}/roles"): {"name": "x", "permissions": ["business.read"]},
    ("PATCH", "/v1/businesses/{business_id}/roles/{role_id}"): {"name": "x"},
    ("POST", "/v1/businesses/{business_id}/categories"): {"name": "x"},
    ("PATCH", "/v1/businesses/{business_id}/categories/{category_id}"): {"name": "x"},
    ("POST", "/v1/businesses/{business_id}/products"): {"kind": "product", "name": "x", "price_minor": 100},
    ("PATCH", "/v1/businesses/{business_id}/products/{product_id}"): {"name": "x"},
    ("POST", "/v1/businesses/{business_id}/customers"): {"name": "x"},
    ("PATCH", "/v1/businesses/{business_id}/customers/{customer_id}"): {"name": "x"},
}


def tenant_routes() -> list[tuple[str, str]]:
    from app.modules.catalog.router import router as catalog_router
    from app.modules.customers.router import router as customers_router
    from app.modules.tenancy.router import router as tenancy_router

    routes = []
    for router in (tenancy_router, catalog_router, customers_router):
        for r in router.routes:
            if "{business_id}" in r.path:
                for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                    routes.append((m, r.path))
    return routes


def _fill(template, ids: dict[str, str]):
    if isinstance(template, dict):
        return {k: _fill(v, ids) for k, v in template.items()}
    if isinstance(template, list):
        return [_fill(v, ids) for v in template]
    if isinstance(template, str):
        return re.sub(r"\{(\w+)\}", lambda m: ids[m.group(1)], template)
    return template


async def _setup(new_client):
    a, b, b_member = new_client(), new_client(), new_client()
    await signup(a, "a@example.com")
    await signup(b, "b@example.com")
    await signup(b_member, "bm@example.com")
    biz_a = await create_business(a, name="A Ltd")
    biz_b = await create_business(b, name="B Ltd", country_code="GH", currency="GHS", timezone="Africa/Accra")
    await add_member(b, b_member, biz_b["id"], "bm@example.com", "sales")
    custom = await b.post(
        f"/v1/businesses/{biz_b['id']}/roles", json={"name": "B custom", "permissions": ["business.read"]}
    )
    rid = await role_id(b, biz_b["id"], "manager")
    inv = await b.post(
        f"/v1/businesses/{biz_b['id']}/invitations", json={"email": "pending@example.com", "role_id": rid}
    )
    category = await create_category(b, biz_b["id"])
    product = await create_product(b, biz_b["id"], category_id=category["id"])
    customer = await create_customer(b, biz_b["id"])
    members_b = (await b.get(f"/v1/businesses/{biz_b['id']}/members")).json()
    b_ids = {
        "business_id": biz_b["id"],
        "member_id": next(m["id"] for m in members_b if m["email"] == "bm@example.com"),
        "role_id": custom.json()["id"],
        "invitation_id": inv.json()["id"],
        "category_id": category["id"],
        "product_id": product["id"],
        "customer_id": customer["id"],
    }
    return a, b, biz_a, biz_b, b_ids


async def test_every_tenant_route_is_isolated(new_client):
    a, b, biz_a, biz_b, b_ids = await _setup(new_client)
    routes = tenant_routes()
    assert len(routes) >= 14, routes  # guards against the enumeration silently finding nothing

    for method, path in routes:
        body = BODIES.get((method, path))
        # 1. A uses B's business ID directly.
        url = _fill(path, b_ids)
        r = await a.request(method, url, json=_fill(body, b_ids) if body else None)
        assert r.status_code == 404, f"{method} {url} -> {r.status_code} {r.text}"

        # 2. A uses its own business ID with B's nested resource IDs.
        if path.count("{") > 1 or (body and "{role_id}" in str(body)):
            mixed = {**b_ids, "business_id": biz_a["id"]}
            url = _fill(path, mixed)
            r = await a.request(method, url, json=_fill(body, mixed) if body else None)
            assert r.status_code == 404, f"{method} {url} -> {r.status_code} {r.text}"

    # B's data is untouched.
    assert (await b.get(f"/v1/businesses/{biz_b['id']}")).json()["name"] == "B Ltd"
    assert len((await b.get(f"/v1/businesses/{biz_b['id']}/members")).json()) == 2
    assert [x["id"] for x in (await a.get("/v1/businesses")).json()] == [biz_a["id"]]


async def test_unknown_business_id_is_404(new_client):
    c = new_client()
    await signup(c, "u@example.com")
    r = await c.get("/v1/businesses/0192f0a0-0000-7000-8000-000000000000")
    assert r.status_code == 404


async def test_invitation_token_cannot_be_redirected_to_another_tenant(new_client):
    a, b, biz_a, biz_b, _ = await _setup(new_client)
    token = latest_email_token("pending@example.com", "invited")
    _, secret = token.split(".", 1)
    import base64
    import uuid

    forged_prefix = base64.urlsafe_b64encode(uuid.UUID(biz_a["id"]).bytes).decode().rstrip("=")
    invitee = new_client()
    await signup(invitee, "pending@example.com")
    r = await invitee.post("/v1/invitations/accept", json={"token": f"{forged_prefix}.{secret}"})
    assert r.status_code == 422
    assert (await invitee.get(f"/v1/businesses/{biz_a['id']}")).status_code == 404
