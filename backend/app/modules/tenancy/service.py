"""Businesses, members, invitations and roles."""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings
from app.core.db import set_tenant_context
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.ids import new_id
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import User
from app.modules.identity.service import AuthContext
from app.modules.platform import email as email_templates
from app.modules.platform import outbox
from app.modules.tenancy import permissions as P
from app.modules.tenancy import reference
from app.modules.tenancy.deps import TenantContext
from app.modules.tenancy.models import Invitation, Membership, Role, RolePermission, Tenant
from app.modules.tenancy.schemas import (
    BusinessCreateIn,
    BusinessUpdateIn,
    InvitationCreateIn,
    RoleCreateIn,
    RoleUpdateIn,
)


def _now() -> datetime:
    return datetime.now(UTC)


# ------------------------------------------------------------------ businesses ----


async def create_business(db: AsyncSession, auth: AuthContext, data: BusinessCreateIn) -> Tenant:
    if data.country_code in reference.SIGNUP_BLOCKED_COUNTRIES:
        raise ValidationFailed("Sign-up is not yet available in this country.", code="country_unavailable")
    tenant_id = new_id()
    await set_tenant_context(db, tenant_id)
    tenant = Tenant(
        id=tenant_id,
        name=data.name,
        legal_name=data.legal_name,
        country_code=data.country_code,
        currency=data.currency,
        timezone=data.timezone,
        default_language=data.default_language,
        industry=data.industry,
        created_by=auth.user.id,
    )
    db.add(tenant)
    await db.flush()

    owner_role_id: uuid.UUID | None = None
    for key, (name, description, perms) in P.SYSTEM_ROLES.items():
        role = Role(id=new_id(), tenant_id=tenant_id, key=key, name=name, description=description, is_system=True)
        db.add(role)
        await db.flush()
        db.add_all(RolePermission(tenant_id=tenant_id, role_id=role.id, permission=p) for p in sorted(perms))
        if key == P.OWNER_ROLE_KEY:
            owner_role_id = role.id
    assert owner_role_id is not None
    db.add(Membership(tenant_id=tenant_id, user_id=auth.user.id, role_id=owner_role_id))
    await db.flush()
    await audit.record(
        db,
        tenant_id=tenant_id,
        actor_user_id=auth.user.id,
        action="business.created",
        resource_type="business",
        resource_id=tenant_id,
        data={"country_code": data.country_code, "currency": data.currency},
    )
    return tenant


async def list_my_businesses(db: AsyncSession, auth: AuthContext) -> list[tuple[Tenant, Role]]:
    rows = await db.execute(
        select(Tenant, Role)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .join(Role, (Role.id == Membership.role_id))
        .where(Membership.user_id == auth.user.id, Membership.status == "active")
        .order_by(Tenant.name)
    )
    return [(t, r) for t, r in rows.all()]


async def update_business(db: AsyncSession, tc: TenantContext, data: BusinessUpdateIn) -> Tenant:
    changes = data.model_dump(exclude_unset=True)
    before = {k: getattr(tc.tenant, k) for k in changes}
    for k, v in changes.items():
        setattr(tc.tenant, k, v)
    tc.tenant.updated_at = _now()
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="business.updated",
        resource_type="business",
        resource_id=tc.tenant_id,
        data={"before": before, "after": changes},
    )
    return tc.tenant


# ------------------------------------------------------------------ roles ----


async def _role_permissions(db: AsyncSession, role_id: uuid.UUID) -> frozenset[str]:
    return frozenset(
        (await db.execute(select(RolePermission.permission).where(RolePermission.role_id == role_id))).scalars()
    )


async def _get_role(db: AsyncSession, tc: TenantContext, role_id: uuid.UUID) -> Role:
    role = (
        await db.execute(select(Role).where(Role.id == role_id, Role.tenant_id == tc.tenant_id))
    ).scalar_one_or_none()
    if role is None:
        raise NotFound()
    return role


async def _assert_can_grant(db: AsyncSession, tc: TenantContext, role: Role) -> None:
    """No one can hand out more than they hold; only owners can grant ownership."""
    if role.key == P.OWNER_ROLE_KEY and not tc.is_owner:
        raise Forbidden("Only an owner can grant the owner role.")
    if not (await _role_permissions(db, role.id)) <= tc.permissions:
        raise Forbidden("You cannot grant permissions you do not have.")


