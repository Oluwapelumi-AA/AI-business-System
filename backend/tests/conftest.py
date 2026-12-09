"""Test harness.

Creates a fresh database, bootstraps the real roles, runs the real migrations as
``app_migrator`` and connects the app as ``app_user`` (NOBYPASSRLS, not owner), so
every test exercises Row-Level Security exactly as production does.

Requires a PostgreSQL 16+ server. Set TEST_PG_SUPERUSER_URL, e.g.
postgresql://postgres:postgres@localhost:5432/postgres
"""

from __future__ import annotations

import os
import re
from collections.abc import AsyncIterator, Callable

import psycopg
import pytest
from cryptography.fernet import Fernet
from psycopg.conninfo import conninfo_to_dict, make_conninfo

SUPERUSER_URL = os.environ.get("TEST_PG_SUPERUSER_URL", "postgresql://postgres@/postgres?host=/tmp")
TEST_DB = os.environ.get("TEST_DB_NAME", "bos_test")
PASSWORDS = {"migrator": "test-migrator-pw", "app": "test-app-pw", "relay": "test-relay-pw"}


def _sqlalchemy_url(user: str, password: str, driver: str) -> str:
    info = conninfo_to_dict(SUPERUSER_URL)
    host = info.get("host", "localhost")
    port = info.get("port", "5432")
    if host.startswith("/"):
        return f"postgresql+{driver}://{user}:{password}@/{TEST_DB}?host={host}&port={port}"
    return f"postgresql+{driver}://{user}:{password}@{host}:{port}/{TEST_DB}"


os.environ.update(
    {
        "APP_ENVIRONMENT": "test",
        "APP_DATABASE_URL": _sqlalchemy_url("app_user", PASSWORDS["app"], "asyncpg"),
        "APP_RELAY_DATABASE_URL": _sqlalchemy_url("relay_user", PASSWORDS["relay"], "asyncpg"),
        "APP_MIGRATOR_DATABASE_URL": _sqlalchemy_url("app_migrator", PASSWORDS["migrator"], "psycopg"),
        "APP_RATE_LIMIT_BACKEND": "memory",
        "APP_EMAIL_BACKEND": "console",
        "APP_DATA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "APP_DB_POOL_SIZE": "5",
    }
)


def superuser_conn(db: str = TEST_DB) -> psycopg.Connection:
    return psycopg.connect(make_conninfo(SUPERUSER_URL, dbname=db), autocommit=True)


def libpq_url(user: str, password: str) -> str:
    return make_conninfo(SUPERUSER_URL, dbname=TEST_DB, user=user, password=password)


def run_migrations(url: str, revision: str = "head", downgrade: bool = False) -> None:
    from alembic import command
    from alembic.config import Config

    here = os.path.dirname(os.path.dirname(__file__))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "migrations"))
    cfg.attributes["url"] = url
    (command.downgrade if downgrade else command.upgrade)(cfg, revision)


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    from scripts.bootstrap_db import bootstrap

    with superuser_conn("postgres") as conn:
        conn.execute(
            "select pg_terminate_backend(pid) from pg_stat_activity where datname = %s and pid <> pg_backend_pid()",
            (TEST_DB,),
        )
        conn.execute(f'drop database if exists "{TEST_DB}"')
    bootstrap(SUPERUSER_URL, TEST_DB, PASSWORDS["migrator"], PASSWORDS["app"], PASSWORDS["relay"])
    run_migrations(os.environ["APP_MIGRATOR_DATABASE_URL"])


TABLES = [
    "customers",
    "products",
    "product_categories",
    "role_permissions",
    "memberships",
    "invitations",
    "roles",
    "tenants",
    "idempotency_keys",
    "outbox",
    "audit_events",
    "audit_chain_heads",
    "mfa_recovery_codes",
    "mfa_totp",
    "email_tokens",
    "sessions",
    "users",
]


