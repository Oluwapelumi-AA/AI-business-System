# Development roadmap and feature status

Decisions recorded 8 Dec 2026: fresh build; Africa-wide launch; payments after the first release, Paystack first; hosting on AWS in Europe (Paris or Frankfurt, chosen by latency test); self-hosted authentication; Celery + Redis with a Postgres outbox.

Status labels: **Implemented** (built and tested), **Partial**, **Mocked / dev-only**, **Awaiting provider**, **Not yet implemented**.

## Phase 1 — Secure platform foundation (backend)

| Feature | Status | Notes |
| --- | --- | --- |
| Project structure, configuration, production-safety checks | Implemented | Start-up refuses unsafe production settings |
| Registration, email verification | Implemented | No account enumeration |
| Login, logout, opaque server-side sessions | Implemented | `__Host-` cookie, HttpOnly, Secure, SameSite=Lax |
| Login rate limiting and lockout | Implemented | Redis; 5 failures per account and 30 attempts per IP per 15 min |
| Password reset and change | Implemented | Revokes other sessions; single-use 30-minute tokens |
| TOTP two-factor authentication, recovery codes | Implemented | Encrypted secret, replay protection |
| Re-authentication for sensitive actions | Implemented | 15-minute window for role and member changes |
| Businesses: create, list, switch, update | Implemented | ISO country and currency, IANA time zone |
| Members, invitations | Implemented | Invitation bound to the invited email |
| Roles and permissions (RBAC) | Implemented | 8 system roles, custom roles, no privilege escalation |
| Tenant isolation (API, RLS, composite FKs) | Implemented | See TENANT_ISOLATION.md |
| Audit log (append-only, hash-chained) | Implemented | Chain verification endpoint |
| Transactional outbox and relay worker | Implemented | Separate least-privilege database role |
| Idempotency keys | Implemented | Concurrent duplicates tested |
| Email delivery | Mocked / dev-only | Console backend only; provider not chosen |
| Breached-password check | Not yet implemented | Planned: k-anonymity range lookup |
| Web frontend (Next.js) | Implemented | Phase 1b: sign-in, onboarding, workspace, settings; English only |
| Docker Compose stack | Implemented | Full stack runs end-to-end (9 Dec 2026): postgres, redis, api, worker, scheduler, web all healthy |
| CI pipeline | Partial | Written; not yet run on GitHub |

## Phase 2a — Catalogue and customers (9 Dec 2026)

| Feature | Status | Notes |
| --- | --- | --- |
| Product categories | Implemented | Flat list per tenant; delete blocked while in use |
| Products and services (one table, `kind` discriminator) | Implemented | Integer minor-unit pricing, optional SKU, simple current-quantity stock field |
| Customers | Implemented | Archive via status, not hard delete |
| Permissions (`catalog.*`, `customers.*`) | Implemented | Extended `inventory`, `sales`, `support`, `manager`, `readonly` system roles to match their stated descriptions |
| Tests | Implemented | 11 new backend tests (CRUD, RBAC, idempotency, tenant isolation via the generalised cross-tenant route enumeration) |

Not in this slice: quotes, orders, invoices, receipts, staff-recorded payments, a stock-movement ledger, module toggles, country capability registry, product photos — all Phase 2b.

## Next phases

1. **Phase 1b (done)** — web app: sign-up, sign-in, two-step sign-in, onboarding wizard, business switching, team, roles, activity and security screens.
2. **Phase 2a (done)** — catalogue (products and services) and customers.
3. **Phase 2b** — quotes, orders, invoices, receipts, staff-recorded payments, stock-movement ledger, module toggles, country capability registry.
4. **Phase 3** — AI assistant: provider abstraction (OpenAI Responses API), tool gateway, tenant-scoped retrieval (pgvector), approvals, usage metering.
5. **Phase 4** — WhatsApp and unified inbox.
6. **Phase 5** — Paystack payments.
7. **Phases 6–9** — Fulfilment and retention, marketing, subscriptions and platform admin, production readiness.

Acceptance criteria for each phase are in the Phase 0 engineering report.
