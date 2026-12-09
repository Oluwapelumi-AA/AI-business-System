"""Celery worker and beat schedule.

The outbox relay runs every 5 seconds as the ``app_relay`` database role, which
can read and update only the outbox table.
"""

from __future__ import annotations

import asyncio

from celery import Celery
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging()

celery_app = Celery("business_os", broker=settings.redis_url.get_secret_value() or "redis://localhost:6379/0")
celery_app.conf.update(
    task_acks_late=True,  # a crashed worker's task is redelivered
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=10,
    broker_connection_retry_on_startup=True,
    worker_hijack_root_logger=False,  # keep the app's structured JSON logging (with redaction)
    beat_schedule={"outbox-relay": {"task": "outbox.relay", "schedule": 5.0}},
)


async def _relay_once() -> int:
    import app.modules.platform.email  # noqa: F401  (registers the email handler)
    from app.modules.platform.outbox import relay_batch

    engine = create_async_engine(settings.relay_database_url.get_secret_value(), pool_size=2)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await relay_batch(session)
    finally:
        await engine.dispose()


@celery_app.task(name="outbox.relay")
def relay_outbox() -> int:
    return asyncio.run(_relay_once())
