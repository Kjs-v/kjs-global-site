"""A mention gets attention (mine.md, mention alert): the portal's settings for it, and "quiet" on a
mention from a chat the person muted (no chime, no shaking bell; it stays in the bell as always)."""

import pytest
from pydantic import ValidationError
from sqlalchemy import update

from app.core.config import ini
from app.core.config.ini_portal import NotificationsIni
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatMember
from app.services.notification_service import _chat_of
from tests.conftest import HDR, login
from tests.helpers.chat import _channel, _send, _team


async def _bell(client) -> dict:
    return (await client.get("/api/v1/employee/notifications?unread=1", headers=HDR)).json()


async def _mute(channel_id: int, user_id: int, muted: bool = True) -> None:
    async with AsyncSessionLocal() as db:  # no route for muting yet
        await db.execute(
            update(ChatMember)
            .where(ChatMember.channel_id == channel_id, ChatMember.user_id == user_id)
            .values(muted=muted)
        )
        await db.commit()


async def test_a_mention_from_a_muted_chat_is_quiet_and_others_are_not(client):
    ids = await _team("asha", "ravi")
    await login(client, "asha@kjsindia.com")
    loud = (await _channel(client, name="sales", member_ids=[ids["ravi"]]))["id"]
    hushed = (await _channel(client, name="random", member_ids=[ids["ravi"]]))["id"]
    await _send(client, loud, "@ravi one", mention_ids=[ids["ravi"]])
    await _send(client, hushed, "@ravi two", mention_ids=[ids["ravi"]])
    await _mute(hushed, ids["ravi"])

    await login(client, "ravi@kjsindia.com")
    items = {n["link"]: n for n in (await _bell(client))["items"]}
    assert items[f"/employee/chat?c={loud}"]["quiet"] is False
    assert items[f"/employee/chat?c={hushed}"]["quiet"] is True  # still in the bell
    # Unmuted again: as of now, not when it was sent
    await _mute(hushed, ids["ravi"], muted=False)
    assert all(n["quiet"] is False for n in (await _bell(client))["items"])


async def test_someone_elses_mute_does_not_make_my_mention_quiet(client):
    ids = await _team("asha", "ravi", "meena")
    await login(client, "asha@kjsindia.com")
    cid = (await _channel(client, name="sales", member_ids=[ids["ravi"], ids["meena"]]))["id"]
    await _send(client, cid, "@ravi @meena look", mention_ids=[ids["ravi"], ids["meena"]])
    await _mute(cid, ids["meena"])
    await login(client, "ravi@kjsindia.com")
    assert (await _bell(client))["items"][0]["quiet"] is False


def test_the_chat_is_read_from_the_mention_link_only():
    assert _chat_of("/employee/chat?c=12") == 12
    assert _chat_of("/admin/chat?x=1&c=7") == 7
    assert _chat_of("/employee/tickets/5") is None
    assert _chat_of("") is None


async def test_the_portal_gets_the_mention_settings(client, monkeypatch):
    await _team("ravi")
    me = (await login(client, "ravi@kjsindia.com")).json()
    lim = me["limits"]
    assert (lim["hidden_check_seconds"], lim["mention_sound"], lim["bell_shake_seconds"]) == (60, 1, 15)
    monkeypatch.setenv("KJS__NOTIFICATIONS__MENTION_SOUND", "false")
    monkeypatch.setenv("KJS__NOTIFICATIONS__HIDDEN_CHECK_SECONDS", "0")
    ini.reload_now()
    lim = (await client.get("/api/v1/auth/me", headers=HDR)).json()["limits"]
    assert (lim["hidden_check_seconds"], lim["mention_sound"]) == (0, 0)


@pytest.mark.parametrize(
    "bad",
    [
        {"hidden_check_seconds": 10},  # faster than a tab in front (30 s)
        {"hidden_check_seconds": 601},
        {"bell_shake_seconds": 2},
        {"bell_shake_seconds": -1},
    ],
)
def test_bad_mention_settings_are_refused(bad):
    with pytest.raises(ValidationError):
        NotificationsIni(**bad)


@pytest.mark.parametrize(
    "ok", [{"hidden_check_seconds": 0}, {"hidden_check_seconds": 30}, {"bell_shake_seconds": 0}]
)
def test_off_and_the_edges_are_allowed(ok):
    NotificationsIni(**ok)
