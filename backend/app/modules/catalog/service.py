"""Product categories, products and services."""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.ids import new_id
from app.modules.audit import service as audit
from app.modules.catalog.models import Product, ProductCategory
from app.modules.catalog.schemas import CategoryCreateIn, CategoryUpdateIn, ProductCreateIn, ProductUpdateIn
from app.modules.tenancy.deps import TenantContext


def _now() -> datetime:
    return datetime.now(UTC)


def _json_safe(v: object) -> object:
    return str(v) if isinstance(v, uuid.UUID) else v


# ------------------------------------------------------------------ categories ----


async def create_category(db: AsyncSession, tc: TenantContext, data: CategoryCreateIn) -> ProductCategory:
    category = ProductCategory(id=new_id(), tenant_id=tc.tenant_id, name=data.name)
    db.add(category)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise Conflict("A category with this name already exists.") from exc
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="category.created",
        resource_type="product_category",
        resource_id=category.id,
        data={"name": category.name},
    )
    return category


async def list_categories(db: AsyncSession, tc: TenantContext) -> list[ProductCategory]:
    return list(
        (
            await db.execute(
                select(ProductCategory).where(ProductCategory.tenant_id == tc.tenant_id).order_by(ProductCategory.name)
            )
        ).scalars()
    )


async def _get_category(db: AsyncSession, tc: TenantContext, category_id: uuid.UUID) -> ProductCategory:
    category = (
        await db.execute(
            select(ProductCategory).where(ProductCategory.id == category_id, ProductCategory.tenant_id == tc.tenant_id)
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFound()
    return category


async def update_category(
    db: AsyncSession, tc: TenantContext, category_id: uuid.UUID, data: CategoryUpdateIn
) -> ProductCategory:
    category = await _get_category(db, tc, category_id)
    before = category.name
    category.name = data.name
    try:
        await db.flush()
    except IntegrityError as exc:
        raise Conflict("A category with this name already exists.") from exc
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="category.updated",
        resource_type="product_category",
        resource_id=category.id,
        data={"before": before, "after": category.name},
    )
    return category


async def delete_category(db: AsyncSession, tc: TenantContext, category_id: uuid.UUID) -> None:
    category = await _get_category(db, tc, category_id)
    in_use = (
        await db.execute(select(func.count()).select_from(Product).where(Product.category_id == category.id))
    ).scalar_one()
    if in_use:
        raise Conflict("This category is assigned to products.")
    await db.delete(category)
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="category.deleted",
        resource_type="product_category",
        resource_id=category_id,
    )


# ------------------------------------------------------------------ products ----


async def _validate_category(db: AsyncSession, tc: TenantContext, category_id: uuid.UUID | None) -> None:
    if category_id is not None:
        await _get_category(db, tc, category_id)


async def create_product(db: AsyncSession, tc: TenantContext, data: ProductCreateIn) -> Product:
    await _validate_category(db, tc, data.category_id)
    product = Product(
        id=new_id(),
        tenant_id=tc.tenant_id,
        kind=data.kind,
        name=data.name,
        description=data.description,
        sku=data.sku,
        category_id=data.category_id,
        price_minor=data.price_minor,
        track_inventory=data.track_inventory,
        stock_qty=data.stock_qty if data.track_inventory else 0,
    )
    db.add(product)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise Conflict("A product with this SKU already exists.") from exc
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="product.created",
        resource_type="product",
        resource_id=product.id,
        data={"kind": product.kind, "name": product.name},
    )
    return product


def _encode_cursor(p: Product) -> str:
    return base64.urlsafe_b64encode(f"{p.created_at.isoformat()}|{p.id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, pid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), uuid.UUID(pid)
    except (ValueError, TypeError) as exc:
        raise ValidationFailed("Invalid cursor.") from exc


async def list_products(
    db: AsyncSession, tc: TenantContext, limit: int, cursor: str | None, status: str | None
) -> tuple[list[Product], str | None]:
    stmt = select(Product).where(Product.tenant_id == tc.tenant_id)
    if status:
        stmt = stmt.where(Product.status == status)
    if cursor:
        ts, pid = _decode_cursor(cursor)
        stmt = stmt.where(tuple_(Product.created_at, Product.id) < tuple_(ts, pid))
    rows = list(
        (await db.execute(stmt.order_by(Product.created_at.desc(), Product.id.desc()).limit(limit + 1))).scalars()
    )
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return rows[:limit], next_cursor


async def get_product(db: AsyncSession, tc: TenantContext, product_id: uuid.UUID) -> Product:
    product = (
        await db.execute(select(Product).where(Product.id == product_id, Product.tenant_id == tc.tenant_id))
    ).scalar_one_or_none()
    if product is None:
        raise NotFound()
    return product


async def update_product(db: AsyncSession, tc: TenantContext, product_id: uuid.UUID, data: ProductUpdateIn) -> Product:
    product = await get_product(db, tc, product_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _validate_category(db, tc, changes["category_id"])
    wants_tracking = changes.get("track_inventory", product.track_inventory)
    if wants_tracking and product.kind == "service":
        raise ValidationFailed("A service cannot track inventory.", code="service_no_inventory")
    before = {k: _json_safe(getattr(product, k)) for k in changes}
    for k, v in changes.items():
        setattr(product, k, v)
    if not product.track_inventory:
        product.stock_qty = 0
    product.updated_at = _now()
    try:
        await db.flush()
    except IntegrityError as exc:
        raise Conflict("A product with this SKU already exists.") from exc
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="product.updated",
        resource_type="product",
        resource_id=product.id,
        data={"before": before, "after": {k: _json_safe(v) for k, v in changes.items()}},
    )
    return product
