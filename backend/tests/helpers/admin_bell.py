"""Moved from tests/test_admin_bell.py: shared with other test files."""

from datetime import date

from app.core.database import AsyncSessionLocal
from app.services import (
    auth_service,
)

MONDAY = date(2026, 12, 7)


async def _signup(monkeypatch, email="new@x.test", name="New Person"):
    async def claims(*a, **k):
        return {"uid": f"uid-{email}", "email": email, "email_verified": True, "auth_time": 1}

    monkeypatch.setattr(auth_service, "_claims", claims)
    async with AsyncSessionLocal() as db:
        return await auth_service.signup(db, "t" * 30, name, "", "hash")
