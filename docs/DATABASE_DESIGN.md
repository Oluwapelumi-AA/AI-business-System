# Database design

PostgreSQL 16+. One database, shared schema, `tenant_id` on every tenant-owned row, Row-Level Security forced. Migrations in `backend/migrations/versions/` (Alembic); the migrated schema is tested to match the SQLAlchemy models exactly.

## Roles

| Role | Login | Purpose | Grants |
| --- | --- | --- | --- |
| `app_migrator` | yes | Owns the schema; runs migrations | Owner |
| `app_rw` | no (group) | API and workers | DML per table (see migration `GRANTS`) |
| `app_user` | yes | Member of `app_rw` | — |
| `app_relay` | no (group) | Outbox relay | `select, update` on `outbox` only |
| `relay_user` | yes | Member of `app_relay` | — |

None has SUPERUSER or BYPASSRLS. Created by `scripts/bootstrap_db.py`.

## Tables (Phase 1)

### Global (no tenant)

| Table | Key columns | Notes |
| --- | --- | --- |
| `users` | id, email (citext, unique), password_hash, email_verified_at, mfa_enabled, status | |
| `sessions` | id, user_id, token_hash (unique), mfa_verified, reauthenticated_at, expires_at, last_seen_at, revoked_at | Token stored as SHA-256 |
| `email_tokens` | id, user_id, purpose, token_hash (unique), expires_at, used_at | Verification and reset |
| `mfa_totp` | user_id, secret_encrypted, confirmed_at, last_used_step | Fernet-encrypted |
| `mfa_recovery_codes` | id, user_id, code_hash (unique), used_at | |
| `idempotency_keys` | id, user_id, key, request_hash, status_code, response_body, expires_at | Unique (user_id, key) |
| `audit_chain_heads` | chain_key, last_hash | One row per tenant chain plus `platform` |

### Tenant-owned (RLS forced)

| Table | Key columns | Notes |
| --- | --- | --- |
| `tenants` | id, name, country_code, currency, timezone, default_language, industry, status | Check constraints on ISO formats and status |
| `roles` | id, tenant_id, key, name, is_system | Unique (tenant_id, key), (tenant_id, id) |
| `role_permissions` | tenant_id, role_id, permission | FK (tenant_id, role_id) → roles |
| `memberships` | id, tenant_id, user_id, role_id, status | Unique (tenant_id, user_id); FK (tenant_id, role_id) → roles |
| `invitations` | id, tenant_id, email, role_id, token_hash, expires_at, accepted_at, revoked_at | FK (tenant_id, role_id) → roles |
| `audit_events` | id, tenant_id (null = platform), actor, action, resource, outcome, data, ip, correlation_id, occurred_at, prev_hash, hash | Append-only (no UPDATE/DELETE grant; trigger blocks UPDATE, DELETE, TRUNCATE) |
| `outbox` | id, tenant_id, topic, payload, status, attempts, available_at | Partial index on pending rows |

## Tables (Phase 2a, migration `0002_catalog.py`)

| Table | Key columns | Notes |
| --- | --- | --- |
| `product_categories` | id, tenant_id, name | Unique (tenant_id, name), (tenant_id, id); hard-deleted, blocked while in use |
| `products` | id, tenant_id, kind ('product'\|'service'), name, sku, category_id, price_minor, track_inventory, stock_qty, status | Unique (tenant_id, sku); FK (tenant_id, category_id) → product_categories; never hard-deleted, archived via `status` |
| `customers` | id, tenant_id, name, email, phone, notes, status | Never hard-deleted, archived via `status` |

## Conventions

- Primary keys: UUIDv7 generated in the application (time-ordered, not guessable from sequence).
- Timestamps: `timestamptz`, stored in UTC.
- Constraint names follow a fixed naming convention so migrations are deterministic.
- Money: integer minor units, never floats. Phase 2a's `products.price_minor` inherits currency from the owning `tenants.currency` (single-currency catalogue); a per-row currency column is deferred until multi-currency documents (invoices, Phase 2b/5) need to preserve a transaction's original currency independent of the tenant's current setting.
- Financial and audit records are insert-only; corrections are new records.

## Migration rules

1. Every migration must downgrade cleanly, or document why it cannot.
2. New tenant tables: `tenant_id not null`, RLS enabled and forced, isolation policy, composite FKs, explicit grants to `app_rw`.
3. Run `alembic upgrade head` and `alembic downgrade -1` against a copy of production data before release.
