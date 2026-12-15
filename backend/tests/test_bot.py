"""KJS Bot (mine.md, B1): notifications copied into each person's own read-only bot chat."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatChannel, ChatMessage
from app.models.notification import Notification
from app.services import bot_service, notification_service
from tests.conftest import HDR, login
from tests.helpers.chat import C, _team


async def _notify(
    uid: int, kind: str = "leave.decided", title: str = "Your leave was approved", **kw
) -> None:
    async with AsyncSessionLocal() as db:
        notification_service.notify(
            db, [uid], kind, title, kw.get("body", ""), kw.get("link", "/employee/attendance")
        )
        await db.commit()


async def _copy() -> dict:
    async with AsyncSessionLocal() as db:
        return await bot_service.bot_copy(db)


async def _bot_chat(client) -> dict | None:
    return next(
        (c for c in (await client.get(f"{C}/channels", headers=HDR)).json() if c["kind"] == "bot"), None
    )


async def test_a_notification_appears_in_my_bot_chat_once(client):
    ids = await _team("ravi")
    await _notify(ids["ravi"], body="From 2 to 3 Nov")
    assert await _copy() == {"copied": 1, "left_out": 0, "failed": 0}
    assert await _copy() == {"copied": 0, "left_out": 0, "failed": 0}  # never twice
    await login(client, "ravi@kjsindia.com")
    chat = await _bot_chat(client)
    assert chat["title"] == "KJS Bot" and chat["muted"] is True and chat["unread"] == 1
    assert chat["last"]["sender_name"] == "KJS Bot"
    msgs = (await client.get(f"{C}/channels/{chat['id']}/messages", headers=HDR)).json()["messages"]
    assert len(msgs) == 1
    m = msgs[0]
    assert m["sender_id"] is None and m["sender_name"] == "KJS Bot"
    assert m["body"] == "Your leave was approved\nFrom 2 to 3 Nov"
    assert m["meta"]["link"] == "/employee/attendance" and m["meta"]["kind"] == "leave.decided"
    assert (await client.get(f"{C}/unread", headers=HDR)).json() == {"total": 0}  # muted: the bell counts it


async def test_one_bot_chat_per_person_and_never_someone_elses(client):
    ids = await _team("ravi", "meena")
    await _notify(ids["ravi"])
    await _notify(ids["ravi"], title="Second")
    await _notify(ids["meena"], title="Meena's")
    assert (await _copy())["copied"] == 3
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(ChatChannel).where(ChatChannel.kind == "bot"))).all()) == 2
    await login(client, "ravi@kjsindia.com")
    chat = await _bot_chat(client)
    bodies = [
        m["body"]
        for m in (await client.get(f"{C}/channels/{chat['id']}/messages", headers=HDR)).json()["messages"]
    ]
    assert bodies == ["Your leave was approved", "Second"]


async def test_left_out_mentions_monitoring_team_copies_and_old_ones():
    ids = await _team("ravi", "boss")
    await _notify(ids["ravi"], kind="chat.mention", title="m")
    await _notify(ids["ravi"], kind="monitoring.agent.tampered", title="t")
    await _notify(ids["ravi"], title="old")
    async with AsyncSessionLocal() as db:
        await notification_service.copy_to_admins(db, "leave.request", "copy")
        await db.execute(
            update(Notification)
            .where(Notification.title == "old")
            .values(created_at=datetime.now(timezone.utc) - timedelta(hours=25))
        )
        await db.commit()
    out = await _copy()
    assert out["copied"] == 0 and out["left_out"] >= 3
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(ChatMessage))).all() == []
        assert await db.scalar(select(Notification).where(Notification.bot_copied_at.is_(None))) is None


async def test_nothing_when_bot_or_chat_is_off_for_someone(monkeypatch):
    ids = await _team("ravi")
    monkeypatch.setenv("KJS__MODULES__BOT", "admin")  # admins only: ravi is an employee
    ini.reload_now()
    await _notify(ids["ravi"])
    assert await _copy() == {"copied": 0, "left_out": 1, "failed": 0}


async def test_the_bot_chat_is_read_only(client):
    ids = await _team("ravi", "meena")
    await _notify(ids["ravi"])
    await _copy()
    await login(client, "ravi@kjsindia.com")
    cid = (await _bot_chat(client))["id"]
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": "hi"}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "bot_read_only"
    r = await client.patch(f"{C}/channels/{cid}", json={"name": "mine"}, headers=HDR)
    assert r.status_code == 422
    r = await client.post(f"{C}/channels/{cid}/members", json={"user_ids": [ids["meena"]]}, headers=HDR)
    assert r.status_code == 422
    r = await client.delete(f"{C}/channels/{cid}/members/{ids['ravi']}", headers=HDR)
    assert r.status_code == 422
    mid = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"][0]["id"]
    assert (await client.delete(f"{C}/messages/{mid}", headers=HDR)).status_code == 404  # not their message
    await login(client, "meena@kjsindia.com")
    assert (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).status_code == 404  # not hers


async def test_a_link_to_an_area_the_reader_cant_open_is_left_out(client, monkeypatch):
    ids = await _team("ravi")
    await _notify(ids["ravi"], kind="ticket.assigned", link="/employee/tasks?t=5")
    await _copy()
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    await login(client, "ravi@kjsindia.com")
    cid = (await _bot_chat(client))["id"]
    m = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"][0]
    assert m["meta"]["link"] == "" and m["body"] == "Your leave was approved"


async def test_old_bot_messages_are_deleted_people_messages_stay(client):
    ids = await _team("ravi", "meena")
    await _notify(ids["ravi"])
    await _copy()
    await login(client, "ravi@kjsindia.com")
    dm = (await client.post(f"{C}/dm/{ids['meena']}", headers=HDR)).json()["id"]
    await client.post(f"{C}/channels/{dm}/messages", json={"body": "hello"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ChatMessage).values(created_at=datetime.now(timezone.utc) - timedelta(days=91))
        )
        await db.commit()
        assert (await bot_service.bot_purge(db))["deleted"] == 1
        assert [m.body for m in (await db.scalars(select(ChatMessage))).all()] == ["hello"]


def test_skip_kinds_reads_prefixes_and_exact_names():
    c = ini.cfg().bot
    assert c.skipped("monitoring.extension.silent") and c.skipped("chat.mention")
    assert not c.skipped("chat.mentioned") and not c.skipped("leave.decided")


# ---------- Tried to break it ----------


async def test_two_copy_runs_at_the_same_moment_copy_once():
    import asyncio

    ids = await _team("ravi")
    for i in range(5):
        await _notify(ids["ravi"], title=f"n{i}")
    outs = await asyncio.gather(_copy(), _copy())
    assert sum(o["copied"] for o in outs) == 5
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(ChatMessage))).all()) == 5
        assert len((await db.scalars(select(ChatChannel).where(ChatChannel.kind == "bot"))).all()) == 1


async def test_a_disabled_person_gets_nothing_and_someone_elses_chat_never_shows_mine(client):
    ids = await _team("ravi", "meena")
    async with AsyncSessionLocal() as db:
        from app.models.user import User

        (await db.get(User, ids["meena"])).status = "disabled"
        await db.commit()
    await _notify(ids["meena"])
    await _notify(ids["ravi"])
    assert await _copy() == {"copied": 1, "left_out": 1, "failed": 0}
    await login(client, "ravi@kjsindia.com")
    bots = [c for c in (await client.get(f"{C}/channels", headers=HDR)).json() if c["kind"] == "bot"]
    assert len(bots) == 1  # only my own


async def test_switching_the_bot_on_after_a_while_does_not_flood_the_chat(monkeypatch):
    ids = await _team("ravi")
    monkeypatch.setenv("KJS__MODULES__BOT", "off")
    ini.reload_now()
    from app.jobs import runner

    assert runner.should_run("bot_copy", True) is False  # off: the job doesn't run at all
    for i in range(3):
        await _notify(ids["ravi"], title=f"while off {i}")
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Notification).values(created_at=datetime.now(timezone.utc) - timedelta(days=3))
        )
        await db.commit()
    monkeypatch.setenv("KJS__MODULES__BOT", "on")
    ini.reload_now()
    assert await _copy() == {"copied": 0, "left_out": 3, "failed": 0}


async def test_text_that_looks_like_html_stays_plain_text(client):
    ids = await _team("ravi")
    await _notify(ids["ravi"], title='<img src=x onerror="alert(1)">')
    await _copy()
    await login(client, "ravi@kjsindia.com")
    cid = (await _bot_chat(client))["id"]
    m = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"][0]
    assert m["body"] == '<img src=x onerror="alert(1)">'  # stored as text; the page shows it as text (React)


async def test_a_bad_bot_setting_is_refused():
    import pytest
    from pydantic import ValidationError

    from app.core.config.ini_portal import BotIni

    for bad in ({"keep_days": 1}, {"max_age_hours": 0}, {"batch": 5}):
        with pytest.raises(ValidationError):
            BotIni(**bad)


async def test_switching_chat_off_alone_is_accepted_and_the_bot_then_does_nothing(monkeypatch):
    ids = await _team("ravi")
    monkeypatch.setenv("KJS__MODULES__CHAT", "off")  # bot stays "on": the file must not be refused
    assert ini.reload_now().modules.chat == "off"
    await _notify(ids["ravi"])
    assert await _copy() == {"copied": 0, "left_out": 1, "failed": 0}


# ---------- Code review fixes (15 Dec) ----------


async def test_a_live_bot_message_has_the_same_link_check_as_the_list(monkeypatch):
    ids = await _team("ravi")
    await _notify(ids["ravi"], kind="ticket.assigned", link="/employee/tasks?t=5")
    monkeypatch.setenv("KJS__MODULES__TICKETS", "admin")  # ravi is an employee: can't open tickets
    ini.reload_now()
    pushed = []

    async def catch(db, channel_id, event, **kw):
        pushed.append(event)

    monkeypatch.setattr(bot_service, "_push", catch)
    await _copy()
    assert pushed[0]["message"]["meta"]["link"] == ""  # not the stored /employee/tasks?t=5


async def test_one_bad_notification_never_blocks_the_queue(monkeypatch):
    ids = await _team("ravi", "meena")
    await _notify(ids["ravi"], title="breaks")
    await _notify(ids["meena"], title="fine")
    real = bot_service.bot_chat

    async def broken(db, user_id):
        if user_id == ids["ravi"]:
            raise RuntimeError("bad")
        return await real(db, user_id)

    monkeypatch.setattr(bot_service, "bot_chat", broken)
    assert await _copy() == {"copied": 1, "left_out": 0, "failed": 1}
    assert await _copy() == {
        "copied": 0,
        "left_out": 0,
        "failed": 0,
    }  # marked: never tried again, never blocks
    async with AsyncSessionLocal() as db:
        assert [m.body for m in (await db.scalars(select(ChatMessage))).all()] == ["fine"]
