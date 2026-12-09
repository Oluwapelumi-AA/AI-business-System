from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.modules.identity.schemas import StrictModel


class CustomerCreateIn(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    email: EmailStr | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)


class CustomerUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    email: EmailStr | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "archived"] | None = None


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class CustomerPageOut(BaseModel):
    items: list[CustomerOut]
    next_cursor: str | None