async def list_roles(db: AsyncSession, tc: TenantContext) -> list[tuple[Role, list[str]]]:
    roles = (
        (
            await db.execute(
                select(Role).where(Role.tenant_id == tc.tenant_id).order_by(Role.is_system.desc(), Role.name)
            )
        )
        .scalars()
        .all()
    )
    perms = (
        await db.execute(
            select(RolePermission.role_id, RolePermission.permission).where(RolePermission.tenant_id == tc.tenant_id)
        )
    ).all()
    by_role: dict[uuid.UUID, list[str]] = {}
    for rid, p in perms:
        by_role.setdefault(rid, []).append(p)
    return [(r, sorted(by_role.get(r.id, []))) for r in roles]


def _validate_permission_set(tc: TenantContext, perms: list[str]) -> frozenset[str]:
    wanted = frozenset(perms)
    unknown = wanted - P.ALL_PERMISSIONS
    if unknown:
        raise ValidationFailed(f"Unknown permissions: {', '.join(sorted(unknown))}", code="unknown_permission")
    if not wanted <= tc.permissions:
        raise Forbidden("You cannot grant permissions you do not have.")
    return wanted


async def create_role(db: AsyncSession, tc: TenantContext, data: RoleCreateIn) -> tuple[Role, list[str]]:
    perms = _validate_permission_set(tc, data.permissions)
    role = Role(
        id=new_id(),
        tenant_id=tc.tenant_id,
        key=f"custom-{new_id().hex[:12]}",
        name=data.name,
        description=data.description,
        is_system=False,
    )
    db.add(role)
    await db.flush()
    db.add_all(RolePermission(tenant_id=tc.tenant_id, role_id=role.id, permission=p) for p in sorted(perms))
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="role.created",
        resource_type="role",
        resource_id=role.id,
        data={"permissions": sorted(perms)},
    )
    return role, sorted(perms)


async def update_role(
    db: AsyncSession, tc: TenantContext, role_id: uuid.UUID, data: RoleUpdateIn
) -> tuple[Role, list[str]]:
    role = await _get_role(db, tc, role_id)
    if role.is_system:
        raise Forbidden("System roles cannot be edited. Create a custom role instead.")
    before = sorted(await _role_permissions(db, role.id))
    if data.name is not None:
        role.name = data.name
    if data.description is not None:
        role.description = data.description
    perms = before
    if data.permissions is not None:
        new = _validate_permission_set(tc, data.permissions)
        # Removing permissions you do not hold is also not allowed (it changes others' access).
        if not frozenset(before) <= tc.permissions:
            raise Forbidden("This role holds permissions you do not have.")
        await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        db.add_all(RolePermission(tenant_id=tc.tenant_id, role_id=role.id, permission=p) for p in sorted(new))
        perms = sorted(new)
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="role.updated",
        resource_type="role",
        resource_id=role.id,
        data={"before": before, "after": perms},
    )
    return role, perms


async def delete_role(db: AsyncSession, tc: TenantContext, role_id: uuid.UUID) -> None:
    role = await _get_role(db, tc, role_id)
    if role.is_system:
        raise Forbidden("System roles cannot be deleted.")
    in_use = (
        await db.execute(select(func.count()).select_from(Membership).where(Membership.role_id == role.id))
    ).scalar_one()
    pending = (
        await db.execute(
            select(func.count())
            .select_from(Invitation)
            .where(Invitation.role_id == role.id, Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
        )
    ).scalar_one()
    if in_use or pending:
        raise Conflict("This role is assigned to members or pending invitations.")
    await db.execute(delete(Invitation).where(Invitation.role_id == role.id))
    await db.delete(role)
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="role.deleted",
        resource_type="role",
        resource_id=role_id,
    )


# ------------------------------------------------------------------ members ----


async def list_members(db: AsyncSession, tc: TenantContext) -> list[tuple[Membership, User, Role]]:
    rows = await db.execute(
        select(Membership, User, Role)
        .join(User, User.id == Membership.user_id)
        .join(Role, (Role.id == Membership.role_id) & (Role.tenant_id == Membership.tenant_id))
        .where(Membership.tenant_id == tc.tenant_id)
        .order_by(Membership.created_at)
    )
    return [tuple(r) for r in rows.all()]  # type: ignore[misc]