@pytest.fixture(autouse=True)
def clean_db() -> None:
    from app.core.ratelimit import MemoryRateLimiter, get_rate_limiter

    with superuser_conn() as conn:
        conn.execute("set session_replication_role = replica")  # skip the append-only trigger for test cleanup
        conn.execute("truncate " + ", ".join(TABLES) + " cascade")
    limiter = get_rate_limiter()
    if isinstance(limiter, MemoryRateLimiter):
        limiter.clear()


@pytest.fixture
async def app():
    from app.core import db as dbmod
    from app.main import create_app

    dbmod.init_engine()
    application = create_app()
    yield application
    await dbmod.dispose_engine()


ClientFactory = Callable[..., "AsyncIterator"]


@pytest.fixture
def new_client(app):
    import httpx

    clients: list[httpx.AsyncClient] = []

    def _make() -> httpx.AsyncClient:
        c = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("203.0.113.10", 51000)),
            base_url="https://test",
            headers={"X-Requested-With": "fetch"},
        )
        clients.append(c)
        return c

    yield _make


# ---------------------------------------------------------------- helpers ----

_TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-\.]+)")


def latest_email_token(to: str, subject_contains: str) -> str:
    with superuser_conn() as conn:
        row = conn.execute(
            "select payload from outbox where topic = 'email.send' and payload->>'to' = %s "
            "and payload->>'subject' ilike %s order by created_at desc, id desc limit 1",
            (to.lower(), f"%{subject_contains}%"),
        ).fetchone()
    assert row, f"no email to {to} matching {subject_contains!r}"
    m = _TOKEN_RE.search(row[0]["body"])
    assert m
    return m.group(1)


def count_emails(to: str) -> int:
    with superuser_conn() as conn:
        return conn.execute("select count(*) from outbox where payload->>'to' = %s", (to.lower(),)).fetchone()[0]


PASSWORD = "correct horse battery staple"


async def signup(client, email: str, *, verify: bool = True, password: str = PASSWORD) -> None:
    r = await client.post(
        "/v1/auth/register", json={"email": email, "password": password, "display_name": email.split("@")[0]}
    )
    assert r.status_code == 202, r.text
    if verify:
        token = latest_email_token(email, "Verify")
        r = await client.post("/v1/auth/verify-email", json={"token": token})
        assert r.status_code == 200, r.text
    r = await client.post("/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


BUSINESS = {
    "name": "Ada Foods",
    "country_code": "NG",
    "currency": "NGN",
    "timezone": "Africa/Lagos",
    "default_language": "en",
}


async def create_business(client, **overrides) -> dict:
    r = await client.post("/v1/businesses", json={**BUSINESS, **overrides})
    assert r.status_code == 201, r.text
    return r.json()


async def role_id(client, business_id: str, key: str) -> str:
    r = await client.get(f"/v1/businesses/{business_id}/roles")
    assert r.status_code == 200, r.text
    return next(x["id"] for x in r.json() if x["key"] == key)


async def add_member(owner, member, business_id: str, member_email: str, role_key: str) -> None:
    rid = await role_id(owner, business_id, role_key)
    r = await owner.post(f"/v1/businesses/{business_id}/invitations", json={"email": member_email, "role_id": rid})
    assert r.status_code == 201, r.text
    token = latest_email_token(member_email, "invited")
    r = await member.post("/v1/invitations/accept", json={"token": token})
    assert r.status_code == 200, r.text


async def create_category(client, business_id: str, **overrides) -> dict:
    r = await client.post(f"/v1/businesses/{business_id}/categories", json={"name": "General", **overrides})
    assert r.status_code == 201, r.text
    return r.json()


async def create_product(client, business_id: str, **overrides) -> dict:
    body = {"kind": "product", "name": "Green Ankara Dress", "price_minor": 1_850_000, **overrides}
    r = await client.post(f"/v1/businesses/{business_id}/products", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def create_customer(client, business_id: str, **overrides) -> dict:
    body = {"name": "Ada Lovelace", **overrides}
    r = await client.post(f"/v1/businesses/{business_id}/customers", json=body)
    assert r.status_code == 201, r.text
    return r.json()
