"""Moved from tests/test_chat.py: shared with other test files."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from tests.conftest import HDR, make_user

C = "/api/v1/chat"


def next_event(ws, skip: tuple[str, ...] = ("ping",)) -> dict:
    """The next live event on a chat WebSocket, skipping keep-alive pings (on a slow machine a ping can come first).
    skip: more types to pass over, e.g. "presence" when a status change may arrive in between."""
    while True:
        event = ws.receive_json()
        if event.get("type") not in skip:
            return event


async def _team(*names: str) -> dict[str, int]:
    for n in names:
        await make_user(f"{n}@kjsindia.com")
    async with AsyncSessionLocal() as db:
        rows = await db.execute(select(User.name, User.id))
        return {n: i for n, i in rows.all() if n in names}


async def _channel(client, **body) -> dict:
    r = await client.post(f"{C}/channels", json={"name": "sales"} | body, headers=HDR)
    assert r.status_code == 201, r.text
    return r.json()


async def _send(client, cid: int, body: str, **extra):
    return await client.post(f"{C}/channels/{cid}/messages", json={"body": body} | extra, headers=HDR)
