"""Business (tenant) endpoints (v1). Every tenant route resolves access through ``get_tenant``/``require``."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, set_user_context
from app.modules.audit import service as audit
from app.modules.identity.deps import get_verified_auth, require_recent_auth
from app.modules.identity.schemas import TokenIn
from app.modules.identity.service import AuthContext
from app.modules.platform.idempotency import request_fingerprint, run_idempotent
from app.modules.tenancy import permissions as P
from app.modules.tenancy import service
from app.modules.tenancy.deps import TenantContext, get_tenant, require
from app.modules.tenancy.models import Invitation, Role, Tenant
from app.modules.tenancy.schemas import (
    AuditEventOut,
    AuditPageOut,
    BusinessCreateIn,
    BusinessOut,
    BusinessUpdateIn,
    InvitationCreateIn,
    InvitationOut,
    MemberOut,
    MemberUpdateIn,
    MyAccessOut,
    MyBusinessOut,
    RoleCreateIn,
    RoleOut,
    RoleUpdateIn,
)

router = APIRouter(prefix="/v1", tags=["businesses"])


def _business_out(t: Tenant) -> BusinessOut:
    return BusinessOut(
        id=t.id,
        name=t.name,
        legal_name=t.legal_name,
        country_code=t.country_code,
        currency=t.currency,
        timezone=t.timezone,
        default_language=t.default_language,
        industry=t.industry,
        status=t.status,
        created_at=t.created_at,
    )


def _role_out(r: Role, perms: list[str]) -> RoleOut:
    return RoleOut(id=r.id, key=r.key, name=r.name, description=r.description, is_system=r.is_system, permissions=perms)


def _invitation_out(i: Invitation) -> InvitationOut:
    return InvitationOut(
        id=i.id,
        email=i.email,
        role_id=i.role_id,
        expires_at=i.expires_at,
        accepted_at=i.accepted_at,
        revoked_at=i.revoked_at,
        created_at=i.created_at,
    )


# ------------------------------------------------------------------ businesses ----


@router.post("/businesses", status_code=status.HTTP_201_CREATED, response_model=BusinessOut)
async def create_business(
    body: BusinessCreateIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_verified_auth),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    async def _do() -> dict:
        tenant = await service.create_business(db, auth, body)
        return _business_out(tenant).model_dump(mode="json")

    code, payload = await run_idempotent(
        db,
        user_id=auth.user.id,
        key=idempotency_key,
        fingerprint=request_fingerprint("POST", request.url.path, body.model_dump()),
        status_code=201,
        action=_do,
    )
    await db.commit()
    return JSONResponse(payload, status_code=code)


@router.get("/businesses", response_model=list[MyBusinessOut])
async def list_my_businesses(
    auth: AuthContext = Depends(get_verified_auth), db: AsyncSession = Depends(get_db)
) -> list[MyBusinessOut]:
    rows = await service.list_my_businesses(db, auth)
    return [MyBusinessOut(id=t.id, name=t.name, status=t.status, role_key=r.key, role_name=r.name) for t, r in rows]


@router.get("/businesses/{business_id}", response_model=BusinessOut)
async def get_business(tc: TenantContext = Depends(require(P.BUSINESS_READ))) -> BusinessOut:
    return _business_out(tc.tenant)


@router.get("/businesses/{business_id}/me", response_model=MyAccessOut)
async def my_access(tc: TenantContext = Depends(get_tenant)) -> MyAccessOut:
    """The caller's role and permissions in this business (drives what the UI shows)."""
    return MyAccessOut(
        business=_business_out(tc.tenant),
        membership_id=tc.membership.id,
        role_key=tc.role.key,
        role_name=tc.role.name,
        permissions=sorted(tc.permissions),
    )


@router.patch("/businesses/{business_id}", response_model=BusinessOut)
async def update_business(
    body: BusinessUpdateIn, tc: TenantContext = Depends(require(P.BUSINESS_UPDATE)), db: AsyncSession = Depends(get_db)
) -> BusinessOut:
    tenant = await service.update_business(db, tc, body)
    out = _business_out(tenant)
    await db.commit()
    return out


# ------------------------------------------------------------------ members ----


@router.get("/businesses/{business_id}/members", response_model=list[MemberOut])
async def list_members(
    tc: TenantContext = Depends(require(P.MEMBERS_READ)), db: AsyncSession = Depends(get_db)
) -> list[MemberOut]:
    return [
        MemberOut(
            id=m.id,
            user_id=u.id,
            email=u.email,
            display_name=u.display_name,
            role_id=r.id,
            role_key=r.key,
            status=m.status,
            created_at=m.created_at,
        )
        for m, u, r in await service.list_members(db, tc)
    ]


