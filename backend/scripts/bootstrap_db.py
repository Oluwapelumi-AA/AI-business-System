"""Create the database and its roles. Idempotent. Run once per environment as a
database superuser (or the managed-service admin user), before migrations.

Roles
-----
app_migrator  LOGIN   owns the schema; used only by Alembic
app_rw        NOLOGIN group: DML on application tables, subject to RLS
app_relay     NOLOGIN group: reads/updates the outbox only
<app user>    LOGIN   member of app_rw  (the API and workers)
<relay user>  LOGIN   member of app_relay (the outbox relay)

None of these has SUPERUSER or BYPASSRLS.

Usage:
    BOOTSTRAP_SUPERUSER_URL=postgresql://postgres@host/postgres \
    BOOTSTRAP_DB_NAME=business_os \
    BOOTSTRAP_MIGRATOR_PASSWORD=... BOOTSTRAP_APP_PASSWORD=... BOOTSTRAP_RELAY_PASSWORD=... \
    python scripts/bootstrap_db.py
"""

from __future__ import annotations

import os
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo


def _role_exists(cur: psycopg.Cursor, name: str) -> bool:
    cur.execute("select 1 from pg_roles where rolname = %s", (name,))
    return cur.fetchone() is not None


def _ensure_login_role(cur: psycopg.Cursor, name: str, password: str, member_of: str | None) -> None:
    if _role_exists(cur, name):
        cur.execute(
            sql.SQL("alter role {} with login nosuperuser nobypassrls nocreaterole nocreatedb password {}").format(
                sql.Identifier(name), sql.Literal(password)
            )
        )
    else:
        cur.execute(
            sql.SQL("create role {} with login nosuperuser nobypassrls nocreaterole nocreatedb password {}").format(
                sql.Identifier(name), sql.Literal(password)
            )
        )
    if member_of:
        cur.execute(sql.SQL("grant {} to {}").format(sql.Identifier(member_of), sql.Identifier(name)))


def _ensure_group_role(cur: psycopg.Cursor, name: str) -> None:
    if not _role_exists(cur, name):
        cur.execute(sql.SQL("create role {} with nologin nosuperuser nobypassrls").format(sql.Identifier(name)))


def bootstrap(
    superuser_url: str,
    db_name: str,
    migrator_password: str,
    app_password: str,
    relay_password: str,
    app_user: str = "app_user",
    relay_user: str = "relay_user",
) -> None:
    with psycopg.connect(superuser_url, autocommit=True) as conn, conn.cursor() as cur:
        _ensure_group_role(cur, "app_rw")
        _ensure_group_role(cur, "app_relay")
        _ensure_login_role(cur, "app_migrator", migrator_password, None)
        _ensure_login_role(cur, app_user, app_password, "app_rw")
        _ensure_login_role(cur, relay_user, relay_password, "app_relay")
        cur.execute("select 1 from pg_database where datname = %s", (db_name,))
        if cur.fetchone() is None:
            cur.execute(sql.SQL("create database {} owner app_migrator").format(sql.Identifier(db_name)))

    db_conninfo = make_conninfo(superuser_url, dbname=db_name)
    with psycopg.connect(db_conninfo, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("create extension if not exists citext")
        cur.execute("revoke create on schema public from public")
        cur.execute("grant usage, create on schema public to app_migrator")
        cur.execute("grant usage on schema public to app_rw, app_relay")


def main() -> int:
    env = os.environ
    required = [
        "BOOTSTRAP_SUPERUSER_URL",
        "BOOTSTRAP_DB_NAME",
        "BOOTSTRAP_MIGRATOR_PASSWORD",
        "BOOTSTRAP_APP_PASSWORD",
        "BOOTSTRAP_RELAY_PASSWORD",
    ]
    missing = [k for k in required if not env.get(k)]
    if missing:
        print("Missing: " + ", ".join(missing), file=sys.stderr)
        return 2
    bootstrap(
        env["BOOTSTRAP_SUPERUSER_URL"],
        env["BOOTSTRAP_DB_NAME"],
        env["BOOTSTRAP_MIGRATOR_PASSWORD"],
        env["BOOTSTRAP_APP_PASSWORD"],
        env["BOOTSTRAP_RELAY_PASSWORD"],
    )
    print("Database bootstrap complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
