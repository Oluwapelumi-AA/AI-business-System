from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictModel(BaseModel):
    """Rejects unknown fields (blocks mass assignment)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterIn(StrictModel):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(min_length=1, max_length=120)


class LoginIn(StrictModel):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=256)


class TokenIn(StrictModel):
    token: str = Field(min_length=10, max_length=200)


class EmailIn(StrictModel):
    email: EmailStr = Field(max_length=254)


class ResetPasswordIn(StrictModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class PasswordIn(StrictModel):
    password: str = Field(min_length=1, max_length=256)


class MfaCodeIn(StrictModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class MfaVerifyIn(StrictModel):
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, max_length=32)


class MfaDisableIn(StrictModel):
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(pattern=r"^\d{6}$")


class LoginOut(BaseModel):
    mfa_required: bool


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    email_verified: bool
    mfa_enabled: bool
    created_at: datetime


class MfaEnrolOut(BaseModel):
    secret: str
    otpauth_uri: str


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]


class AcceptedOut(BaseModel):
    status: str = "accepted"
