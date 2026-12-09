"""Application settings.

All configuration comes from environment variables (prefix ``APP_``). Nothing
secret has a usable default: production start-up fails if a required secret is
missing or a development-only backend is selected.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    environment: Environment = Environment.DEVELOPMENT
    service_name: str = "business-os-api"

    # Database. The API connects as a login role that is a member of ``app_rw``:
    # not the table owner, not superuser, NOBYPASSRLS.
    database_url: SecretStr = SecretStr("")
    # Used only by Alembic. Owns the schema.
    migrator_database_url: SecretStr = SecretStr("")
    # Used only by the outbox relay worker (member of ``app_relay``).
    relay_database_url: SecretStr = SecretStr("")
    db_pool_size: int = 10
    db_max_overflow: int = 10

    redis_url: SecretStr = SecretStr("")

    # Fernet key (urlsafe base64, 32 bytes) for encrypting MFA secrets.
    # Production: injected from the cloud secrets manager / KMS-backed store.
    data_encryption_key: SecretStr = SecretStr("")

    # HTTP
    app_base_url: str = "http://localhost:3000"
    allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    max_request_bytes: int = 1_048_576  # 1 MiB
    # Number of trusted proxies that APPEND the client address to X-Forwarded-For
    # (e.g. 1 for an AWS load balancer; 2 for Cloudflare + load balancer). The Next.js
    # frontend does not count: it passes the header through and only sets it when
    # absent, so it must never be reachable except through those proxies.
    # The client IP is the entry that many hops from the right; anything further left
    # was supplied by the client and is ignored. 0 = use the socket address (local dev).
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    # Sessions
    session_cookie_name: str = "__Host-session"
    session_absolute_ttl_hours: int = 24 * 14
    session_idle_ttl_hours: int = 24
    reauth_window_minutes: int = 15

    # Tokens
    email_verification_ttl_hours: int = 24
    password_reset_ttl_minutes: int = 30
    invitation_ttl_days: int = 7

    # Rate limits (per window)
    login_fail_limit_per_account: int = 5
    login_limit_per_ip: int = 30
    login_window_seconds: int = 15 * 60
    token_request_limit_per_ip: int = 10

    # Backends
    rate_limit_backend: str = "redis"  # "redis" | "memory" (dev/test only)
    email_backend: str = "console"  # "console" (dev/test only); production provider pending

    @property
    def is_production_like(self) -> bool:
        return self.environment in (Environment.STAGING, Environment.PRODUCTION)

    @property
    def cookie_secure(self) -> bool:
        # __Host- cookies require Secure. Tests run over https://test.
        return True

    @model_validator(mode="after")
    def _check_production_safety(self) -> Settings:
        if not self.is_production_like:
            return self
        problems: list[str] = []
        if not self.database_url.get_secret_value():
            problems.append("APP_DATABASE_URL is required")
        if not self.data_encryption_key.get_secret_value():
            problems.append("APP_DATA_ENCRYPTION_KEY is required")
        if self.rate_limit_backend != "redis" or not self.redis_url.get_secret_value():
            problems.append("Redis rate limiting is required outside development")
        if self.email_backend == "console":
            problems.append("The console email backend is development-only")
        if any(o.startswith("http://") for o in self.allowed_origins):
            problems.append("Allowed origins must be https outside development")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