async def _get_membership(db: AsyncSession, tc: TenantContext, member_id: uuid.UUID) -> tuple[Membership, Role]:
    row = (
        await db.execute(
            select(Membership, Role)
            .join(Role, (Role.id == Membership.role_id) & (Role.tenant_id == Membership.tenant_id))
            .where(Membership.id == member_id, Membership.tenant_id == tc.tenant_id)
            .with_for_update(of=Membership)
        )
    ).one_or_none()
    if row is None:
        raise NotFound()
    return row[0], row[1]


async def _owner_count(db: AsyncSession, tc: TenantContext) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(Membership)
            .join(Role, Role.id == Membership.role_id)
            .where(Membership.tenant_id == tc.tenant_id, Role.key == P.OWNER_ROLE_KEY, Membership.status == "active")
        )
    ).scalar_one()


async def change_member_role(
    db: AsyncSession, tc: TenantContext, member_id: uuid.UUID, role_id: uuid.UUID
) -> Membership:
    membership, current_role = await _get_membership(db, tc, member_id)
    if membership.user_id == tc.user_id:
        raise Forbidden("You cannot change your own role.")
    if current_role.key == P.OWNER_ROLE_KEY and not tc.is_owner:
        raise Forbidden("Only an owner can change another owner's role.")
    if not (await _role_permissions(db, current_role.id)) <= tc.permissions:
        raise Forbidden("This member holds permissions you do not have.")
    new_role = await _get_role(db, tc, role_id)
    await _assert_can_grant(db, tc, new_role)
    if current_role.key == P.OWNER_ROLE_KEY and new_role.key != P.OWNER_ROLE_KEY and await _owner_count(db, tc) <= 1:
        raise Conflict("A business must keep at least one owner.")
    membership.role_id = new_role.id
    membership.updated_at = _now()
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="member.role_changed",
        resource_type="membership",
        resource_id=membership.id,
        data={"user_id": str(membership.user_id), "from": current_role.key, "to": new_role.key},
    )
    return membership


async def remove_member(db: AsyncSession, tc: TenantContext, member_id: uuid.UUID) -> None:
    membership, role = await _get_membership(db, tc, member_id)
    if role.key == P.OWNER_ROLE_KEY:
        if not tc.is_owner:
            raise Forbidden("Only an owner can remove an owner.")
        if await _owner_count(db, tc) <= 1:
            raise Conflict("A business must keep at least one owner.")
    if membership.user_id != tc.user_id and not (await _role_permissions(db, role.id)) <= tc.permissions:
        raise Forbidden("This member holds permissions you do not have.")
    await db.delete(membership)
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="member.removed",
        resource_type="membership",
        resource_id=member_id,
        data={"user_id": str(membership.user_id), "role": role.key},
    )


# ------------------------------------------------------------------ invitations ----


def _invitation_token(tenant_id: uuid.UUID) -> str:
    # The tenant ID prefix lets acceptance set the right RLS context before lookup.
    return f"{base64.urlsafe_b64encode(tenant_id.bytes).decode().rstrip('=')}.{security.new_token()}"


def _parse_invitation_token(token: str) -> uuid.UUID:
    try:
        prefix, _ = token.split(".", 1)
        return uuid.UUID(bytes=base64.urlsafe_b64decode(prefix + "=" * (-len(prefix) % 4)))
    except (ValueError, TypeError) as exc:
        raise ValidationFailed("This invitation is invalid or has expired.", code="invalid_token") from exc


