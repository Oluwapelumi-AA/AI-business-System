"""Database engine, sessions and tenant context.

Every request runs in one transaction. Tenant and user context are set with
``set_config(..., is_local => true)`` so they last only for that transaction,
which keeps them correct behind PgBouncer in transaction-pooling mode.
Row-Level Security policies read them through ``app_current_tenant()`` and
``app_current_user()``.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import MetaData, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str | None = None) -> AsyncEngine:
    global _engine, _sessionmaker
    settings = get_settings()
    _engine = create_async_engine(
        url or settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )
    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False, autoflush=False)
    return _engine


async def dispose_engine() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    if _sessionmaker is None:
        init_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_db() -> AsyncIterator[AsyncSession]:
    """Request-scoped session. Handlers commit explicitly; anything else rolls back."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        if session.in_transaction():
            await session.rollback()
        await session.close()


async def set_user_context(session: AsyncSession, user_id: uuid.UUID | None) -> None:
    await session.execute(
        text("select set_config('app.user_id', :v, true)"),
        {"v": str(user_id) if user_id else ""},
    )


async def set_tenant_context(session: AsyncSession, tenant_id: uuid.UUID | None) -> None:
    await session.execute(
        text("select set_config('app.tenant_id', :v, true)"),
        {"v": str(tenant_id) if tenant_id else ""},
    )
