"""Moved from tests/test_boards.py: shared with other test files."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User


async def _ids(*emails) -> list[int]:
    async with AsyncSessionLocal() as db:
        return [await db.scalar(select(User.id).where(User.email == e)) for e in emails]


def board_body(packer: int, blender: int, start="2026-10-26", deadline="2026-11-07") -> dict:
    return {
        "code": "abc117-3",
        "name": "3-in-1 sticks",
        "client": "Al Noor Trading",
        "start": start,
        "deadline": deadline,
        "steps": [
            {
                "name": "Blending",
                "percent": 50,
                "member_ids": [blender],
                "task_templates": ["Weigh raw materials", "QC sample"],
                "checklist": ["Batch record signed"],
            },
            {
                "name": "Packing",
                "percent": 50,
                "member_ids": [packer],
                "task_templates": ["Pack 100k sticks"],
            },
        ],
    }
