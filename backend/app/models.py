"""Imports every module's models so metadata is complete (used by Alembic and tests)."""

from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.catalog import models as catalog_models  # noqa: F401
from app.modules.customers import models as customers_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.platform import models as platform_models  # noqa: F401
from app.modules.tenancy import models as tenancy_models  # noqa: F401
