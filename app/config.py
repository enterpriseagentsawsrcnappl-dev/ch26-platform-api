"""Runtime settings, read from PLATFORM_* environment variables (12-factor).

Production refuses demo seed data and the local JWT secret. These checks run when Settings is
built, so a misconfigured production process fails at startup, not on the first request.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_JWT_SECRET = "local-only-jwt-secret-do-not-use-in-shared-environments"
LOCAL_DEMO_PASSWORD = "Demo-Local-2026-only"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PLATFORM_", extra="ignore")

    app_version: str = "0.1.0"
    environment: Literal["local", "test", "production"] = "local"
    database_url: str | None = None  # None: in-memory store (unit tests, quick local runs)
    demo_seed: bool = Field(default=True, validate_default=True)  # synthetic data; false in production
    demo_password: SecretStr = SecretStr(LOCAL_DEMO_PASSWORD)
    jwt_secret: SecretStr = Field(default=SecretStr(LOCAL_JWT_SECRET), validate_default=True)
    jwt_issuer: str = "agent-platform-local"
    jwt_audience: str = "agent-platform-api"
    jwt_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    cors_origins: str = ""  # comma-separated; empty disables CORS

    # Field validators (not a model validator) so a failure shows only the field's own value: SecretStr
    # values print masked, so the JWT secret never appears in a startup error.
    @field_validator("demo_seed")
    @classmethod
    def _no_demo_data_in_production(cls, value: bool, info: ValidationInfo) -> bool:
        if value and info.data.get("environment") == "production":
            raise ValueError("PLATFORM_DEMO_SEED must be false in production: demo data is refused")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _secret_rules(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw) < 32:
            raise ValueError("PLATFORM_JWT_SECRET must be at least 32 characters")
        if info.data.get("environment") == "production" and raw == LOCAL_JWT_SECRET:
            raise ValueError("PLATFORM_JWT_SECRET must be set in production")
        return value


@lru_cache
def get_settings() -> Settings:
    """Startup path. A bad setting stops the process with the field names and reasons, not the values."""
    try:
        return Settings()
    except ValidationError as exc:
        reasons = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'settings'}: {e['msg']}"
                            for e in exc.errors(include_input=False))
        raise SystemExit(f"invalid PLATFORM_* settings: {reasons}") from None
