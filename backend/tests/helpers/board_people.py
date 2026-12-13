"""Moved from tests/test_board_people.py: shared with other test files."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from tests.conftest import HDR, login, make_user

B = "/api/v1/boards/ABC117-3"


async def _id(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _team() -> dict[str, int]:
    """owner (creates the board, then loses boards.manage: what's left are the owner's own rights),
    blend and pack (one step each), extra (not on the board yet), stranger (never on it)."""
    await make_user("owner@kjsindia.com", permissions=["leads.view", "boards.manage"])
    for e in ("blend", "pack", "extra", "stranger"):
        await make_user(f"{e}@kjsindia.com")
    return {e: await _id(f"{e}@kjsindia.com") for e in ("owner", "blend", "pack", "extra", "stranger")}


def _body(ids: dict[str, int], **step1) -> dict:
    return {
        "code": "abc117-3",
        "name": "3-in-1 sticks",
        "client": "Al Noor",
        "start": "2026-10-26",
        "deadline": "2026-11-07",
        "steps": [
            {
                "name": "Blending",
                "percent": 50,
                "member_ids": [ids["blend"]],
                "head_ids": [ids["blend"]],
                "task_templates": ["Weigh raw materials"],
                "checklist": ["Batch record signed"],
            }
            | step1,
            {
                "name": "Packing",
                "percent": 50,
                "member_ids": [ids["pack"]],
                "task_templates": ["Pack sticks"],
                "checklist": ["Labels checked"],
            },
        ],
    }


async def _create_as_plain_owner(client, ids) -> dict:
    await login(client, "owner@kjsindia.com")
    r = await client.post("/api/v1/boards", json=_body(ids), headers=HDR)
    assert r.status_code == 201, r.text
    async with AsyncSessionLocal() as db:  # from here on the owner has only the owner's rights
        u = await db.get(User, ids["owner"])
        u.permissions = ["leads.view"]
        await db.commit()
    return r.json()
