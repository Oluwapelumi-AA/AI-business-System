"""Idempotency keys for state-changing requests.

The key row is inserted in the same transaction as the change. A concurrent
duplicate blocks on the unique index until the first commits, then replays the
stored response; if the first rolls back, the duplicate proceeds normally.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, ValidationFailed
from app.core.ids import new_id
from app.modules.platform.models import IdempotencyKey

TTL = timedelta(hours=24)
MAX_KEY_LENGTH = 128


def request_fingerprint(method: str, path: str, body: dict) -> bytes:
    return hashlib.sha256(
        f"{method} {path} ".encode() + json.dumps(body, sort_keys=True, default=str).encode()
    ).digest()


async def run_idempotent(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    key: str | None,
    fingerprint: bytes,
    status_code: int,
    action: Callable[[], Awaitable[dict]],
) -> tuple[int, dict]:
    """Run ``action`` once per (user, key). Returns (status_code, body).
    Without a key the action simply runs."""
    if key is None:
        return status_code, await action()
    if not (1 <= len(key) <= MAX_KEY_LENGTH):
        raise ValidationFailed("Idempotency-Key must be 1-128 characters.")

    claim = (
        pg_insert(IdempotencyKey)
        .values(
            id=new_id(),
            user_id=user_id,
            key=key,
            request_hash=fingerprint,
            status_code=0,
            response_body={},
            expires_at=datetime.now(UTC) + TTL,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
        .returning(IdempotencyKey.id)
    )
    claimed = (await db.execute(claim)).scalar_one_or_none()
    if claimed is None:
        existing = (
            await db.execute(select(IdempotencyKey).where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key))
        ).scalar_one()
        if existing.request_hash != fingerprint:
            raise ValidationFailed(
                "This Idempotency-Key was used with a different request.", code="idempotency_mismatch"
            )
        if existing.status_code == 0:
            raise Conflict("A request with this Idempotency-Key is still in progress.")
        return existing.status_code, existing.response_body

    body = await action()
    row = await db.get(IdempotencyKey, claimed)
    assert row is not None
    row.status_code = status_code
    row.response_body = json.loads(json.dumps(body, default=str))
    return status_code, body
