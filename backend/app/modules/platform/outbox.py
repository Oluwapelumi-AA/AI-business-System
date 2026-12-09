"""Transactional outbox: enqueue in the business transaction; deliver from the relay.

Delivery is at-least-once. Handlers must be idempotent on ``message.id``.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_id
from app.modules.platform.models import OutboxMessage

log = logging.getLogger("app.outbox")

MAX_ATTEMPTS = 8
# Topics whose payloads carry one-time secrets (links with tokens). Redacted after delivery.
SENSITIVE_TOPICS = {"email.send"}

Handler = Callable[[uuid.UUID, dict], Awaitable[None]]
_handlers: dict[str, Handler] = {}


def register_handler(topic: str, handler: Handler) -> None:
    _handlers[topic] = handler


async def enqueue(db: AsyncSession, topic: str, payload: dict, tenant_id: uuid.UUID | None = None) -> uuid.UUID:
    message_id = new_id()
    await db.execute(insert(OutboxMessage).values(id=message_id, tenant_id=tenant_id, topic=topic, payload=payload))
    return message_id


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(3600, 2**attempts * 5))


async def relay_batch(db: AsyncSession, limit: int = 50) -> int:
    """Deliver up to ``limit`` due messages. Runs as the relay role.
    ``FOR UPDATE SKIP LOCKED`` lets several relay processes run safely."""
    rows = (
        await db.execute(
            text(
                """
                select id, topic, payload, attempts from outbox
                where status = 'pending' and available_at <= now()
                order by available_at
                limit :limit
                for update skip locked
                """
            ),
            {"limit": limit},
        )
    ).all()

    delivered = 0
    for row in rows:
        handler = _handlers.get(row.topic)
        now = datetime.now(UTC)
        try:
            if handler is None:
                raise LookupError(f"no handler for topic {row.topic}")
            await handler(row.id, row.payload)
        except Exception as exc:  # noqa: BLE001 - record and retry any handler failure
            attempts = row.attempts + 1
            status = "dead" if attempts >= MAX_ATTEMPTS else "pending"
            await db.execute(
                text("update outbox set attempts = :a, status = :s, last_error = :e, available_at = :t where id = :id"),
                {"a": attempts, "s": status, "e": type(exc).__name__, "t": now + _backoff(attempts), "id": row.id},
            )
            log.warning(
                "outbox_delivery_failed", extra={"message_id": str(row.id), "topic": row.topic, "status": status}
            )
            continue
        payload_after = {"redacted": True} if row.topic in SENSITIVE_TOPICS else row.payload
        await db.execute(
            text(
                "update outbox set status = 'sent', processed_at = :t, attempts = attempts + 1, "
                "payload = cast(:p as jsonb) where id = :id"
            ),
            {"t": now, "p": _json(payload_after), "id": row.id},
        )
        delivered += 1
    await db.commit()
    return delivered


def _json(value: dict) -> str:
    import json

    return json.dumps(value)
