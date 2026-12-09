"""Database-level guarantees, tested directly against PostgreSQL with the app's own roles."""

from __future__ import annotations

import psycopg
import pytest

from tests.conftest import PASSWORDS, create_business, libpq_url, signup, superuser_conn


def test_every_tenant_table_forces_rls():
    with superuser_conn() as conn:
        rows = conn.execute(
            """
            select c.relname, c.relrowsecurity, c.relforcerowsecurity
            from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind = 'r'
              and exists (select 1 from information_schema.columns col
                          where col.table_name = c.relname and col.column_name = 'tenant_id')
            """
        ).fetchall()
    assert rows, "no tenant tables found"
    unprotected = [r[0] for r in rows if not (r[1] and r[2])]
    assert unprotected == [], f"RLS not forced on: {unprotected}"
    # tenants itself is keyed by id, check it explicitly
    with superuser_conn() as conn:
        assert conn.execute("select relforcerowsecurity from pg_class where relname='tenants'").fetchone()[0]


def test_application_roles_cannot_bypass_rls():
    with superuser_conn() as conn:
        rows = conn.execute(
            "select rolname, rolsuper, rolbypassrls from pg_roles where rolname in ('app_user','relay_user','app_rw','app_relay','app_migrator')"
        ).fetchall()
        owners = conn.execute("select distinct tableowner from pg_tables where schemaname = 'public'").fetchall()
    assert len(rows) == 5
    assert all(not r[1] and not r[2] for r in rows), rows
    assert {o[0] for o in owners} == {"app_migrator"}


def _app_conn() -> psycopg.Connection:
    return psycopg.connect(libpq_url("app_user", PASSWORDS["app"]))


async def _two_tenants(new_client) -> tuple[str, str]:
    a, b = new_client(), new_client()
    await signup(a, "ta@example.com")
    await signup(b, "tb@example.com")
    return (await create_business(a))["id"], (await create_business(b, name="B"))["id"]


async def test_no_tenant_context_sees_nothing(new_client):
    await _two_tenants(new_client)
    with _app_conn() as conn:
        for table in ("tenants", "roles", "memberships", "role_permissions", "invitations", "audit_events"):
            assert conn.execute(f"select count(*) from {table}").fetchone()[0] == 0, table


async def test_tenant_context_limits_reads_and_writes(new_client):
    ta, tb = await _two_tenants(new_client)
    with _app_conn() as conn:
        conn.execute("select set_config('app.tenant_id', %s, true)", (ta,))
        tenant_ids = {str(r[0]) for r in conn.execute("select tenant_id from roles").fetchall()}
        assert tenant_ids == {ta}
        with pytest.raises(psycopg.errors.InsufficientPrivilege):  # WITH CHECK violation
            conn.execute(
                "insert into roles (id, tenant_id, key, name, is_system) values (gen_random_uuid(), %s, 'x', 'x', false)",
                (tb,),
            )
        conn.rollback()
        conn.execute("select set_config('app.tenant_id', %s, true)", (ta,))
        updated = conn.execute("update tenants set name = 'pwned' where id = %s", (tb,)).rowcount
        assert updated == 0


async def test_audit_log_is_append_only_for_the_app(new_client):
    ta, _ = await _two_tenants(new_client)
    with _app_conn() as conn:
        conn.execute("select set_config('app.tenant_id', %s, true)", (ta,))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update audit_events set action = 'x'")
        conn.rollback()
        conn.execute("select set_config('app.tenant_id', %s, true)", (ta,))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from audit_events")
    # The table owner is also subject to forced RLS, which has no DELETE policy: nothing is removed.
    with psycopg.connect(libpq_url("app_migrator", PASSWORDS["migrator"])) as conn:
        conn.execute("select set_config('app.tenant_id', %s, true)", (ta,))
        assert conn.execute("delete from audit_events").rowcount == 0
    # A superuser bypasses RLS but is still stopped by the append-only trigger.
    with superuser_conn() as conn:
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("delete from audit_events")
        assert conn.execute("select count(*) from audit_events where tenant_id = %s", (ta,)).fetchone()[0] > 0


def test_app_cannot_read_outbox_and_relay_cannot_read_users():
    with _app_conn() as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select * from outbox")
    with psycopg.connect(libpq_url("relay_user", PASSWORDS["relay"])) as conn:
        conn.execute("select count(*) from outbox")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select * from users")


async def test_composite_foreign_keys_block_cross_tenant_references(new_client):
    ta, tb = await _two_tenants(new_client)
    with superuser_conn() as conn:  # even with RLS out of the way, the schema refuses it
        b_role = conn.execute("select id from roles where tenant_id = %s and key = 'owner'", (tb,)).fetchone()[0]
        user = conn.execute("select id from users where email = 'tb@example.com'").fetchone()[0]  # not a member of A
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute(
                "insert into memberships (id, tenant_id, user_id, role_id) values (gen_random_uuid(), %s, %s, %s)",
                (ta, user, b_role),
            )
