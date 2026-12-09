"""Identity: registration, email verification, login, sessions, password reset, TOTP MFA."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pyotp
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, TooManyRequests, Unauthenticated, ValidationFailed
from app.core.ratelimit import get_rate_limiter
from app.core.request_context import get_client_ip
from app.modules.audit import service as audit
from app.modules.identity.models import EmailToken, MfaRecoveryCode, MfaTotp, Session, User
from app.modules.platform import email as email_templates
from app.modules.platform import outbox

PURPOSE_VERIFY = "verify_email"
PURPOSE_RESET = "reset_password"
RECOVERY_CODE_COUNT = 10
TOTP_ISSUER = "Business OS"


def _now() -> datetime:
    return datetime.now(UTC)


def _ip_key(prefix: str) -> str:
    return f"{prefix}:ip:{get_client_ip() or 'unknown'}"


def _account_key(email: str) -> str:
    return "login:acct:" + hashlib.sha256(email.strip().lower().encode()).hexdigest()


def validate_password(password: str, email: str) -> None:
    if not (security.PASSWORD_MIN_LENGTH <= len(password) <= security.PASSWORD_MAX_LENGTH):
        raise ValidationFailed(
            f"Password must be {security.PASSWORD_MIN_LENGTH}-{security.PASSWORD_MAX_LENGTH} characters.",
            code="weak_password",
        )
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in password.lower():
        raise ValidationFailed("Password must not contain your email name.", code="weak_password")


# ------------------------------------------------------------------ registration ----


async def _issue_email_token(db: AsyncSession, user: User, purpose: str, ttl: timedelta) -> str:
    # Invalidate earlier unused tokens for the same purpose.
    await db.execute(
        update(EmailToken)
        .where(EmailToken.user_id == user.id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None))
        .values(used_at=_now())
    )
    token = security.new_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=security.hash_token(token), expires_at=_now() + ttl))
    return token


async def register(db: AsyncSession, *, email: str, password: str, display_name: str) -> None:
    """Always behaves the same whether or not the email exists (no account enumeration)."""
    limiter = get_rate_limiter()
    if await limiter.hit(_ip_key("register"), 3600) > get_settings().token_request_limit_per_ip:
        raise TooManyRequests()
    validate_password(password, email)
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        await audit.record(
            db,
            action="user.register_duplicate",
            actor_type="system",
            resource_type="user",
            resource_id=existing.id,
            outcome="denied",
        )
        return
    user = User(email=email, password_hash=security.hash_password(password), display_name=display_name)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:  # concurrent registration with the same email
        await db.rollback()
        return
    token = await _issue_email_token(
        db, user, PURPOSE_VERIFY, timedelta(hours=get_settings().email_verification_ttl_hours)
    )
    await outbox.enqueue(db, "email.send", email_templates.verification_email(user.email, token))
    await audit.record(db, action="user.registered", actor_user_id=user.id, resource_type="user", resource_id=user.id)


async def _consume_email_token(db: AsyncSession, token: str, purpose: str) -> EmailToken:
    row = (
        await db.execute(
            select(EmailToken)
            .where(EmailToken.token_hash == security.hash_token(token), EmailToken.purpose == purpose)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= _now():
        raise ValidationFailed("This link is invalid or has expired.", code="invalid_token")
    row.used_at = _now()
    return row


async def verify_email(db: AsyncSession, token: str) -> None:
    row = await _consume_email_token(db, token, PURPOSE_VERIFY)
    user = await db.get(User, row.user_id)
    assert user is not None
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    await audit.record(
        db, action="user.email_verified", actor_user_id=user.id, resource_type="user", resource_id=user.id
    )


async def resend_verification(db: AsyncSession, user: User) -> None:
    if await get_rate_limiter().hit(f"verify:user:{user.id}", 3600) > 5:
        raise TooManyRequests()
    if user.email_verified_at is not None:
        return
    token = await _issue_email_token(
        db, user, PURPOSE_VERIFY, timedelta(hours=get_settings().email_verification_ttl_hours)
    )
    await outbox.enqueue(db, "email.send", email_templates.verification_email(user.email, token))


# ------------------------------------------------------------------ sessions ----


@dataclass
class AuthContext:
    user: User
    session: Session

    @property
    def mfa_satisfied(self) -> bool:
        return (not self.user.mfa_enabled) or self.session.mfa_verified


async def _create_session(db: AsyncSession, user: User, user_agent: str | None, mfa_verified: bool) -> str:
    s = get_settings()
    token = security.new_token()
    db.add(
        Session(
            user_id=user.id,
            token_hash=security.hash_token(token),
            mfa_verified=mfa_verified,
            reauthenticated_at=_now(),
            expires_at=_now() + timedelta(hours=s.session_absolute_ttl_hours),
            ip=get_client_ip(),
            user_agent=(user_agent or "")[:512] or None,
        )
    )
    return token


async def login(db: AsyncSession, *, email: str, password: str, user_agent: str | None) -> tuple[str, bool]:
    """Returns (session_token, mfa_required). Generic error on any failure."""
    s = get_settings()
    limiter = get_rate_limiter()
    acct_key = _account_key(email)
    if await limiter.hit(_ip_key("login"), s.login_window_seconds) > s.login_limit_per_ip:
        raise TooManyRequests()
    if await limiter.count(acct_key, s.login_window_seconds) >= s.login_fail_limit_per_account:
        await audit.record(
            db, action="auth.login_locked", actor_type="system", outcome="denied", data={"account_key": acct_key[-12:]}
        )
        await db.commit()
        raise TooManyRequests("Too many failed attempts. Try again in 15 minutes.")

    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    ok = security.verify_password(user.password_hash if user else None, password)
    if not ok or user is None or user.status != "active":
        await limiter.hit(acct_key, s.login_window_seconds)
        await audit.record(
            db,
            action="auth.login_failed",
            actor_type="system",
            outcome="denied",
            actor_user_id=user.id if user else None,
        )
        await db.commit()
        raise Unauthenticated("Email or password is incorrect.", code="invalid_credentials")

    await limiter.reset(acct_key)
    if security.password_needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)
    user.last_login_at = _now()
    token = await _create_session(db, user, user_agent, mfa_verified=not user.mfa_enabled)
    await audit.record(
        db,
        action="auth.login",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        data={"mfa_pending": user.mfa_enabled},
    )
    return token, user.mfa_enabled


async def resolve_session(db: AsyncSession, token: str | None) -> AuthContext:
    if not token:
        raise Unauthenticated()
    s = get_settings()
    row = (
        await db.execute(select(Session).where(Session.token_hash == security.hash_token(token)))
    ).scalar_one_or_none()
    now = _now()
    if (
        row is None
        or row.revoked_at is not None
        or row.expires_at <= now
        or row.last_seen_at <= now - timedelta(hours=s.session_idle_ttl_hours)
    ):
        raise Unauthenticated("Your session has expired. Sign in again.", code="session_expired")
    user = await db.get(User, row.user_id)
    if user is None or user.status != "active":
        raise Unauthenticated()
    if row.last_seen_at <= now - timedelta(minutes=5):  # throttle writes
        row.last_seen_at = now
    return AuthContext(user=user, session=row)


async def logout(db: AsyncSession, ctx: AuthContext) -> None:
    ctx.session.revoked_at = _now()
    await audit.record(
        db, action="auth.logout", actor_user_id=ctx.user.id, resource_type="session", resource_id=ctx.session.id
    )


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID, except_session: uuid.UUID | None = None) -> None:
    stmt = update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None)).values(revoked_at=_now())
    if except_session:
        stmt = stmt.where(Session.id != except_session)
    await db.execute(stmt)


async def reauthenticate(db: AsyncSession, ctx: AuthContext, password: str) -> None:
    if await get_rate_limiter().hit(f"reauth:user:{ctx.user.id}", 900) > 5:
        raise TooManyRequests()
    if not security.verify_password(ctx.user.password_hash, password):
        await audit.record(db, action="auth.reauth_failed", actor_user_id=ctx.user.id, outcome="denied")
        await db.commit()
        raise Unauthenticated("Password is incorrect.", code="invalid_credentials")
    ctx.session.reauthenticated_at = _now()


def recently_reauthenticated(ctx: AuthContext) -> bool:
    at = ctx.session.reauthenticated_at
    return at is not None and at > _now() - timedelta(minutes=get_settings().reauth_window_minutes)


# ------------------------------------------------------------------ password reset ----


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Always 'succeeds' to the caller."""
    if await get_rate_limiter().hit(_ip_key("reset"), 3600) > get_settings().token_request_limit_per_ip:
        raise TooManyRequests()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or user.status != "active":
        return
    token = await _issue_email_token(
        db, user, PURPOSE_RESET, timedelta(minutes=get_settings().password_reset_ttl_minutes)
    )
    await outbox.enqueue(db, "email.send", email_templates.password_reset_email(user.email, token))
    await audit.record(
        db, action="auth.password_reset_requested", actor_type="system", resource_type="user", resource_id=user.id
    )


