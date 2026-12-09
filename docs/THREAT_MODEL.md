# Threat model

Full initial model (STRIDE, AI threats, financial risks F1–F12) is in the Phase 0 engineering report. This file tracks the controls in place.

## Assets in Phase 1

User credentials and sessions, MFA secrets, business and membership data, invitation tokens, audit log, database credentials, encryption key.

## Phase 1 threats and status

| Threat | Control | Status | Test |
| --- | --- | --- | --- |
| Credential stuffing / brute force | Per-account and per-IP limits, lockout, MFA | Implemented | `test_account_lockout_after_five_failures` |
| Account enumeration | Uniform responses and timing | Implemented | `test_register_does_not_reveal_existing_accounts`, `test_login_failures_are_generic` |
| Session theft / fixation | HttpOnly `__Host-` cookie, rotation on login and MFA, revocation | Implemented | `test_logout_revokes_session`, cookie attributes test |
| CSRF | Custom header + strict CORS + SameSite=Lax | Implemented | `test_csrf_header_required_for_cookie_requests` |
| IDOR / cross-tenant access | Membership resolution, forced RLS, composite FKs | Implemented | `test_every_tenant_route_is_isolated`, database tests |
| Privilege escalation | Grant-subset rule, owner-only rules, no self-change, re-auth | Implemented | escalation tests in `test_tenancy.py` |
| Mass assignment | `extra="forbid"` schemas | Implemented | `test_unknown_fields_rejected` |
| Invitation hijack | Token bound to email and tenant; single use; 7-day expiry | Implemented | `test_invitation_bound_to_invited_email`, token redirect test |
| MFA code replay | Last-used time step stored | Implemented | `test_mfa_enrol_login_and_replay_protection` |
| Audit tampering | Append-only grants + trigger + hash chain | Implemented | `test_audit_log_records_and_chain_verifies`, append-only test |
| Duplicate side effects | Idempotency keys, outbox | Implemented | concurrency and outbox tests |
| Secret leakage in logs | Redaction by key; outbox redaction | Implemented | outbox redaction test |
| Oversized payload DoS | 1 MiB limit | Implemented | `test_request_body_limit` |
| Lockout abuse (targeted DoS) | — | Accepted for now | See KNOWN_LIMITATIONS |
| Breached passwords | — | Not yet implemented | — |
