# Security architecture

Reference standards: OWASP ASVS 4.x (Level 2 baseline, Level 3 for authentication and, later, payments) and the OWASP Top 10. Status reflects Phase 1.

## Authentication

| Control | Implementation |
| --- | --- |
| Password storage | Argon2id (argon2-cffi), m=64 MiB, t=3, p=1; transparent rehash on login |
| Password policy | 12–256 characters; must not contain the email name. Breached-password check pending |
| Enumeration | Register and forgot-password always return 202; login errors are identical; dummy hash equalises timing |
| Sessions | 256-bit random opaque tokens; only SHA-256 hashes stored; 14-day absolute and 24-hour idle expiry; revocable |
| Cookie | `__Host-session`, HttpOnly, Secure, SameSite=Lax, Path=/, no Domain |
| Session fixation | New token on login and after MFA verification |
| Brute force | Redis rate limits: 5 failures per account and 30 attempts per IP per 15 min; MFA and re-auth limited too |
| MFA | TOTP (RFC 6238) with ±30 s skew, replay protection by time step, secret encrypted with Fernet; 10 single-use recovery codes |
| Re-authentication | Password within 15 minutes for member and role changes |
| Password reset | Single-use 30-minute token; revokes all sessions; notification email |

## Authorization

- RBAC per business: permissions checked on the server by `require(permission)`; roles are data.
- Membership-based tenant resolution; 404 for non-members (no IDOR, no ID probing).
- Anti-escalation rules: see API_DOCUMENTATION.md.
- Denied permission checks are written to the audit log.

## Data layer

- Forced Row-Level Security, least-privilege roles, composite foreign keys: see TENANT_ISOLATION.md.
- Separate roles: `app_migrator` (schema owner), `app_rw` (API, DML only), `app_relay` (outbox only).
- Parameterised queries only (SQLAlchemy); no string-built SQL with user input.

## API hardening

| Area | Control |
| --- | --- |
| Input validation | Pydantic models with `extra="forbid"` (blocks mass assignment); ISO and IANA checks |
| Size limits | 1 MiB body, enforced on declared and streamed length |
| CSRF | Custom header required on cookie-authenticated unsafe methods; strict CORS allow-list |
| Headers | nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP `default-src 'none'`, COOP/CORP, `Cache-Control: no-store`; HSTS in staging and production |
| Errors | Generic messages with correlation ID; no stack traces; submitted values never echoed |
| API docs | Disabled in staging and production |

## Secrets and configuration

- No secrets in code or images; `.env.example` holds placeholders only; `.env` is git-ignored.
- Start-up fails in staging and production if a required secret is missing, Redis is not used for rate limits, the console email backend is selected, or a CORS origin is not https.
- CI runs gitleaks on every push.

## Logging and audit

- JSON logs with correlation IDs; passwords, tokens, codes, cookies and authorization headers are redacted by key.
- Audit events: actor, tenant, action, resource, outcome, before/after where relevant, IP, correlation ID. Append-only (grants + trigger) and hash-chained per tenant; `verify=true` detects alteration.
- One-time secrets in outbox payloads are redacted after delivery.

## Pending before production

Real email provider; breached-password check; cleanup jobs; KMS-backed key management; trusted-proxy IP configuration; penetration test; WAF rules at Cloudflare.
