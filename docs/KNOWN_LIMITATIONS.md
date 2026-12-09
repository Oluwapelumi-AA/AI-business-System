# Known limitations

Current as of Phase 2a (9 Dec 2026).

## Not built yet

- **Web app is English only.** Strings are in the components; extracting them for French is next.
- **Conversations and orders** appear in the menu as coming next; they are not built.
- **No product photos.** Products and services are text/numeric fields only; image upload needs the file-storage adapter (S3-compatible, Phase 2 per SYSTEM_ARCHITECTURE.md), not yet built.
- **No stock-movement history.** `products.stock_qty` is a single current-quantity field, not an audited ledger of receipts/sales/adjustments. A proper stock-movements table is Phase 2b work, alongside orders.
- **Quotes, orders, invoices, receipts, staff-recorded payments and the country capability registry** are Phase 2b: not started.
- **Frontend Content-Security-Policy** covers framing, plugins, base URI and form targets but not scripts yet (Next.js needs nonces for a strict script policy).
- **No real email provider.** Only the development console backend exists; start-up refuses it in staging and production. A provider (e.g. Postmark, Amazon SES) must be chosen and its adapter written.
- **No breached-password check.** Passwords are length-checked (12–256) and must not contain the email name.
- **No cleanup jobs** for expired sessions, email tokens, invitations or idempotency keys. Rows carry expiry times; a scheduled purge is needed before launch.
- **No platform admin endpoints.** Business suspension exists as a status field; there is no API to set it yet (Phase 8). Platform-level audit events (no tenant, e.g. failed logins) are stored but not readable through the API.
- **No account deletion or data export** (privacy features, planned before launch).
- **No explicit ownership-transfer endpoint.** Owners can add a second owner and then leave.

## Verified only partly

- **Docker Compose** has now been run end-to-end (9 Dec 2026): full build, migrations, API, web, worker and scheduler all come up and pass their health checks. Required a dependency fix (`packaging` was a missing transitive requirement of `kombu`'s Redis transport) and a Celery logging fix (`worker_hijack_root_logger=False`, so the worker keeps the app's structured JSON logs instead of Celery's own formatter).
- **CI workflow** is written but has not run on GitHub yet. The backend's `pyproject.toml` has no explicit `[tool.setuptools] packages` declaration, so `pip install -e ".[dev]"` from a full checkout (as CI does) may hit setuptools' flat-layout ambiguity ("Multiple top-level packages discovered: ['app', 'migrations']") — worth fixing before CI's first run.
- **e2e test flakiness under load**: the Playwright helper `latestEmailToken` reads the token straight from the `outbox` table's payload, but the relay (`app/modules/platform/outbox.py`) redacts `email.send` payloads (`{"redacted": True}`) once delivered, on a 5-second cycle. If a test runs slowly enough that the relay processes a row before the test reads it, the token is gone. Rare under normal speed; reproducible under heavy concurrent load. Not a code bug — a timing assumption in the test helper worth hardening (e.g. a `status != 'sent'` filter won't help; the fix is on the helper or test-env relay cadence) before relying on e2e in CI.

## Design trade-offs to revisit

- **Audit chain per tenant** serialises audit writes within one business (row lock on the chain head). Fine at SMB volumes; revisit if a single tenant needs very high write throughput.
- **Account lockout** can be triggered by someone who knows a user's email (denial of service). This is the standard trade-off; consider adding CAPTCHA or progressive delays per IP.
- **Fixed-window rate limiting** allows short bursts at window edges.
- **Encryption key for MFA secrets** comes from an environment variable. Production should load it from AWS Secrets Manager or KMS and support key rotation.
- **Real client IPs.** Browsers reach the API through the Next.js frontend, which passes `X-Forwarded-For` through and only sets it when it is missing. In production the load balancer in front of the frontend must append the client address, the frontend must not be reachable any other way, and `APP_TRUSTED_PROXY_HOPS` must equal the number of appending proxies. In local development (hops = 0) every request shares one IP for rate limiting.
- **Country and currency** cannot be changed after a business is created (protects tax and historical documents). A supported procedure comes with Phase 2.
- **Rwanda** sign-ups are blocked until in-country hosting or a hosting authorisation exists.
