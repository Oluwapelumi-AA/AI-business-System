"""Product categories, products and services."""

from __future__ import annotations

from tests.conftest import add_member, create_business, create_category, create_product, signup


async def test_create_and_list_products(new_client):
    c = new_client()
    await signup(c, "cat-owner@example.com")
    biz = await create_business(c)
    cat = await create_category(c, biz["id"], name="Dresses")
    product = await create_product(c, biz["id"], category_id=cat["id"], sku="DRS-001")
    assert product["status"] == "active" and product["category_id"] == cat["id"]

    page = (await c.get(f"/v1/businesses/{biz['id']}/products")).json()
    assert [p["id"] for p in page["items"]] == [product["id"]]
    assert page["next_cursor"] is None


async def test_service_cannot_track_inventory(new_client):
    c = new_client()
    await signup(c, "svc@example.com")
    biz = await create_business(c)
    r = await c.post(
        f"/v1/businesses/{biz['id']}/products",
        json={"kind": "service", "name": "Alterations", "track_inventory": True},
    )
    assert r.status_code == 422


async def test_update_product_archives_and_clears_stock_when_tracking_disabled(new_client):
    c = new_client()
    await signup(c, "upd@example.com")
    biz = await create_business(c)
    product = await create_product(c, biz["id"], track_inventory=True, stock_qty=10)
    assert product["stock_qty"] == 10

    r = await c.patch(f"/v1/businesses/{biz['id']}/products/{product['id']}", json={"track_inventory": False})
    assert r.status_code == 200 and r.json()["stock_qty"] == 0

    r = await c.patch(f"/v1/businesses/{biz['id']}/products/{product['id']}", json={"status": "archived"})
    assert r.status_code == 200 and r.json()["status"] == "archived"


async def test_duplicate_sku_is_rejected(new_client):
    c = new_client()
    await signup(c, "sku@example.com")
    biz = await create_business(c)
    await create_product(c, biz["id"], sku="ONE")
    r = await c.post(f"/v1/businesses/{biz['id']}/products", json={"kind": "product", "name": "Other", "sku": "ONE"})
    assert r.status_code == 409


async def test_category_delete_blocked_while_in_use_then_allowed(new_client):
    c = new_client()
    await signup(c, "cat2@example.com")
    biz = await create_business(c)
    cat = await create_category(c, biz["id"])
    product = await create_product(c, biz["id"], category_id=cat["id"])

    r = await c.delete(f"/v1/businesses/{biz['id']}/categories/{cat['id']}")
    assert r.status_code == 409

    await c.patch(f"/v1/businesses/{biz['id']}/products/{product['id']}", json={"category_id": None})
    r = await c.delete(f"/v1/businesses/{biz['id']}/categories/{cat['id']}")
    assert r.status_code == 204


async def test_inventory_role_can_manage_catalog_sales_role_cannot(new_client):
    owner, inv, sales = new_client(), new_client(), new_client()
    await signup(owner, "io@example.com")
    await signup(inv, "iv@example.com")
    await signup(sales, "sl@example.com")
    biz = await create_business(owner)
    await add_member(owner, inv, biz["id"], "iv@example.com", "inventory")
    await add_member(owner, sales, biz["id"], "sl@example.com", "sales")

    assert (await inv.post(f"/v1/businesses/{biz['id']}/categories", json={"name": "Shoes"})).status_code == 201
    r = await sales.post(f"/v1/businesses/{biz['id']}/categories", json={"name": "Bags"})
    assert r.status_code == 403
    # Sales can still read the catalogue.
    assert (await sales.get(f"/v1/businesses/{biz['id']}/products")).status_code == 200


async def test_products_are_tenant_isolated_by_id_smuggling(new_client):
    a, b = new_client(), new_client()
    await signup(a, "pa@example.com")
    await signup(b, "pb@example.com")
    biz_a = await create_business(a, name="A Ltd")
    biz_b = await create_business(b, name="B Ltd", country_code="GH", currency="GHS", timezone="Africa/Accra")
    product_b = await create_product(b, biz_b["id"])

    r = await a.get(f"/v1/businesses/{biz_a['id']}/products/{product_b['id']}")
    assert r.status_code == 404
