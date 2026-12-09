"""Tenant resolution and permission checks.

The business ID in the URL is only a selector. Access comes from an active
membership found under that tenant's RLS context. A business the user is not a
member of returns 404, the same as one that does not exist, so IDs cannot be probed.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, set_tenant_context
from app.core.errors import Forbidden, NotFound
from app.modules.audit import service as audit
from app.modules.identity.deps import get_auth
from app.modules.identity.service import AuthContext
from app.modules.tenancy.models import Membership, Role, RolePermission, Tenant


@dataclass
class TenantContext:
    auth: AuthContext
    tenant: Tenant
    membership: Membership
    role: Role
    permissions: frozenset[str]

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.tenant.id

    @property
    def user_id(self) -> uuid.UUID:
        return self.auth.user.id

    @property
    def is_owner(self) -> bool:
        return self.role.key == "owner"


async def get_tenant(
    business_id: uuid.UUID, auth: AuthContext = Depends(get_auth), db: AsyncSession = Depends(get_db)
) -> TenantContext:
    await set_tenant_context(db, business_id)
    row = (
        await db.execute(
            select(Membership, Role, Tenant)
            .join(Role, (Role.id == Membership.role_id) & (Role.tenant_id == Membership.tenant_id))
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(Membership.tenant_id == business_id, Membership.user_id == auth.user.id)
        )
    ).one_or_none()
    if row is None:
        raise NotFound()
    membership, role, tenant = row
    if membership.status != "active":
        raise NotFound()
    if tenant.status != "active":
        raise Forbidden("This business is suspended.", code="business_suspended")
    perms = (
        (await db.execute(select(RolePermission.permission).where(RolePermission.role_id == role.id))).scalars().all()
    )
    return TenantContext(auth=auth, tenant=tenant, membership=membership, role=role, permissions=frozenset(perms))


def require(permission: str) -> Callable[..., Coroutine[Any, Any, TenantContext]]:
    async def _dep(tc: TenantContext = Depends(get_tenant), db: AsyncSession = Depends(get_db)) -> TenantContext:
        if permission not in tc.permissions:
            await audit.record(
                db,
                tenant_id=tc.tenant_id,
                actor_user_id=tc.user_id,
                action="authz.denied",
                outcome="denied",
                data={"permission": permission},
            )
            await db.commit()
            raise Forbidden()
        return tc

    return _dep
