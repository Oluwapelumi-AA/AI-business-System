"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker, init_engine
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.modules.catalog.router import router as catalog_router
from app.modules.customers.router import router as customers_router
from app.modules.identity.router import router as identity_router
from app.modules.tenancy.reference_router import router as reference_router
from app.modules.tenancy.router import router as tenancy_router

health = APIRouter(tags=["health"])


@health.get("/health/live")
async def live() -> dict:
    return {"status": "ok"}


@health.get("/health/ready")
async def ready() -> dict:
    async with get_sessionmaker()() as session:
        await session.execute(text("select 1"))
    return {"status": "ok"}


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        init_engine()
        yield
        await dispose_engine()

    docs_enabled = not settings.is_production_like
    app = FastAPI(
        title="Business OS API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Idempotency-Key", "X-Requested-With", "X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(health)
    app.include_router(identity_router)
    app.include_router(tenancy_router)
    app.include_router(reference_router)
    app.include_router(catalog_router)
    app.include_router(customers_router)
    return app


app = create_app()
