"""Write and verify hash-chained audit events.

Events are written in the same transaction as the change they describe, so an
audited change and its audit record commit or roll back together.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_id
from app.core.request_context import get_client_ip, get_correlation_id
from app.modules.audit.models import AuditEvent

GENESIS = b"\x00" * 32
PLATFORM_CHAIN = "platform"


def _canonical(fields: dict[str, Any]) -> bytes:
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), default=str).encode()


def compute_hash(prev_hash: bytes, fields: dict[str, Any]) -> bytes:
    return hashlib.sha256(prev_hash + _canonical(fields)).digest()


def _hash_fields(
    *,
    event_id: uuid.UUID,
    tenant_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    actor_type: str,
    action: str,
    resource_type: str | None,
    resource_id: str | None,
    outcome: str,
    data: dict,
    occurred_at: datetime,
) -> dict[str, Any]:
    return {
        "id": str(event_id),
        "tenant_id": str(tenant_id) if tenant_id else None,
        "actor_user_id": str(actor_user_id) if actor_user_id else None,
        "actor_type": actor_type,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "outcome": outcome,
        "data": data,
        "occurred_at": occurred_at.isoformat(),
    }


async def record(
    db: AsyncSession,
    *,
    action: str,
    tenant_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_type: str = "user",
    resource_type: str | None = None,
    resource_id: uuid.UUID | str | None = None,
    outcome: str = "success",
    data: dict | None = None,
) -> uuid.UUID:
    """Append one audit event. ``data`` must never contain secrets or tokens."""
    chain_key = str(tenant_id) if tenant_id else PLATFORM_CHAIN
    await db.execute(
        text("insert into audit_chain_heads (chain_key, last_hash) values (:k, :h) on conflict do nothing"),
        {"k": chain_key, "h": GENESIS},
    )
    prev_hash = (
        await db.execute(
            text("select last_hash from audit_chain_heads where chain_key = :k for update"), {"k": chain_key}
        )
    ).scalar_one()

    event_id = new_id()
    occurred_at = datetime.now(UTC)
    rid = str(resource_id) if resource_id is not None else None
    payload = data or {}
    fields = _hash_fields(
        event_id=event_id,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=rid,
        outcome=outcome,
        data=payload,
        occurred_at=occurred_at,
    )
    digest = compute_hash(prev_hash, fields)

    await db.execute(
        insert(AuditEvent).values(
            id=event_id,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            resource_type=resource_type,
            resource_id=rid,
            outcome=outcome,
            data=payload,
            ip=get_client_ip(),
            correlation_id=get_correlation_id(),
            occurred_at=occurred_at,
            prev_hash=prev_hash,
            hash=digest,
        )
    )
    await db.execute(
        text("update audit_chain_heads set last_hash = :h where chain_key = :k"), {"h": digest, "k": chain_key}
    )
    return event_id


async def verify_tenant_chain(db: AsyncSession, tenant_id: uuid.UUID) -> tuple[bool, int]:
    """Re-hash a tenant's chain in order. Returns (intact, events_checked).
    Requires the tenant context to be set (RLS)."""
    rows = (
        await db.execute(
            select(AuditEvent).where(AuditEvent.tenant_id == tenant_id).order_by(AuditEvent.occurred_at, AuditEvent.id)
        )
    ).scalars()
    prev = GENESIS
    n = 0
    for ev in rows:
        fields = _hash_fields(
            event_id=ev.id,
            tenant_id=ev.tenant_id,
            actor_user_id=ev.actor_user_id,
            actor_type=ev.actor_type,
            action=ev.action,
            resource_type=ev.resource_type,
            resource_id=ev.resource_id,
            outcome=ev.outcome,
            data=ev.data,
            occurred_at=ev.occurred_at,
        )
        if ev.prev_hash != prev or compute_hash(prev, fields) != ev.hash:
            return False, n
        prev = ev.hash
        n += 1
    return True, n
