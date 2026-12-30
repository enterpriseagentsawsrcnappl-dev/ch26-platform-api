import pytest
from pydantic import ValidationError

from app.config import LOCAL_JWT_SECRET, Settings

STRONG_SECRET = "a-production-secret-that-is-long-enough-0123456789"


def test_production_refuses_demo_seed():
    # Acceptance criterion: production startup refuses demo seed data.
    with pytest.raises(ValidationError, match="demo data is refused"):
        Settings(environment="production", demo_seed=True, jwt_secret=STRONG_SECRET)


def test_production_refuses_the_local_jwt_secret():
    with pytest.raises(ValidationError, match="must be set in production"):
        Settings(environment="production", demo_seed=False, jwt_secret=LOCAL_JWT_SECRET)


def test_production_accepts_explicit_safe_settings():
    settings = Settings(environment="production", demo_seed=False, jwt_secret=STRONG_SECRET)
    assert settings.environment == "production"
    assert settings.demo_seed is False


def test_jwt_secret_must_be_at_least_32_characters():
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(environment="local", jwt_secret="too-short")


def test_token_ttl_bounds():
    with pytest.raises(ValidationError):
        Settings(environment="local", jwt_ttl_seconds=5)


@pytest.mark.parametrize("env", ["local", "test"])
def test_non_production_may_seed_demo_data(env):
    assert Settings(environment=env, demo_seed=True).demo_seed is True


def test_startup_reports_field_reasons_without_echoing_values(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("PLATFORM_ENVIRONMENT", "production")
    monkeypatch.setenv("PLATFORM_DEMO_SEED", "true")
    monkeypatch.setenv("PLATFORM_JWT_SECRET", "short-secret-value-must-not-print")
    with pytest.raises(SystemExit) as exc:
        get_settings.__wrapped__()
    message = str(exc.value)
    assert "demo data is refused" in message
    assert "short-secret-value-must-not-print" not in message
