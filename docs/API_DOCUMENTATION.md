# API documentation

The live, generated OpenAPI reference is at `/docs` in development (disabled in staging and production). This page covers conventions and the endpoint list.

## Conventions

- **Base path:** `/v1`. Breaking changes get a new version prefix.
- **Authentication:** opaque session token in the `__Host-session` cookie (HttpOnly, Secure, SameSite=Lax). The Next.js server forwards it; browser JavaScript never sees it.
- **CSRF:** POST, PATCH and DELETE requests that carry the session cookie must send `X-Requested-With: fetch`.
- **Idempotency:** `Idempotency-Key` header (1–128 chars) on create endpoints. Same key + same body → the original response; same key + different body → 422 `idempotency_mismatch`; still running → 409.
- **Correlation:** send `X-Request-ID` or one is generated; it is returned in the response header and in every error body.
- **Errors:** `{"error": {"code", "message", "correlation_id", "details?"}}`. No stack traces or internal details. Validation details list field locations only, never submitted values.
- **Limits:** request body 1 MiB.
- **Tenant routes** return 404 when the caller is not an active member, and 403 when they are a member without the permission.

## Endpoints

### Auth (`/v1/auth`)

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| POST | `/register` | none | Always 202 |
| POST | `/verify-email` | none | `{token}` |
| POST | `/verify-email/resend` | session | Rate limited |
| POST | `/login` | none | Sets cookie; returns `{mfa_required}` |
| POST | `/mfa/verify` | session (MFA pending) | `{code}` or `{recovery_code}`; rotates the session |
| POST | `/logout` | session | Revokes the session |
| POST | `/sessions/revoke-others` | session | Signs out every other device |
| POST | `/reauthenticate` | session | `{password}`; opens a 15-minute window for sensitive actions |
| POST | `/password/forgot` | none | Always 202 |
| POST | `/password/reset` | none | `{token, new_password}`; revokes all sessions |
| POST | `/password/change` | session | Revokes other sessions |
| GET | `/me` | session | Current user |
| POST | `/mfa/enrol` | session | Returns secret and `otpauth://` URI |
| POST | `/mfa/confirm` | session | `{code}`; returns 10 recovery codes once |
| POST | `/mfa/disable` | session | `{password, code}` |

### Businesses (`/v1`)

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/businesses` | verified email | Idempotent; caller becomes owner |
| GET | `/businesses` | verified email | The caller's businesses (switcher) |
| GET | `/businesses/{id}` | `business.read` | |
| PATCH | `/businesses/{id}` | `business.update` | Country and currency are fixed |
| GET | `/businesses/{id}/members` | `members.read` | |
| PATCH | `/businesses/{id}/members/{member_id}` | `members.manage` + re-auth | Change role |
| DELETE | `/businesses/{id}/members/{member_id}` | `members.manage` + re-auth | Last owner protected |
| POST | `/businesses/{id}/invitations` | `members.invite` | Idempotent; 7-day token by email |
| GET | `/businesses/{id}/invitations` | `members.invite` | |
| DELETE | `/businesses/{id}/invitations/{invitation_id}` | `members.invite` | Revoke |
| POST | `/invitations/accept` | verified email | Email must match the invitation |
| GET | `/businesses/{id}/roles` | `roles.read` | |
| POST | `/businesses/{id}/roles` | `roles.manage` + re-auth | Custom role |
| PATCH | `/businesses/{id}/roles/{role_id}` | `roles.manage` + re-auth | System roles are read-only |
| DELETE | `/businesses/{id}/roles/{role_id}` | `roles.manage` + re-auth | Only if unused |
| GET | `/businesses/{id}/audit-events` | `audit.read` | Cursor pagination; `verify=true` re-hashes the chain |

### Catalogue (`/v1`)

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/businesses/{id}/categories` | `catalog.manage` | |
| GET | `/businesses/{id}/categories` | `catalog.read` | Unpaginated (bounded list) |
| PATCH | `/businesses/{id}/categories/{category_id}` | `catalog.manage` | |
| DELETE | `/businesses/{id}/categories/{category_id}` | `catalog.manage` | 409 if any product references it |
| POST | `/businesses/{id}/products` | `catalog.manage` | Idempotent; `kind` is `product` or `service` |
| GET | `/businesses/{id}/products` | `catalog.read` | Cursor pagination; `?status=active\|archived` |
| GET | `/businesses/{id}/products/{product_id}` | `catalog.read` | |
| PATCH | `/businesses/{id}/products/{product_id}` | `catalog.manage` | No DELETE; archive via `{"status": "archived"}` |

### Customers (`/v1`)

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/businesses/{id}/customers` | `customers.manage` | Idempotent |
| GET | `/businesses/{id}/customers` | `customers.read` | Cursor pagination; `?status=active\|archived` |
| GET | `/businesses/{id}/customers/{customer_id}` | `customers.read` | |
| PATCH | `/businesses/{id}/customers/{customer_id}` | `customers.manage` | No DELETE; archive via `{"status": "archived"}` |

### Health

`GET /health/live`, `GET /health/ready` (checks the database).

## Privilege rules

- Nobody can grant a role holding permissions they do not hold.
- Only owners can grant the owner role or change or remove another owner.
- Nobody can change their own role.
- A business always keeps at least one owner.
