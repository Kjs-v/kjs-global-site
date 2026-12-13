"""Moved from tests/test_production_checks.py: shared with other test files."""

from app.core.config import Settings

GOOD = dict(
    APP_ENV="production",
    SECRET_KEY="x" * 48,
    DATABASE_URL="postgresql+asyncpg://kjs:real-password@db:5432/kjs",
    PUBLIC_BASE_URL="https://www.kjsindia.com",
    ALLOWED_ORIGINS="https://www.kjsindia.com",
    STORAGE_DRIVER="local",
)


def make(**overrides) -> Settings:
    # _env_file=None: ignore the developer's .env so the test only sees these values
    return Settings(_env_file=None, **{**GOOD, **overrides})