async def reset_password(db: AsyncSession, token: str, new_password: str) -> None:
    row = await _consume_email_token(db, token, PURPOSE_RESET)
    user = await db.get(User, row.user_id)
    assert user is not None
    validate_password(new_password, user.email)
    user.password_hash = security.hash_password(new_password)
    user.password_changed_at = _now()
    if user.email_verified_at is None:  # proving control of the inbox verifies it
        user.email_verified_at = _now()
    await revoke_all_sessions(db, user.id)
    await outbox.enqueue(db, "email.send", email_templates.password_changed_email(user.email))
    await audit.record(
        db, action="auth.password_reset", actor_user_id=user.id, resource_type="user", resource_id=user.id
    )


async def change_password(db: AsyncSession, ctx: AuthContext, current: str, new: str) -> None:
    if not security.verify_password(ctx.user.password_hash, current):
        raise Unauthenticated("Current password is incorrect.", code="invalid_credentials")
    validate_password(new, ctx.user.email)
    ctx.user.password_hash = security.hash_password(new)
    ctx.user.password_changed_at = _now()
    await revoke_all_sessions(db, ctx.user.id, except_session=ctx.session.id)
    await outbox.enqueue(db, "email.send", email_templates.password_changed_email(ctx.user.email))
    await audit.record(
        db, action="auth.password_changed", actor_user_id=ctx.user.id, resource_type="user", resource_id=ctx.user.id
    )


