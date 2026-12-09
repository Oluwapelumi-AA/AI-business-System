from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.modules.identity.schemas import StrictModel

# ---------------------------------------------------------------- categories ----


class CategoryCreateIn(StrictModel):
    name: str = Field(min_length=1, max_length=120)


class CategoryUpdateIn(StrictModel):
    name: str = Field(min_length=1, max_length=120)


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime


# ---------------------------------------------------------------- products ----


class ProductCreateIn(StrictModel):
    kind: Literal["product", "service"]
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    sku: str | None = Field(default=None, max_length=64)
    category_id: uuid.UUID | None = None
    price_minor: int = Field(default=0, ge=0, le=10_000_000_000)
    track_inventory: bool = False
    stock_qty: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _service_has_no_inventory(self) -> "ProductCreateIn":
        if self.kind == "service" and self.track_inventory:
            raise ValueError("A service cannot track inventory.")
        return self


class ProductUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    sku: str | None = Field(default=None, max_length=64)
    category_id: uuid.UUID | None = None
    price_minor: int | None = Field(default=None, ge=0, le=10_000_000_000)
    track_inventory: bool | None = None
    stock_qty: int | None = Field(default=None, ge=0)
    status: Literal["active", "archived"] | None = None


class ProductOut(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    description: str | None
    sku: str | None
    category_id: uuid.UUID | None
    price_minor: int
    track_inventory: bool
    stock_qty: int
    status: str
    created_at: datetime
    updated_at: datetime


class ProductPageOut(BaseModel):
    items: list[ProductOut]
    next_cursor: str | None
