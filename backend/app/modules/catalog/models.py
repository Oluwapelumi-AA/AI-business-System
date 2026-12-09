"""Catalogue tables: product categories and products/services.

Both tenant-owned: Row-Level Security is forced on each. ``products.category_id``
is a composite foreign key on ``(tenant_id, category_id)`` so a product can never
reference another tenant's category.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.ids import new_id


class ProductCategory(Base):
    __tablename__ = "product_categories"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Product(Base):
    """A catalogue item: a physical product (optionally stock-tracked) or a service."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku"),
        ForeignKeyConstraint(
            ["tenant_id", "category_id"], ["product_categories.tenant_id", "product_categories.id"]
        ),
        CheckConstraint("kind in ('product','service')", name="kind_valid"),
        CheckConstraint("status in ('active','archived')", name="status_valid"),
        CheckConstraint("price_minor >= 0", name="price_minor_non_negative"),
        CheckConstraint("stock_qty >= 0", name="stock_qty_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    sku: Mapped[str | None] = mapped_column(String(64))
    category_id: Mapped[uuid.UUID | None] = mapped_column()
    price_minor: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    track_inventory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    stock_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
