"""has_boards in the 30-second check: who gets the My order boards link (by board, never by role)."""

from sqlalchemy import update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.order_board import OrderBoard
from tests.conftest import HDR, login, make_user
from tests.helpers.board_people import B, _create_as_plain_owner, _team

URL = "/api/v1/employee/updates"


async def _has(client, who: str):
    await login(client, f"{who}@kjsindia.com")
    return (await client.get(URL, headers=HDR)).json()["has_boards"]


async def test_on_a_board_or_its_owner_yes_a_stranger_no(client):
    ids = await _team()
    assert await _has(client, "blend") is False  # no board yet
    await _create_as_plain_owner(client, ids)
    assert await _has(client, "owner") is True  # only the owner's rights left
    assert await _has(client, "blend") is True
    assert await _has(client, "stranger") is False


async def test_added_and_removed_moves_it(client):
    ids = await _team()
    await _create_as_plain_owner(client, ids)
    assert await _has(client, "extra") is False
    await login(client, "owner@kjsindia.com")
    r = await client.post(f"{B}/people", json={"user_id": ids["extra"]}, headers=HDR)
    assert r.status_code < 300, r.text
    assert await _has(client, "extra") is True
    await login(client, "owner@kjsindia.com")
    r = await client.delete(f"{B}/people/{ids['extra']}", headers=HDR)
    assert r.status_code < 300, r.text
    assert await _has(client, "extra") is False


async def test_a_finished_board_still_counts(client):
    ids = await _team()
    await _create_as_plain_owner(client, ids)
    async with AsyncSessionLocal() as db:
        await db.execute(update(OrderBoard).values(status="finished"))
        await db.commit()
    assert await _has(client, "blend") is True


async def test_boards_manage_with_no_board_yet(client):
    await make_user("mgr@kjsindia.com", permissions=["boards.manage"])
    assert await _has(client, "mgr") is True


async def test_area_off_is_null(client, monkeypatch):
    await make_user("staff@kjsindia.com")
    monkeypatch.setenv("KJS__MODULES__ORDER_BOARDS", "off")
    ini.reload_now()
    assert await _has(client, "staff") is None
    monkeypatch.undo()
    ini.reload_now()
