"""Customer endpoints (v1)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.customers import service
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerCreateIn, CustomerOut, CustomerPageOut, CustomerUpdateIn
from app.modules.platform.idempotency import request_fingerprint, run_idempotent
from app.modules.tenancy import permissions as P
from app.modules.tenancy.deps import TenantContext, require

router = APIRouter(prefix="/v1", tags=["customers"])


def _customer_out(c: Customer) -> CustomerOut:
    return CustomerOut(
        id=c.id,
        name=c.name,
        email=c.email,
        phone=c.phone,
        notes=c.notes,
        status=c.status,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.post("/businesses/{business_id}/customers", status_code=201, response_model=CustomerOut)
async def create_customer(
    body: CustomerCreateIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tc: TenantContext = Depends(require(P.CUSTOMERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    async def _do() -> dict:
        return _customer_out(await service.create_customer(db, tc, body)).model_dump(mode="json")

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


@router.get("/businesses/{business_id}/customers", response_model=CustomerPageOut)
async def list_customers(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|archived)$"),
    tc: TenantContext = Depends(require(P.CUSTOMERS_READ)),
    db: AsyncSession = Depends(get_db),
) -> CustomerPageOut:
    customers, next_cursor = await service.list_customers(db, tc, limit, cursor, status_filter)
    return CustomerPageOut(items=[_customer_out(c) for c in customers], next_cursor=next_cursor)


@router.get("/businesses/{business_id}/customers/{customer_id}", response_model=CustomerOut)
async def get_customer(
    customer_id: uuid.UUID, tc: TenantContext = Depends(require(P.CUSTOMERS_READ)), db: AsyncSession = Depends(get_db)
) -> CustomerOut:
    return _customer_out(await service.get_customer(db, tc, customer_id))


@router.patch("/businesses/{business_id}/customers/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID,
    body: CustomerUpdateIn,
    tc: TenantContext = Depends(require(P.CUSTOMERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> CustomerOut:
    out = _customer_out(await service.update_customer(db, tc, customer_id, body))
    await db.commit()
    return out
