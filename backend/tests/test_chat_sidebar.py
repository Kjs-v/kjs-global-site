"""KJS Chat sidebar: status dots (online / on a break / offline) and each chat's last message.
You see only people who share a chat with you; a break only counts on today's attendance; a long last message
is cut to config/chat.ini preview_chars, on one line; a deleted one shows as deleted, never its text."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from starlette.testclient import TestClient

from app.core.clock import today_local
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.attendance import Attendance
from app.models.breaks import Break
from app.models.chat import ChatMessage
from app.services import break_service
from tests.conftest import HDR, login
from tests.helpers.chat import C, _channel, _send, _team, next_event
from tests.test_chat_live import OURS, WS, _hello, _login


async def _break(user_id: int, day_offset: int = 0) -> None:
    """An open break on today's attendance (or an earlier day's, day_offset < 0)."""
    day = today_local() + timedelta(days=day_offset)
    now = datetime.now(timezone.utc) + timedelta(days=day_offset)
    async with AsyncSessionLocal() as db:
        row = Attendance(user_id=user_id, day=day, check_in_at=now - timedelta(hours=2))
        db.add(row)
        await db.flush()
        db.add(Break(user_id=user_id, attendance_id=row.id, started_at=now - timedelta(minutes=5)))
        await db.commit()


# ---------- Status dots ----------
async def test_presence_needs_login(client):
    assert (await client.get(f"{C}/presence")).status_code == 401


async def test_presence_lists_only_people_i_share_a_chat_with(client):
    ids = await _team("asha", "ravi", "meena", "kiran")
    await login(client, "asha@kjsindia.com")
    await _channel(client, member_ids=[ids["ravi"]])
    await client.post(f"{C}/dm/{ids['meena']}", headers=HDR)
    body = (await client.get(f"{C}/presence")).json()
    # Nobody has the chat page open: all offline. Kiran shares no chat with asha: not listed. Asha not listed.
    assert body["states"] == {str(ids["ravi"]): "offline", str(ids["meena"]): "offline"}
    assert body["refresh_seconds"] == ini.cfg().chat.presence_refresh_seconds

    await login(client, "kiran@kjsindia.com")  # an outsider learns nothing about anyone
    assert (await client.get(f"{C}/presence")).json()["states"] == {}


async def test_a_break_today_shows_but_one_left_open_on_an_earlier_day_does_not(client):
    ids = await _team("asha", "ravi", "meena")
    await login(client, "asha@kjsindia.com")
    await _channel(client, kind="group", name="", member_ids=[ids["ravi"], ids["meena"]])
    await _break(ids["ravi"])
    await _break(ids["meena"], day_offset=-1)
    states = (await client.get(f"{C}/presence")).json()["states"]
    assert states == {str(ids["ravi"]): "break", str(ids["meena"]): "offline"}


async def test_a_night_shift_break_after_midnight_shows(client):
    """Checked in yesterday evening, break started 5 minutes ago: the break is on yesterday's attendance."""
    ids = await _team("asha", "ravi")
    await login(client, "asha@kjsindia.com")
    await client.post(f"{C}/dm/{ids['ravi']}", headers=HDR)
    async with AsyncSessionLocal() as db:
        now = datetime.now(timezone.utc)
        row = Attendance(
            user_id=ids["ravi"], day=today_local() - timedelta(days=1), check_in_at=now - timedelta(hours=4)
        )
        db.add(row)
        await db.flush()
        db.add(Break(user_id=ids["ravi"], attendance_id=row.id, started_at=now - timedelta(minutes=5)))
        await db.commit()
    assert (await client.get(f"{C}/presence")).json()["states"] == {str(ids["ravi"]): "break"}


