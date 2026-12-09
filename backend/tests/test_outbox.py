"""Outbox relay: delivery, redaction of one-time secrets, retries and dead-lettering."""

from __future__ import annotations

import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.modules.platform.email  # noqa: F401  registers the handler
from app.modules.platform import outbox
from tests.conftest import signup, superuser_conn


async def _relay() -> int:
    engine = create_async_engine(os.environ["APP_RELAY_DATABASE_URL"])
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as s:
            return await outbox.relay_batch(s)
    finally:
        await engine.dispose()


async def test_relay_delivers_and_redacts_tokens(new_client):
    c = new_client()
    await signup(c, "relay@example.com")
    delivered = await _relay()
    assert delivered >= 1
    with superuser_conn() as conn:
        rows = conn.execute("select status, payload from outbox where topic = 'email.send'").fetchall()
    assert rows and all(r[0] == "sent" for r in rows)
    assert all(r[1] == {"redacted": True} for r in rows)
    assert await _relay() == 0  # nothing delivered twice


async def test_relay_retries_then_dead_letters():
    with superuser_conn() as conn:
        conn.execute("insert into outbox (id, topic, payload) values (gen_random_uuid(), 'unknown.topic', '{}'::jsonb)")
    for _ in range(outbox.MAX_ATTEMPTS):
        await _relay()
        with superuser_conn() as conn:
            conn.execute("update outbox set available_at = now() - interval '1 second' where status = 'pending'")
    with superuser_conn() as conn:
        status, attempts, err = conn.execute("select status, attempts, last_error from outbox").fetchone()
    assert (status, attempts, err) == ("dead", outbox.MAX_ATTEMPTS, "LookupError")
