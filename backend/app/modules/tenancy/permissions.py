"""Permission catalogue and system role templates.

Permissions are strings checked on the server for every sensitive operation.
New modules add their permissions here; roles are data per tenant, seeded from
these templates and editable (except the owner role).
"""

from __future__ import annotations

BUSINESS_READ = "business.read"
BUSINESS_UPDATE = "business.update"
MEMBERS_READ = "members.read"
MEMBERS_INVITE = "members.invite"
MEMBERS_MANAGE = "members.manage"
ROLES_READ = "roles.read"
ROLES_MANAGE = "roles.manage"
AUDIT_READ = "audit.read"
CATALOG_READ = "catalog.read"
CATALOG_MANAGE = "catalog.manage"
CUSTOMERS_READ = "customers.read"
CUSTOMERS_MANAGE = "customers.manage"

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        BUSINESS_READ,
        BUSINESS_UPDATE,
        MEMBERS_READ,
        MEMBERS_INVITE,
        MEMBERS_MANAGE,
        ROLES_READ,
        ROLES_MANAGE,
        AUDIT_READ,
        CATALOG_READ,
        CATALOG_MANAGE,
        CUSTOMERS_READ,
        CUSTOMERS_MANAGE,
    }
)

OWNER_ROLE_KEY = "owner"

# key -> (name, description, permissions)
SYSTEM_ROLES: dict[str, tuple[str, str, frozenset[str]]] = {
    "owner": ("Business Owner", "Full control, including ownership.", ALL_PERMISSIONS),
    "admin": ("Business Administrator", "Manages settings, members and roles.", ALL_PERMISSIONS),
    "manager": (
        "Manager",
        "Runs daily operations.",
        frozenset({BUSINESS_READ, MEMBERS_READ, ROLES_READ, CATALOG_READ, CUSTOMERS_READ}),
    ),
    "finance": ("Finance Officer", "Invoices, payments and reports.", frozenset({BUSINESS_READ})),
    "sales": (
        "Sales Representative",
        "Customers, quotes and orders.",
        frozenset({BUSINESS_READ, CATALOG_READ, CUSTOMERS_READ, CUSTOMERS_MANAGE}),
    ),
    "support": (
        "Customer Support Agent",
        "Conversations and customer help.",
        frozenset({BUSINESS_READ, CUSTOMERS_READ}),
    ),
    "inventory": (
        "Inventory Manager",
        "Catalogue, stock and suppliers.",
        frozenset({BUSINESS_READ, CATALOG_READ, CATALOG_MANAGE}),
    ),
    "readonly": ("Read-only User", "Can view, cannot change.", frozenset({BUSINESS_READ, CATALOG_READ, CUSTOMERS_READ})),
}
