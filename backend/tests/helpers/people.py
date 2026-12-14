"""Moved from tests/test_people.py: shared with other test files."""

from datetime import datetime, timezone

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import people_service as svc

AFTER, BEFORE = (
    datetime(2026, 12, 7, 5, 0, tzinfo=timezone.utc),
    datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc),
)


async def seen_by(email: str, now: datetime = AFTER) -> dict:
    async with AsyncSessionLocal() as db:
        viewer = (await db.execute(User.__table__.select().where(User.email == email))).first()
        return await svc.overview(db, await db.get(User, viewer.id), now=now)


def by_id(answer: dict, key: str = "people") -> dict:
    return {p["id"]: p for p in answer[key]}


async def edit(uid: int, **values):
    async with AsyncSessionLocal() as db:
        u = await db.get(User, uid)
        for k, v in values.items():
            setattr(u, k, v)
        await db.commit()