@router.patch("/businesses/{business_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_member_role(
    member_id: uuid.UUID,
    body: MemberUpdateIn,
    tc: TenantContext = Depends(require(P.MEMBERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    require_recent_auth(tc.auth)
    await service.change_member_role(db, tc, member_id, body.role_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/businesses/{business_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    member_id: uuid.UUID, tc: TenantContext = Depends(require(P.MEMBERS_MANAGE)), db: AsyncSession = Depends(get_db)
) -> Response:
    require_recent_auth(tc.auth)
    await service.remove_member(db, tc, member_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ invitations ----


@router.post("/businesses/{business_id}/invitations", status_code=status.HTTP_201_CREATED, response_model=InvitationOut)
async def create_invitation(
    body: InvitationCreateIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tc: TenantContext = Depends(require(P.MEMBERS_INVITE)),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    async def _do() -> dict:
        return _invitation_out(await service.create_invitation(db, tc, body)).model_dump(mode="json")

    code, payload = await run_idempotent(
        db,
        user_id=tc.user_id,
        key=idempotency_key,
        fingerprint=request_fingerprint("POST", request.url.path, body.model_dump(mode="json")),
        status_code=201,
        action=_do,
    )
    await db.commit()
    return JSONResponse(payload, status_code=code)


@router.get("/businesses/{business_id}/invitations", response_model=list[InvitationOut])
async def list_invitations(
    tc: TenantContext = Depends(require(P.MEMBERS_INVITE)), db: AsyncSession = Depends(get_db)
) -> list[InvitationOut]:
    return [_invitation_out(i) for i in await service.list_invitations(db, tc)]


@router.delete("/businesses/{business_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: uuid.UUID, tc: TenantContext = Depends(require(P.MEMBERS_INVITE)), db: AsyncSession = Depends(get_db)
) -> Response:
    await service.revoke_invitation(db, tc, invitation_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invitations/accept", response_model=MyBusinessOut)
async def accept_invitation(
    body: TokenIn, auth: AuthContext = Depends(get_verified_auth), db: AsyncSession = Depends(get_db)
) -> MyBusinessOut:
    tenant_id = await service.accept_invitation(db, auth, body.token)
    await db.commit()
    await set_user_context(db, auth.user.id)  # context is transaction-local
    rows = await service.list_my_businesses(db, auth)
    t, r = next((t, r) for t, r in rows if t.id == tenant_id)
    return MyBusinessOut(id=t.id, name=t.name, status=t.status, role_key=r.key, role_name=r.name)


# ------------------------------------------------------------------ roles ----


@router.get("/businesses/{business_id}/roles", response_model=list[RoleOut])
async def list_roles(
    tc: TenantContext = Depends(require(P.ROLES_READ)), db: AsyncSession = Depends(get_db)
) -> list[RoleOut]:
    return [_role_out(r, p) for r, p in await service.list_roles(db, tc)]


@router.post("/businesses/{business_id}/roles", status_code=status.HTTP_201_CREATED, response_model=RoleOut)
async def create_role(
    body: RoleCreateIn, tc: TenantContext = Depends(require(P.ROLES_MANAGE)), db: AsyncSession = Depends(get_db)
) -> RoleOut:
    require_recent_auth(tc.auth)
    role, perms = await service.create_role(db, tc, body)
    out = _role_out(role, perms)
    await db.commit()
    return out


@router.patch("/businesses/{business_id}/roles/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: uuid.UUID,
    body: RoleUpdateIn,
    tc: TenantContext = Depends(require(P.ROLES_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> RoleOut:
    require_recent_auth(tc.auth)
    role, perms = await service.update_role(db, tc, role_id, body)
    out = _role_out(role, perms)
    await db.commit()
    return out


@router.delete("/businesses/{business_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: uuid.UUID, tc: TenantContext = Depends(require(P.ROLES_MANAGE)), db: AsyncSession = Depends(get_db)
) -> Response:
    require_recent_auth(tc.auth)
    await service.delete_role(db, tc, role_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ audit ----


@router.get("/businesses/{business_id}/audit-events", response_model=AuditPageOut)
async def list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=200),
    verify: bool = Query(default=False),
    tc: TenantContext = Depends(require(P.AUDIT_READ)),
    db: AsyncSession = Depends(get_db),
) -> AuditPageOut:
    events, next_cursor = await service.list_audit_events(db, tc, limit, cursor)
    intact = (await audit.verify_tenant_chain(db, tc.tenant_id))[0] if verify else None
    return AuditPageOut(
        items=[
            AuditEventOut(
                id=e.id,
                actor_user_id=e.actor_user_id,
                actor_type=e.actor_type,
                action=e.action,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                outcome=e.outcome,
                data=e.data,
                correlation_id=e.correlation_id,
                occurred_at=e.occurred_at,
            )
            for e in events
        ],
        next_cursor=next_cursor,
        chain_intact=intact,
    )
