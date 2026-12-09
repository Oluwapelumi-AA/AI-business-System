# System architecture

A modular monolith: one FastAPI codebase deployed as three processes (API, worker, scheduler), with PostgreSQL, Redis and S3-compatible storage. Modules can be extracted later if needed.

## Components

| Component | Technology | Status |
| --- | --- | --- |
| Web app (backend-for-frontend) | Next.js, React, TypeScript, Tailwind | Phase 1b |
| API | FastAPI, Pydantic v2, SQLAlchemy 2 (async), asyncpg | Phase 1 implemented |
| Worker | Celery (Redis broker), `acks_late` | Outbox relay implemented |
| Scheduler | Celery beat | Relay every 5 s |
| Database | PostgreSQL 16+ (pgvector from Phase 3) | Implemented |
| Cache, queue, rate limits | Redis 7 | Implemented |
| File storage | S3-compatible | Phase 2 |
| Edge | Cloudflare (TLS, WAF, rate limits) | Deployment phase |
| Hosting | AWS, Europe (Paris or Frankfurt by latency test) | Deployment phase |

## Module boundaries

```
app/core/              shared infrastructure only (no business logic)
app/modules/identity   users, sessions, MFA
app/modules/tenancy    businesses, members, roles, invitations, permissions
app/modules/audit      audit events and chain verification
app/modules/platform   outbox, idempotency, email adapter
```

Each module owns its tables and exposes a service layer. Routers call services; services never call another module's tables directly except through that module's models or services. Cross-module side effects go through the outbox.

## Request flow

1. Request enters `RequestContextMiddleware`: correlation ID, client IP, security headers, body limit, CSRF header check.
2. CORS middleware applies the origin allow-list.
3. `get_db` opens a session; `get_auth` resolves the session cookie and sets `app.user_id` for the transaction.
4. Tenant routes: `get_tenant` sets `app.tenant_id`, loads the membership (404 if none), role and permissions; `require(p)` checks the permission.
5. The service changes data and writes audit events and outbox messages **in the same transaction**; the router commits once.
6. The relay worker delivers outbox messages (at least once) and redacts one-time secrets.

## Integration pattern

Every external provider sits behind an interface (`EmailSender` today; `PaymentProvider`, `MessagingChannel`, `LLMProvider`, `ObjectStore` later). Only adapters know provider details. A per-country capability registry (Phase 2) will decide which providers and features are available where.