async def test_online_is_pushed_live_and_offline_when_the_last_tab_closes():
    ids = await _team("asha", "ravi", "meena")

    def scenario():
        with TestClient(app) as tc:
            _login(tc, "asha")
            tc.post(f"{C}/dm/{ids['ravi']}", headers=HDR)
            _login(tc, "ravi")
            with tc.websocket_connect(WS, headers=OURS) as ravi:
                _hello(ravi)
                _login(tc, "asha")
                with tc.websocket_connect(WS, headers=OURS) as asha:
                    _hello(asha)
                    assert next_event(ravi) == {
                        "type": "presence",
                        "user_id": ids["asha"],
                        "state": "online",
                    }
                    assert tc.get(f"{C}/presence").json()["states"] == {str(ids["ravi"]): "online"}
                    with tc.websocket_connect(WS, headers=OURS) as asha2:  # a second tab: no new event
                        _hello(asha2)
                    # the second tab closed, the first is still open: still online, nothing sent
                    tc.post(
                        f"{C}/channels/{tc.get(f'{C}/channels').json()[0]['id']}/messages",
                        json={"body": "hi"},
                        headers=HDR,
                    )
                    assert next_event(ravi)["type"] == "message.new"
                assert next_event(ravi) == {"type": "presence", "user_id": ids["asha"], "state": "offline"}

    await asyncio.to_thread(scenario)


async def test_starting_and_ending_a_break_is_pushed_to_chat_partners(monkeypatch):
    """The break routes tell chat partners at once. The break rules themselves (shift hours, check-in) are tested in
    test_breaks.py; here start/end are stand-ins, so this test doesn't depend on today's date and time."""
    ids = await _team("asha", "ravi")

    async def fake_start(db, user):
        await _break(user.id)

    async def fake_end(db, user):
        async with AsyncSessionLocal() as s:
            await s.execute(
                update(Break).where(Break.user_id == user.id).values(ended_at=datetime.now(timezone.utc))
            )
            await s.commit()

    monkeypatch.setattr(break_service, "start", fake_start)
    monkeypatch.setattr(break_service, "end", fake_end)

    def scenario():
        with TestClient(app) as tc:
            _login(tc, "asha")
            tc.post(f"{C}/dm/{ids['ravi']}", headers=HDR)
            _login(tc, "ravi")
            with tc.websocket_connect(WS, headers=OURS) as ravi:
                _hello(ravi)
                _login(tc, "asha")
                assert tc.post("/api/v1/attendance/break/start", headers=HDR).status_code == 200
                assert next_event(ravi) == {"type": "presence", "user_id": ids["asha"], "state": "break"}
                assert tc.post("/api/v1/attendance/break/end", headers=HDR).status_code == 200
                assert next_event(ravi) == {"type": "presence", "user_id": ids["asha"], "state": "offline"}

    await asyncio.to_thread(scenario)


# ---------- Last message in the chat list ----------
async def test_chat_list_has_the_last_message_cut_to_one_line(client, monkeypatch):
    monkeypatch.setenv("KJS__CHAT__PREVIEW_CHARS", "20")
    ini.reload_now()
    try:
        ids = await _team("asha", "ravi")
        await login(client, "asha@kjsindia.com")
        empty = await _channel(client, name="empty", member_ids=[ids["ravi"]])
        ch = await _channel(client, name="sales", member_ids=[ids["ravi"]])
        await _send(client, ch["id"], "first")
        await _send(client, ch["id"], "line one\nline two is quite a lot longer")
        chats = {c["id"]: c for c in (await client.get(f"{C}/channels")).json()}
        assert chats[empty["id"]]["last"] is None
        last = chats[ch["id"]]["last"]
        assert last["text"] == "line one line two i…" and len(last["text"]) == 20
        assert last["sender_id"] == ids["asha"] and last["sender_name"] == "asha" and last["deleted"] is False
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_deleted_last_message_never_shows_its_text(client):
    ids = await _team("asha", "ravi")
    await login(client, "asha@kjsindia.com")
    ch = await _channel(client, member_ids=[ids["ravi"]])
    sent = (await _send(client, ch["id"], "secret plan")).json()
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ChatMessage)
            .where(ChatMessage.id == sent["id"])
            .values(deleted_at=datetime.now(timezone.utc))
        )
        await db.commit()
    await login(client, "ravi@kjsindia.com")
    last = (await client.get(f"{C}/channels")).json()[0]["last"]
    assert last["deleted"] is True and last["text"] == ""
