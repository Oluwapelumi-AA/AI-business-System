"""catalog_permissions_backfill

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 14:30:00.000000

Pure data migration: businesses created before the catalog/customers permissions
existed have system roles seeded with the old permission set. This grants the
new permissions to existing system roles so they match the current
``SYSTEM_ROLES`` catalogue in ``app/modules/tenancy/permissions.py``, without
touching any custom (non-system) roles.

``roles`` and ``role_permissions`` have FORCE ROW LEVEL SECURITY, which applies
even to ``app_migrator`` (the table owner, running this migration). Migrations
run with no ``app.tenant_id`` session context, so a cross-tenant write needs
RLS disabled for its duration; this is the first migration in this codebase to
touch tenant-owned *data* rather than only schema, which is why this has not
come up before.
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (role_key, permission) pairs newly granted to each system role by this change.
NEW_GRANTS = [
    ('owner', 'catalog.read'), ('owner', 'catalog.manage'),
    ('owner', 'customers.read'), ('owner', 'customers.manage'),
    ('admin', 'catalog.read'), ('admin', 'catalog.manage'),
    ('admin', 'customers.read'), ('admin', 'customers.manage'),
    ('manager', 'catalog.read'), ('manager', 'customers.read'),
    ('sales', 'catalog.read'), ('sales', 'customers.read'), ('sales', 'customers.manage'),
    ('support', 'customers.read'),
    ('inventory', 'catalog.read'), ('inventory', 'catalog.manage'),
    ('readonly', 'catalog.read'), ('readonly', 'customers.read'),
]

_VALUES = ", ".join(f"('{key}', '{perm}')" for key, perm in NEW_GRANTS)


def _without_rls(body: str) -> None:
    op.execute("alter table roles disable row level security")
    op.execute("alter table role_permissions disable row level security")
    try:
        op.execute(body)
    finally:
        op.execute("alter table roles enable row level security")
        op.execute("alter table roles force row level security")
        op.execute("alter table role_permissions enable row level security")
        op.execute("alter table role_permissions force row level security")


def upgrade() -> None:
    _without_rls(
        f"""
        insert into role_permissions (tenant_id, role_id, permission)
        select r.tenant_id, r.id, v.permission
        from roles r
        join (values {_VALUES}) as v(role_key, permission) on v.role_key = r.key
        where r.is_system = true
        on conflict (role_id, permission) do nothing;
        """
    )


def downgrade() -> None:
    _without_rls(
        f"""
        delete from role_permissions rp
        using roles r, (values {_VALUES}) as v(role_key, permission)
        where rp.role_id = r.id
          and r.is_system = true
          and r.key = v.role_key
          and rp.permission = v.permission;
        """
    )
