"""Migrations: reversible, and the migrated schema matches the models exactly."""

from __future__ import annotations

import os

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

import app.models  # noqa: F401
from app.core.db import Base
from tests.conftest import run_migrations


def test_downgrade_and_upgrade_round_trip():
    url = os.environ["APP_MIGRATOR_DATABASE_URL"]
    run_migrations(url, "base", downgrade=True)
    run_migrations(url, "head")


def test_models_match_migrations():
    engine = create_engine(os.environ["APP_MIGRATOR_DATABASE_URL"])
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    finally:
        engine.dispose()
    # Partial index created by hand in the migration is not on the models.
    diff = [d for d in diff if not (d[0] == "remove_index" and d[1].name == "ix_outbox_pending")]
    assert diff == [], diff