# ------------------------------------------------------------------ MFA (TOTP) ----


def _recovery_hash(code: str) -> bytes:
    return security.hash_token(code.replace("-", "").strip().lower())


async def mfa_begin_enrolment(db: AsyncSession, ctx: AuthContext) -> tuple[str, str]:
    if ctx.user.mfa_enabled:
        raise Conflict("Two-factor authentication is already on.")
    secret = pyotp.random_base32()
    existing = await db.get(MfaTotp, ctx.user.id)
    if existing:
        await db.delete(existing)
        await db.flush()
    db.add(MfaTotp(user_id=ctx.user.id, secret_encrypted=security.encrypt_secret(secret)))
    uri = pyotp.TOTP(secret).provisioning_uri(name=ctx.user.email, issuer_name=TOTP_ISSUER)
    return secret, uri


def _verify_totp(row: MfaTotp, code: str) -> int | None:
    """Returns the matched time step, or None. Accepts +/- one 30 s step for clock skew."""
    if not code.isdigit() or len(code) != 6:
        return None
    totp = pyotp.TOTP(security.decrypt_secret(row.secret_encrypted))
    now_step = int(_now().timestamp()) // 30
    for step in (now_step - 1, now_step, now_step + 1):
        if security.constant_time_equals(totp.at(step * 30), code):
            return step
    return None