async def create_invitation(db: AsyncSession, tc: TenantContext, data: InvitationCreateIn) -> Invitation:
    role = await _get_role(db, tc, data.role_id)
    await _assert_can_grant(db, tc, role)
    email = data.email.lower()
    already = (
        await db.execute(
            select(Membership.id)
            .join(User, User.id == Membership.user_id)
            .where(Membership.tenant_id == tc.tenant_id, User.email == email)
        )
    ).first()
    if already:
        raise Conflict("This person is already a member.")
    # Revoke any earlier pending invitation for the same email.
    pending = (
        (
            await db.execute(
                select(Invitation).where(
                    Invitation.tenant_id == tc.tenant_id,
                    Invitation.email == email,
                    Invitation.accepted_at.is_(None),
                    Invitation.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for inv in pending:
        inv.revoked_at = _now()
    token = _invitation_token(tc.tenant_id)
    inv = Invitation(
        tenant_id=tc.tenant_id,
        email=email,
        role_id=role.id,
        token_hash=security.hash_token(token),
        invited_by=tc.user_id,
        expires_at=_now() + timedelta(days=get_settings().invitation_ttl_days),
    )
    db.add(inv)
    await db.flush()
    await outbox.enqueue(
        db, "email.send", email_templates.invitation_email(email, tc.tenant.name, token), tenant_id=tc.tenant_id
    )
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="invitation.created",
        resource_type="invitation",
        resource_id=inv.id,
        data={"role": role.key},
    )
    return inv


async def list_invitations(db: AsyncSession, tc: TenantContext) -> list[Invitation]:
    return list(
        (
            await db.execute(
                select(Invitation).where(Invitation.tenant_id == tc.tenant_id).order_by(Invitation.created_at.desc())
            )
        ).scalars()
    )


async def revoke_invitation(db: AsyncSession, tc: TenantContext, invitation_id: uuid.UUID) -> None:
    inv = (
        await db.execute(select(Invitation).where(Invitation.id == invitation_id, Invitation.tenant_id == tc.tenant_id))
    ).scalar_one_or_none()
    if inv is None:
        raise NotFound()
    if inv.accepted_at or inv.revoked_at:
        raise Conflict("This invitation is no longer pending.")
    inv.revoked_at = _now()
    await audit.record(
        db,
        tenant_id=tc.tenant_id,
        actor_user_id=tc.user_id,
        action="invitation.revoked",
        resource_type="invitation",
        resource_id=inv.id,
    )


async def accept_invitation(db: AsyncSession, auth: AuthContext, token: str) -> uuid.UUID:
    tenant_id = _parse_invitation_token(token)
    await set_tenant_context(db, tenant_id)
    inv = (
        await db.execute(
            select(Invitation).where(Invitation.token_hash == security.hash_token(token)).with_for_update()
        )
    ).scalar_one_or_none()
    invalid = ValidationFailed("This invitation is invalid or has expired.", code="invalid_token")
    if inv is None or inv.tenant_id != tenant_id or inv.accepted_at or inv.revoked_at or inv.expires_at <= _now():
        raise invalid
    if inv.email.lower() != auth.user.email.lower():
        await audit.record(
            db,
            tenant_id=tenant_id,
            actor_user_id=auth.user.id,
            action="invitation.accept_denied",
            resource_type="invitation",
            resource_id=inv.id,
            outcome="denied",
            data={"reason": "email_mismatch"},
        )
        await db.commit()
        raise invalid
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None or tenant.status != "active":
        raise invalid
    membership = Membership(tenant_id=tenant_id, user_id=auth.user.id, role_id=inv.role_id)
    db.add(membership)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise Conflict("You are already a member of this business.") from exc
    inv.accepted_at = _now()
    inv.accepted_by = auth.user.id
    await audit.record(
        db,
        tenant_id=tenant_id,
        actor_user_id=auth.user.id,
        action="invitation.accepted",
        resource_type="membership",
        resource_id=membership.id,
        data={"invitation_id": str(inv.id)},
    )
    return tenant_id


# ------------------------------------------------------------------ audit log ----


def _encode_cursor(ev: AuditEvent) -> str:
    return base64.urlsafe_b64encode(f"{ev.occurred_at.isoformat()}|{ev.id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, eid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), uuid.UUID(eid)
    except (ValueError, TypeError) as exc:
        raise ValidationFailed("Invalid cursor.") from exc


async def list_audit_events(
    db: AsyncSession, tc: TenantContext, limit: int, cursor: str | None
) -> tuple[list[AuditEvent], str | None]:
    stmt = select(AuditEvent).where(AuditEvent.tenant_id == tc.tenant_id)
    if cursor:
        ts, eid = _decode_cursor(cursor)
        stmt = stmt.where(tuple_(AuditEvent.occurred_at, AuditEvent.id) < tuple_(ts, eid))
    rows = list(
        (
            await db.execute(stmt.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(limit + 1))
        ).scalars()
    )
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return rows[:limit], next_cursor
