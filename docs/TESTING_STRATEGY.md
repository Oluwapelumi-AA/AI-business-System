# Testing strategy

Tests run against a real PostgreSQL server. The harness creates a fresh database, runs the real bootstrap script and the real migrations, and connects the application as `app_user`, the same restricted role production uses. Nothing is mocked at the database layer, so Row-Level Security is exercised on every request.

## How to run

```bash
cd backend
pip install -e ".[dev]"
TEST_PG_SUPERUSER_URL=postgresql://postgres:postgres@localhost:5432/postgres pytest -q
ruff check . && ruff format --check .
```

## Latest recorded run

- **Date:** 8 Dec 2026, PostgreSQL 16.15, Python 3.13
- **Command:** `python3 -m pytest -q` (from `backend/`)
- **Result:** `51 passed in 26.91s`
- **Lint:** `ruff check .` → `All checks passed!`
- **Dependency audit:** `pip-audit` on the declared dependencies → `No known vulnerabilities found`

## Coverage by area

| File | Tests | What it proves |
| --- | --- | --- |
| `test_auth.py` | 15 | Registration without enumeration, weak passwords refused, verification single-use, generic login errors, lockout after 5 failures, cookie attributes, logout revokes, CSRF header enforced, reset revokes sessions, MFA enrol/verify, TOTP replay blocked, recovery codes single-use, MFA secret encrypted at rest, security headers, body size limit, unknown fields rejected |
| `test_tenancy.py` | 16 | Business creation seeds roles; ISO/IANA validation; multi-country; blocked country; idempotency incl. 5 concurrent duplicates; invitation flow; invitation bound to email; no owner escalation; cannot change own role; last owner protected; re-authentication required; custom roles cannot exceed creator; audit chain verifies and detects tampering; pagination |
| `test_isolation.py` | 3 | Every tenant route (auto-enumerated) is isolated; unknown IDs are 404; invitation tokens cannot be redirected to another tenant |
| `test_database_security.py` | 7 | RLS forced on all tenant tables; no app role can bypass RLS; no context sees nothing; context limits reads and writes; audit log append-only even for owner and superuser; outbox and relay role separation; composite FKs block cross-tenant references |
| `test_outbox.py` | 2 | Delivery once, token redaction, retries, dead-lettering |
| `test_migrations.py` | 2 | Downgrade to base and upgrade again; schema matches models exactly |
| `test_reference.py` | 1 | Countries with currencies and time zones for onboarding; Rwanda closed |
| `test_client_ip.py` | 4 | Client IP taken only from trusted proxy hops; spoofed entries ignored |

`test_tenancy.py` also has `test_my_access_reports_role_and_permissions`; the isolation suite now covers 14 tenant routes.

## Frontend

- `npx tsc --noEmit` and `npx eslint src`: clean. `npm run build`: succeeds.
- **Browser tests** (`frontend/e2e/onboarding.spec.ts`, Playwright in Google Chrome, against the built app and a live API): `3 passed (12.7s)`.
  1. An owner signs up, confirms email, completes onboarding (country guessed from the browser time zone), invites a sales rep; the rep signs up on a phone-sized screen, logs in through the invitation link and joins without seeing team settings; the owner promotes the rep, checks the activity record is intact, turns on two-step sign-in, logs out and back in with a code.
  2. Signed-out visitors are sent to log in.
  3. A business the person doesn't belong to shows a clear message.

## Still to add (later phases)

- Load tests (Phase 9).
- Financial property tests (Phase 2 and 5).
- AI evaluation and prompt-injection sets (Phase 3).
