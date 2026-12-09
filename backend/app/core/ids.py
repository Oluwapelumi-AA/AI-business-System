"""Identifier generation: UUIDv7 (time-ordered, index-friendly, not sequential-guessable)."""

from __future__ import annotations

import uuid

import uuid_utils


def new_id() -> uuid.UUID:
    return uuid.UUID(str(uuid_utils.uuid7()))
