from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.modules.identity.schemas import StrictModel
from app.modules.tenancy import reference


class _BusinessFields(StrictModel):
    @field_validator("country_code", check_fields=False)
    @classmethod
    def _country(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.upper()
            if not reference.is_country(v):
                raise ValueError("must be an ISO 3166-1 alpha-2 country code")
        return v

    @field_validator("currency", check_fields=False)
    @classmethod
    def _currency(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.upper()
            if not reference.is_currency(v):
                raise ValueError("must be an ISO 4217 currency code")
        return v

    @field_validator("timezone", check_fields=False)
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        if v is not None and not reference.is_timezone(v):
            raise ValueError("must be an IANA time zone, e.g. Africa/Lagos")
        return v

    @field_validator("default_language", check_fields=False)
    @classmethod
    def _lang(cls, v: str | None) -> str | None:
        if v is not None and not reference.is_language_tag(v):
            raise ValueError("must be a language tag such as en or fr-CI")
        return v


class BusinessCreateIn(_BusinessFields):
    name: str = Field(min_length=1, max_length=160)
    legal_name: str | None = Field(default=None, max_length=200)
    country_code: str = Field(min_length=2, max_length=2)
    currency: str = Field(min_length=3, max_length=3)
    timezone: str = Field(min_length=1, max_length=64)
    default_language: str = Field(default="en", max_length=16)
    industry: str | None = Field(default=None, max_length=64, pattern=r"^[a-z0-9_\-]+$")


class BusinessUpdateIn(_BusinessFields):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    legal_name: str | None = Field(default=None, max_length=200)
    timezone: str | None = Field(default=None, max_length=64)
    default_language: str | None = Field(default=None, max_length=16)
    industry: str | None = Field(default=None, max_length=64, pattern=r"^[a-z0-9_\-]+$")
    # Country and currency are fixed after creation: changing them would affect
    # tax and historical documents. A supported change procedure comes with Phase 2.


class BusinessOut(BaseModel):
    id: uuid.UUID
    name: str
    legal_name: str | None
    country_code: str
    currency: str
    timezone: str
    default_language: str
    industry: str | None
    status: str
    created_at: datetime


class MyBusinessOut(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    role_key: str
    role_name: str


class MyAccessOut(BaseModel):
    business: BusinessOut
    membership_id: uuid.UUID
    role_key: str
    role_name: str
    permissions: list[str]


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    display_name: str
    role_id: uuid.UUID
    role_key: str
    status: str
    created_at: datetime


class MemberUpdateIn(StrictModel):
    role_id: uuid.UUID


class InvitationCreateIn(StrictModel):
    email: EmailStr = Field(max_length=254)
    role_id: uuid.UUID


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role_id: uuid.UUID
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class RoleOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]


class RoleCreateIn(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    permissions: list[str] = Field(max_length=200)


class RoleUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    permissions: list[str] | None = Field(default=None, max_length=200)


class AuditEventOut(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_type: str
    action: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    data: dict
    correlation_id: str | None
    occurred_at: datetime


class AuditPageOut(BaseModel):
    items: list[AuditEventOut]
    next_cursor: str | None
    chain_intact: bool | None = None
