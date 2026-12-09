"""Customer records."""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, ValidationFailed
from app.core.ids import new_id
from app.modules.audit import service as audit
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerCreateIn, CustomerUpdateIn
from app.modules.tenancy.deps import TenantContext


def _now() -> datetime:
    return datetime.now(UTC)


async def create_customer(db: AsyncSession, tc: TenantContext, data: CustomerCreateIn) -> Customer:
    customer = Customer(
        id=new_id(),
        tenant_id=tc.tenant_id,
        name=data.name,
        email=data.email.lower() if data.email else None,
        phone=data.phone,
        notes=data.notes,
    )
    db.add(customer)
    await db.flush()
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="customer.created",
        resource_type="customer",
        resource_id=customer.id,
        data={"name": customer.name},
    )
    return customer


def _encode_cursor(c: Customer) -> str:
    return base64.urlsafe_b64encode(f"{c.created_at.isoformat()}|{c.id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, cid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), uuid.UUID(cid)
    except (ValueError, TypeError) as exc:
        raise ValidationFailed("Invalid cursor.") from exc


async def list_customers(
    db: AsyncSession, tc: TenantContext, limit: int, cursor: str | None, status: str | None
) -> tuple[list[Customer], str | None]:
    stmt = select(Customer).where(Customer.tenant_id == tc.tenant_id)
    if status:
        stmt = stmt.where(Customer.status == status)
    if cursor:
        ts, cid = _decode_cursor(cursor)
        stmt = stmt.where(tuple_(Customer.created_at, Customer.id) < tuple_(ts, cid))
    rows = list(
        (await db.execute(stmt.order_by(Customer.created_at.desc(), Customer.id.desc()).limit(limit + 1))).scalars()
    )
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return rows[:limit], next_cursor


async def get_customer(db: AsyncSession, tc: TenantContext, customer_id: uuid.UUID) -> Customer:
    customer = (
        await db.execute(select(Customer).where(Customer.id == customer_id, Customer.tenant_id == tc.tenant_id))
    ).scalar_one_or_none()
    if customer is None:
        raise NotFound()
    return customer


async def update_customer(
    db: AsyncSession, tc: TenantContext, customer_id: uuid.UUID, data: CustomerUpdateIn
) -> Customer:
    customer = await get_customer(db, tc, customer_id)
    changes = data.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    before = {k: getattr(customer, k) for k in changes}
    for k, v in changes.items():
        setattr(customer, k, v)
    customer.updated_at = _now()
    await db.flush()
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="customer.updated",
        resource_type="customer",
        resource_id=customer.id,
        data={"before": before, "after": changes},
    )
    return customer
