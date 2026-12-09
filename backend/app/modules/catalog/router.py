"""Catalogue endpoints (v1): categories, products and services."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.catalog import service
from app.modules.catalog.models import Product, ProductCategory
from app.modules.catalog.schemas import (
    CategoryCreateIn,
    CategoryOut,
    CategoryUpdateIn,
    ProductCreateIn,
    ProductOut,
    ProductPageOut,
    ProductUpdateIn,
)
from app.modules.platform.idempotency import request_fingerprint, run_idempotent
from app.modules.tenancy import permissions as P
from app.modules.tenancy.deps import TenantContext, require

router = APIRouter(prefix="/v1", tags=["catalog"])


def _category_out(c: ProductCategory) -> CategoryOut:
    return CategoryOut(id=c.id, name=c.name, created_at=c.created_at)


def _product_out(p: Product) -> ProductOut:
    return ProductOut(
        id=p.id,
        kind=p.kind,
        name=p.name,
        description=p.description,
        sku=p.sku,
        category_id=p.category_id,
        price_minor=p.price_minor,
        track_inventory=p.track_inventory,
        stock_qty=p.stock_qty,
        status=p.status,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


# ------------------------------------------------------------------ categories ----


@router.post(
    "/businesses/{business_id}/categories", status_code=status.HTTP_201_CREATED, response_model=CategoryOut
)
async def create_category(
    body: CategoryCreateIn, tc: TenantContext = Depends(require(P.CATALOG_MANAGE)), db: AsyncSession = Depends(get_db)
) -> CategoryOut:
    out = _category_out(await service.create_category(db, tc, body))
    await db.commit()
    return out


@router.get("/businesses/{business_id}/categories", response_model=list[CategoryOut])
async def list_categories(
    tc: TenantContext = Depends(require(P.CATALOG_READ)), db: AsyncSession = Depends(get_db)
) -> list[CategoryOut]:
    return [_category_out(c) for c in await service.list_categories(db, tc)]


@router.patch("/businesses/{business_id}/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: uuid.UUID,
    body: CategoryUpdateIn,
    tc: TenantContext = Depends(require(P.CATALOG_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    out = _category_out(await service.update_category(db, tc, category_id, body))
    await db.commit()
    return out


@router.delete("/businesses/{business_id}/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: uuid.UUID, tc: TenantContext = Depends(require(P.CATALOG_MANAGE)), db: AsyncSession = Depends(get_db)
) -> Response:
    await service.delete_category(db, tc, category_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ products ----


@router.post("/businesses/{business_id}/products", status_code=status.HTTP_201_CREATED, response_model=ProductOut)
async def create_product(
    body: ProductCreateIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tc: TenantContext = Depends(require(P.CATALOG_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    async def _do() -> dict:
        return _product_out(await service.create_product(db, tc, body)).model_dump(mode="json")

    code, payload = await run_idempotent(
        db,
        user_id=tc.user_id,
        key=idempotency_key,
        fingerprint=request_fingerprint("POST", request.url.path, body.model_dump(mode="json")),
        status_code=201,
        action=_do,
    )
    await db.commit()
    return JSONResponse(payload, status_code=code)


@router.get("/businesses/{business_id}/products", response_model=ProductPageOut)
async def list_products(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|archived)$"),
    tc: TenantContext = Depends(require(P.CATALOG_READ)),
    db: AsyncSession = Depends(get_db),
) -> ProductPageOut:
    products, next_cursor = await service.list_products(db, tc, limit, cursor, status_filter)
    return ProductPageOut(items=[_product_out(p) for p in products], next_cursor=next_cursor)


@router.get("/businesses/{business_id}/products/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: uuid.UUID, tc: TenantContext = Depends(require(P.CATALOG_READ)), db: AsyncSession = Depends(get_db)
) -> ProductOut:
    return _product_out(await service.get_product(db, tc, product_id))


@router.patch("/businesses/{business_id}/products/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: uuid.UUID,
    body: ProductUpdateIn,
    tc: TenantContext = Depends(require(P.CATALOG_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> ProductOut:
    out = _product_out(await service.update_product(db, tc, product_id, body))
    await db.commit()
    return out
