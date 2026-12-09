# Tenant isolation

One business must never see or change another business's data. Isolation is enforced at three independent layers, so a bug in one is caught by the next.

## Layer 1 — API: access comes from membership

- Every tenant route has `{business_id}` in the path and depends on `get_tenant` or `require(permission)` (`app/modules/tenancy/deps.py`).
- The ID is only a selector. The dependency sets the tenant context, then loads the caller's **active membership** in that tenant. No membership → **404** (the same as a business that does not exist, so IDs cannot be probed).
- Nested resources (members, roles, invitations) are always queried with `tenant_id = <current tenant>` as well as their own ID.
- A suspended business returns 403 for every tenant route.

## Layer 2 — Database: Row-Level Security, forced

- The API connects as `app_user`, a member of `app_rw`. It is **not** a superuser, has **NOBYPASSRLS**, and does **not** own any table (owner: `app_migrator`).
- RLS is `ENABLE`d and `FORCE`d on every tenant table: `tenants`, `roles`, `role_permissions`, `memberships`, `invitations`, `audit_events`, `outbox`.
- Policies read `app_current_tenant()` / `app_current_user()`, which come from `set_config(..., is_local => true)`: transaction-scoped, so safe behind PgBouncer in transaction mode and never leaked between requests.
- No context → no rows. Writes are checked with `WITH CHECK`, so a row cannot be inserted or moved into another tenant.
- Two deliberate cross-tenant reads, both limited to the user's **own** data: a user can list their memberships, and see the tenants and roles they belong to (needed for the business switcher).
- `outbox`: the API may only insert; the relay role (`app_relay`) can read and update the outbox and nothing else.

## Layer 3 — Schema: composite foreign keys

`memberships`, `invitations` and `role_permissions` reference `roles(tenant_id, id)`. A membership in business A can never point to a role in business B, even if the application and RLS were both bypassed. Tested with a superuser connection.

## Background jobs

Jobs must carry `tenant_id` and set the tenant context before touching tenant data. The only cross-tenant worker is the outbox relay, which runs under its own role with access to the outbox only.

## Tests

- `tests/test_isolation.py` enumerates **every** tenant route from the router at test time (13 today) and asserts 404 when user A, a full owner of business A, uses business B's ID, or smuggles B's member, role or invitation IDs into A's URLs. New endpoints are covered automatically.
- `tests/test_database_security.py` connects as `app_user` and checks: no context sees nothing; a tenant context sees only its rows; cross-tenant insert fails; cross-tenant update affects 0 rows; every table with `tenant_id` has RLS forced; no application role can bypass RLS.

## Rules for new code

1. Every new tenant-owned table has `tenant_id uuid not null`, RLS enabled and forced, an isolation policy, and composite FKs to other tenant tables. The CI test fails if RLS is missing.
2. Every new tenant route goes through `require(...)`.
3. Never connect the API or workers as a superuser or table owner.
