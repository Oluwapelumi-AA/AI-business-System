"""Customer records."""

from __future__ import annotations

from tests.conftest import add_member, create_business, create_customer, signup


async def test_create_list_and_archive_customer(new_client):
    c = new_client()
    await signup(c, "cust-owner@example.com")
    biz = await create_business(c)
    customer = await create_customer(c, biz["id"], email="Ada@Example.com", phone="+2348000000000")
    assert customer["email"] == "ada@example.com"  # stored lower-cased

    page = (await c.get(f"/v1/businesses/{biz['id']}/customers")).json()
    assert [x["id"] for x in page["items"]] == [customer["id"]]

    r = await c.patch(f"/v1/businesses/{biz['id']}/customers/{customer['id']}", json={"status": "archived"})
    assert r.status_code == 200 and r.json()["status"] == "archived"

    active_only = (await c.get(f"/v1/businesses/{biz['id']}/customers?status=active")).json()
    assert active_only["items"] == []


async def test_customer_pagination(new_client):
    c = new_client()
    await signup(c, "cust-page@example.com")
    biz = await create_business(c)
    for i in range(5):
        await create_customer(c, biz["id"], name=f"Customer {i}")
    first = (await c.get(f"/v1/businesses/{biz['id']}/customers?limit=3")).json()
    second = (await c.get(f"/v1/businesses/{biz['id']}/customers?limit=3&cursor={first['next_cursor']}")).json()
    ids = [x["id"] for x in first["items"] + second["items"]]
    assert len(ids) == len(set(ids)) == 5


async def test_sales_role_can_manage_customers_support_role_read_only(new_client):
    owner, sales, support = new_client(), new_client(), new_client()
    await signup(owner, "co@example.com")
    await signup(sales, "cs@example.com")
    await signup(support, "cp@example.com")
    biz = await create_business(owner)
    await add_member(owner, sales, biz["id"], "cs@example.com", "sales")
    await add_member(owner, support, biz["id"], "cp@example.com", "support")

    assert (await sales.post(f"/v1/businesses/{biz['id']}/customers", json={"name": "New"})).status_code == 201
    assert (await support.get(f"/v1/businesses/{biz['id']}/customers")).status_code == 200
    r = await support.post(f"/v1/businesses/{biz['id']}/customers", json={"name": "Nope"})
    assert r.status_code == 403


async def test_customers_are_tenant_isolated(new_client):
    a, b = new_client(), new_client()
    await signup(a, "cia@example.com")
    await signup(b, "cib@example.com")
    biz_a = await create_business(a, name="A Ltd")
    biz_b = await create_business(b, name="B Ltd", country_code="GH", currency="GHS", timezone="Africa/Accra")
    customer_b = await create_customer(b, biz_b["id"])

    assert (await a.get(f"/v1/businesses/{biz_a['id']}/customers/{customer_b['id']}")).status_code == 404