async def mfa_confirm_enrolment(db: AsyncSession, ctx: AuthContext, code: str) -> list[str]:
    row = await db.get(MfaTotp, ctx.user.id)
    if row is None or ctx.user.mfa_enabled:
        raise Conflict("Start enrolment first.")
    step = _verify_totp(row, code)
    if step is None:
        raise ValidationFailed("The code is not valid.", code="invalid_mfa_code")
    row.confirmed_at = _now()
    row.last_used_step = step
    ctx.user.mfa_enabled = True
    ctx.session.mfa_verified = True
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = secrets.token_hex(5)  # 40 bits each, single use, rate-limited
        codes.append(f"{raw[:5]}-{raw[5:]}")
    for c in codes:
        db.add(MfaRecoveryCode(user_id=ctx.user.id, code_hash=_recovery_hash(c)))
    await revoke_all_sessions(db, ctx.user.id, except_session=ctx.session.id)
    await audit.record(
        db, action="auth.mfa_enabled", actor_user_id=ctx.user.id, resource_type="user", resource_id=ctx.user.id
    )
    return codes


async def mfa_verify(
    db: AsyncSession, ctx: AuthContext, code: str | None, recovery_code: str | None, user_agent: str | None
) -> str:
    """Completes sign-in. Rotates the session token. Returns the new token."""
    if not ctx.user.mfa_enabled:
        raise Conflict("Two-factor authentication is not on.")
    if await get_rate_limiter().hit(f"mfa:user:{ctx.user.id}", 900) > 10:
        raise TooManyRequests()
    ok = False
    if code:
        row = await db.get(MfaTotp, ctx.user.id)
        step = _verify_totp(row, code) if row else None
        if step is not None and (row.last_used_step is None or step > row.last_used_step):  # replay protection
            row.last_used_step = step
            ok = True
    elif recovery_code:
        rc = (
            await db.execute(
                select(MfaRecoveryCode)
                .where(
                    MfaRecoveryCode.user_id == ctx.user.id,
                    MfaRecoveryCode.code_hash == _recovery_hash(recovery_code),
                    MfaRecoveryCode.used_at.is_(None),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if rc is not None:
            rc.used_at = _now()
            ok = True
    if not ok:
        await audit.record(db, action="auth.mfa_failed", actor_user_id=ctx.user.id, outcome="denied")
        await db.commit()
        raise ValidationFailed("The code is not valid.", code="invalid_mfa_code")
    ctx.session.revoked_at = _now()
    token = await _create_session(db, ctx.user, user_agent, mfa_verified=True)
    await audit.record(
        db, action="auth.mfa_verified", actor_user_id=ctx.user.id, data={"method": "totp" if code else "recovery_code"}
    )
    return token


async def mfa_disable(db: AsyncSession, ctx: AuthContext, password: str, code: str) -> None:
    if not ctx.user.mfa_enabled:
        raise Conflict("Two-factor authentication is not on.")
    row = await db.get(MfaTotp, ctx.user.id)
    if not security.verify_password(ctx.user.password_hash, password) or row is None or _verify_totp(row, code) is None:
        raise AppError("Password or code is incorrect.", code="invalid_credentials", status_code=401)
    await db.delete(row)
    await db.execute(
        update(MfaRecoveryCode)
        .where(MfaRecoveryCode.user_id == ctx.user.id, MfaRecoveryCode.used_at.is_(None))
        .values(used_at=_now())
    )
    ctx.user.mfa_enabled = False
    await audit.record(
        db, action="auth.mfa_disabled", actor_user_id=ctx.user.id, resource_type="user", resource_id=ctx.user.id
    )
