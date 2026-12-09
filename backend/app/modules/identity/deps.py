"""Authentication dependencies."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db, set_user_context
from app.core.errors import AppError, Forbidden
from app.modules.identity.service import AuthContext, recently_reauthenticated, resolve_session


async def get_auth_partial(request: Request, db: AsyncSession = Depends(get_db)) -> AuthContext:
    """Signed in, but MFA may still be pending. Only for the MFA verification step and logout."""
    token = request.cookies.get(get_settings().session_cookie_name)
    ctx = await resolve_session(db, token)
    await set_user_context(db, ctx.user.id)
    return ctx


async def get_auth(ctx: AuthContext = Depends(get_auth_partial)) -> AuthContext:
    """Fully signed in (MFA satisfied when enabled)."""
    if not ctx.mfa_satisfied:
        raise AppError("Two-factor verification required.", code="mfa_required", status_code=401)
    return ctx


async def get_verified_auth(ctx: AuthContext = Depends(get_auth)) -> AuthContext:
    if ctx.user.email_verified_at is None:
        raise Forbidden("Verify your email address first.", code="email_not_verified")
    return ctx


def require_recent_auth(ctx: AuthContext) -> None:
    if not recently_reauthenticated(ctx):
        raise Forbidden("Confirm your password to continue.", code="reauth_required")
