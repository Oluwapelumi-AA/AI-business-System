# Business OS

An AI-powered business operating system for businesses of every type, starting with an Africa-wide launch. Product name to be confirmed.

**Current state: Phase 1 (secure foundation) and Phase 1b (web app for sign-in, onboarding and settings).** Products, conversations and orders come next. See [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) for the status of every feature.

## What exists

- Accounts: registration, email verification, login, logout, sessions, password reset and change, TOTP two-factor authentication with recovery codes, re-authentication for sensitive actions.
- Businesses (tenants): create, list, switch, update; country, currency, time zone and language validated against ISO and IANA data.
- Team: invitations by email, members, eight system roles, custom roles, permission checks on the server.
- Tenant isolation at three layers: membership-based access in the API, PostgreSQL Row-Level Security forced on every tenant table, and composite foreign keys.
- Append-only, hash-chained audit log; transactional outbox with a relay worker; idempotency keys.
- Web app: sign-up, log in, two-step sign-in, a three-step business setup, workspace home with a setup checklist, business switcher, and settings for business details, team, roles, activity and account security. Works on phones.
- 51 backend tests against real PostgreSQL using the production database roles; 3 browser tests covering the full journey in Chrome.

## Repository layout

```
backend/            FastAPI API, Celery worker, Alembic migrations, tests
  app/core/         config, database, security, errors, middleware, logging, rate limiting
  app/modules/      identity, tenancy, audit, platform (outbox, idempotency, email)
  app/worker/       Celery app and outbox relay
  migrations/       Alembic migrations (schema, RLS policies, grants, triggers)
  scripts/          bootstrap_db.py: creates the database and its roles
  tests/            pytest suite
frontend/           Next.js web app and Playwright browser tests
docs/               the 16 project documents
docker-compose.yml  local development stack
```

## Quick start

See [docs/ENVIRONMENT_SETUP.md](docs/ENVIRONMENT_SETUP.md). In short:

```bash
cp .env.example .env        # fill in every value
docker compose up --build   # postgres, redis, bootstrap, migrate, api, worker, scheduler
# App: http://localhost:3000   API docs: http://localhost:8000/docs (disabled in staging and production)
```

Run the tests (needs PostgreSQL 16+ reachable with a superuser):

```bash
cd backend
pip install -e ".[dev]"
TEST_PG_SUPERUSER_URL=postgresql://postgres:postgres@localhost:5432/postgres pytest -q
```

## Documents

| Document | Purpose |
| --- | --- |
| [PRODUCT_REQUIREMENTS](docs/PRODUCT_REQUIREMENTS.md) | Product scope and requirements |
| [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md) | Components, boundaries, request flow |
| [DATABASE_DESIGN](docs/DATABASE_DESIGN.md) | Tables, roles, constraints |
| [SECURITY_ARCHITECTURE](docs/SECURITY_ARCHITECTURE.md) | Controls by area |
| [THREAT_MODEL](docs/THREAT_MODEL.md) | Threats and mitigations |
| [TENANT_ISOLATION](docs/TENANT_ISOLATION.md) | How one business is kept from another |
| [API_DOCUMENTATION](docs/API_DOCUMENTATION.md) | Endpoints and conventions |
| [PAYMENT_INTEGRATION](docs/PAYMENT_INTEGRATION.md) | Payments (not started) |
| [AI_SECURITY](docs/AI_SECURITY.md) | AI controls (not started) |
| [TESTING_STRATEGY](docs/TESTING_STRATEGY.md) | What is tested and how |
| [DEPLOYMENT_GUIDE](docs/DEPLOYMENT_GUIDE.md) | Environments and release steps |
| [BACKUP_AND_RECOVERY](docs/BACKUP_AND_RECOVERY.md) | Backups, restore drills, RPO/RTO |
| [DEVELOPMENT_ROADMAP](docs/DEVELOPMENT_ROADMAP.md) | Phases and feature status |
| [KNOWN_LIMITATIONS](docs/KNOWN_LIMITATIONS.md) | What is missing or deferred |
| [ENVIRONMENT_SETUP](docs/ENVIRONMENT_SETUP.md) | Local setup |
