"""Identity endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.modules.identity import service
from app.modules.identity.deps import get_auth, get_auth_partial
from app.modules.identity.schemas import (
    AcceptedOut,
    ChangePasswordIn,
    EmailIn,
    LoginIn,
    LoginOut,
    MeOut,
    MfaCodeIn,
    MfaDisableIn,
    MfaEnrolOut,
    MfaVerifyIn,
    PasswordIn,
    RecoveryCodesOut,
    RegisterIn,
    ResetPasswordIn,
    TokenIn,
)
from app.modules.identity.service import AuthContext

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.session_cookie_name,
        token,
        max_age=s.session_absolute_ttl_hours * 3600,
        path="/",
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _clear_session_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.session_cookie_name, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")


@router.post("/register", status_code=status.HTTP_202_ACCEPTED, response_model=AcceptedOut)
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)) -> AcceptedOut:
    """Always 202: the response does not reveal whether the email is already registered."""
    await service.register(db, email=body.email, password=body.password, display_name=body.display_name)
    await db.commit()
    return AcceptedOut()


@router.post("/verify-email", response_model=AcceptedOut)
async def verify_email(body: TokenIn, db: AsyncSession = Depends(get_db)) -> AcceptedOut:
    await service.verify_email(db, body.token)
    await db.commit()
    return AcceptedOut()


@router.post("/verify-email/resend", status_code=status.HTTP_202_ACCEPTED, response_model=AcceptedOut)
async def resend_verification(ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)) -> AcceptedOut:
    await service.resend_verification(db, ctx.user)
    await db.commit()
    return AcceptedOut()


@router.post("/login", response_model=LoginOut)
async def login(body: LoginIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> LoginOut:
    token, mfa_required = await service.login(
        db, email=body.email, password=body.password, user_agent=request.headers.get("user-agent")
    )
    await db.commit()
    _set_session_cookie(response, token)
    return LoginOut(mfa_required=mfa_required)


@router.post("/mfa/verify", response_model=AcceptedOut)
async def mfa_verify(
    body: MfaVerifyIn,
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_partial),
    db: AsyncSession = Depends(get_db),
) -> AcceptedOut:
    token = await service.mfa_verify(db, ctx, body.code, body.recovery_code, request.headers.get("user-agent"))
    await db.commit()
    _set_session_cookie(response, token)
    return AcceptedOut()


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, ctx: AuthContext = Depends(get_auth_partial), db: AsyncSession = Depends(get_db)
) -> Response:
    await service.logout(db, ctx)
    await db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_session_cookie(resp)
    return resp


@router.post("/sessions/revoke-others", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_other_sessions(ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)) -> Response:
    await service.revoke_all_sessions(db, ctx.user.id, except_session=ctx.session.id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reauthenticate", response_model=AcceptedOut)
async def reauthenticate(
    body: PasswordIn, ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)
) -> AcceptedOut:
    await service.reauthenticate(db, ctx, body.password)
    await db.commit()
    return AcceptedOut()


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED, response_model=AcceptedOut)
async def forgot_password(body: EmailIn, db: AsyncSession = Depends(get_db)) -> AcceptedOut:
    await service.request_password_reset(db, body.email)
    await db.commit()
    return AcceptedOut()


@router.post("/password/reset", response_model=AcceptedOut)
async def reset_password(body: ResetPasswordIn, db: AsyncSession = Depends(get_db)) -> AcceptedOut:
    await service.reset_password(db, body.token, body.new_password)
    await db.commit()
    return AcceptedOut()


@router.post("/password/change", response_model=AcceptedOut)
async def change_password(
    body: ChangePasswordIn, ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)
) -> AcceptedOut:
    await service.change_password(db, ctx, body.current_password, body.new_password)
    await db.commit()
    return AcceptedOut()


@router.get("/me", response_model=MeOut)
async def me(ctx: AuthContext = Depends(get_auth)) -> MeOut:
    u = ctx.user
    return MeOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        email_verified=u.email_verified_at is not None,
        mfa_enabled=u.mfa_enabled,
        created_at=u.created_at,
    )


@router.post("/mfa/enrol", response_model=MfaEnrolOut)
async def mfa_enrol(ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)) -> MfaEnrolOut:
    secret, uri = await service.mfa_begin_enrolment(db, ctx)
    await db.commit()
    return MfaEnrolOut(secret=secret, otpauth_uri=uri)


@router.post("/mfa/confirm", response_model=RecoveryCodesOut)
async def mfa_confirm(
    body: MfaCodeIn, ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)
) -> RecoveryCodesOut:
    codes = await service.mfa_confirm_enrolment(db, ctx, body.code)
    await db.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/mfa/disable", response_model=AcceptedOut)
async def mfa_disable(
    body: MfaDisableIn, ctx: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)
) -> AcceptedOut:
    await service.mfa_disable(db, ctx, body.password, body.code)
    await db.commit()
    return AcceptedOut()
