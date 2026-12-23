"""KJS Bot commands (mine.md, B5): typed in your own bot chat, answered by KJS Bot from the same data as the pages."""

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.chat import ChatChannel, ChatMember
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.ticket import Ticket
from app.services import attendance_service as att
from app.services import bot_commands, bot_service, notification_service
from tests.conftest import HDR, login
from tests.helpers.chat import C, _team
from tests.helpers.clock import ist
from tests.helpers.tickets_list import raise_


async def _bot_chat_of(client, uid: int) -> int:
    async with AsyncSessionLocal() as db:
        notification_service.notify(db, [uid], "leave.decided", "hello")
        await db.commit()
        await bot_service.bot_copy(db)
    chat = next(c for c in (await client.get(f"{C}/channels", headers=HDR)).json() if c["kind"] == "bot")
    return chat["id"]


async def _ask(client, cid: int, text: str) -> dict:
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": text}, headers=HDR)
    assert r.status_code == 201, r.text
    msgs = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"]
    return msgs[-1]


async def test_my_message_is_saved_and_the_bot_answers_and_its_not_unread(client):
    ids = await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    cid = await _bot_chat_of(client, ids["ravi"])
    reply = await _ask(client, cid, "/help")
    assert reply["sender_id"] is None and reply["sender_name"] == "KJS Bot"
    assert "/today" in reply["body"] and "/hours" in reply["body"]
    msgs = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"]
    assert [m["body"] for m in msgs[-2:]][0] == "/help" and msgs[-2]["sender_id"] == ids["ravi"]
    chat = next(c for c in (await client.get(f"{C}/channels", headers=HDR)).json() if c["id"] == cid)
    assert chat["unread"] == 0  # sending marks the chat read (as in any chat), and the answer is never unread


async def test_anything_else_gets_try_help_and_files_are_refused(client):
    ids = await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    cid = await _bot_chat_of(client, ids["ravi"])
    assert (await _ask(client, cid, "hello bot"))["body"] == "I only know a few commands. Try /help"
    assert (await _ask(client, cid, "/TODAY"))["body"] != "I only know a few commands. Try /help"  # any case
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": "", "file_ids": [1]}, headers=HDR)
    assert r.status_code == 422


async def test_someone_else_cant_ask_in_my_bot_chat(client):
    ids = await _team("ravi", "meena")
    await login(client, "ravi@kjsindia.com")
    cid = await _bot_chat_of(client, ids["ravi"])
    await login(client, "meena@kjsindia.com")
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": "/leads"}, headers=HDR)
    assert r.status_code == 404


async def _answer(email: str, text: str, now: datetime) -> str:
    from sqlalchemy import select

    from app.models.user import User

    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        return await bot_commands.answer(db, u, text, now)


async def test_today_and_hours():
    ids = await _team("ravi")
    async with AsyncSessionLocal() as db:
        from app.models.user import User

        u = await db.get(User, ids["ravi"])
        await att.check_in(db, u, now=ist("2026-10-26", "09:30"))  # Monday
        await att.check_out(db, u, now=ist("2026-10-26", "17:30"))
        await att.check_in(db, u, now=ist("2026-10-27", "09:30"))  # Tuesday, still in
    today = await _answer("ravi@kjsindia.com", "/today", ist("2026-10-27", "11:30"))
    assert "Shift: 09:30 to 18:30" in today and "Punched in: 09:30" in today and "Worked so far: 2 h" in today
    hours = await _answer("ravi@kjsindia.com", "/hours", ist("2026-10-27", "11:30"))
    assert hours == "Hours this week:\nMon 8 h\nTue 2 h\nTotal: 10 h"


async def test_leaves_counts_approved_working_days_this_year():
    ids = await _team("ravi")
    async with AsyncSessionLocal() as db:
        for start, end, status in (
            ("2026-10-26", "2026-10-27", "approved"),  # 2 working days, taken
            ("2026-11-02", "2026-11-02", "pending"),
            ("2026-11-09", "2026-11-10", "approved"),  # coming up
            ("2026-10-12", "2026-10-12", "rejected"),
        ):
            db.add(
                LeaveRequest(
                    user_id=ids["ravi"],
                    leave_type="casual",
                    start_date=date.fromisoformat(start),
                    end_date=date.fromisoformat(end),
                    reason="x",
                    status=status,
                )
            )
        await db.commit()
    text = await _answer("ravi@kjsindia.com", "/leaves", ist("2026-10-30", "10:00"))
    assert (
        text == "Leave taken this year: 2 working days\nWaiting for approval: 1\nNext leave: 09 Nov to 10 Nov"
    )


async def test_tickets_and_leads_only_mine_and_only_if_allowed(client, monkeypatch):
    ids = await _team("ravi", "raiser")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_id=ids["ravi"])
    await raise_(client, severity="Low")  # not on ravi
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).created_at = datetime.now(timezone.utc) - timedelta(hours=5)  # late
        await db.commit()
    text = await _answer("ravi@kjsindia.com", "/tickets", datetime.now(timezone.utc))
    assert text.startswith("Open tickets on you: 1") and "(late)" in text
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    assert (
        await _answer("ravi@kjsindia.com", "/tickets", datetime.now(timezone.utc)) == bot_commands.NOT_FOR_YOU
    )


async def test_leads_lists_my_new_leads_and_needs_leads_view(monkeypatch):
    ids = await _team("ravi", "meena")
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        for name, who in (("Acme Buyer", "ravi"), ("Other Buyer", "meena")):
            db.add(
                Lead(
                    source="website",
                    name=name,
                    company="Acme" if who == "ravi" else "",
                    consent=True,
                    consent_at=now,
                    assigned_to=ids[who],
                )
            )
        await db.commit()
    assert await _answer("ravi@kjsindia.com", "/leads", now) == "New leads on you: 1\nAcme Buyer (Acme)"
    # Without leads.view (roles add it to every employee here, so take it away at the source)
    monkeypatch.setattr(bot_commands, "effective_permissions", lambda u: set())
    assert await _answer("ravi@kjsindia.com", "/leads", now) == bot_commands.NOT_FOR_YOU


# ---------- Tried to break it ----------


async def test_no_answers_when_the_bot_is_switched_off(client, monkeypatch):
    ids = await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    cid = await _bot_chat_of(client, ids["ravi"])
    monkeypatch.setenv("KJS__MODULES__BOT", "admin")  # admins only: ravi is an employee
    ini.reload_now()
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": "/help"}, headers=HDR)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


async def test_empty_or_too_long_text_is_refused(client, monkeypatch):
    ids = await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    cid = await _bot_chat_of(client, ids["ravi"])
    assert (
        await client.post(f"{C}/channels/{cid}/messages", json={"body": "   "}, headers=HDR)
    ).status_code == 422
    monkeypatch.setenv("KJS__CHAT__BODY_MAX", "100")
    ini.reload_now()
    r = await client.post(f"{C}/channels/{cid}/messages", json={"body": "/help " + "x" * 200}, headers=HDR)
    assert r.status_code == 422


async def test_leave_across_new_year_counts_only_this_years_days():
    ids = await _team("ravi")
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=ids["ravi"],
                leave_type="casual",
                start_date=date(2026, 12, 30),
                end_date=date(2027, 1, 2),
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    text = await _answer("ravi@kjsindia.com", "/leaves", ist("2027-01-04", "10:00"))
    assert text.startswith(
        "Leave taken this year: 2 working days"
    )  # only 1 Jan (Fri) and 2 Jan (Sat) of 2027


async def test_hours_on_monday_morning_before_punching_is_zero_not_an_error():
    await _team("ravi")
    text = await _answer("ravi@kjsindia.com", "/hours", ist("2026-10-26", "08:00"))
    assert text == "Hours this week:\nMon 0 h\nTotal: 0 h"


async def test_a_command_with_extra_words_still_works_and_a_slash_alone_does_not():
    await _team("ravi")
    now = ist("2026-10-26", "10:00")
    assert (await _answer("ravi@kjsindia.com", "/help please", now)).startswith("Commands:")
    assert (await _answer("ravi@kjsindia.com", "/", now)) == "I only know a few commands. Try /help"


# ---------- Second review (15 Dec): no deadline, never late ----------


async def test_tickets_without_a_deadline_or_on_hold_are_never_late_or_due(client):
    from app.services import ticket_settings_service
    from tests.helpers.tickets_sla import settings

    ids = await _team("ravi", "raiser")
    await login(client, "raiser@kjsindia.com")
    held = await raise_(client, severity="Critical", assignee_id=ids["ravi"])
    async with AsyncSessionLocal() as db:
        t = await db.get(Ticket, held["id"])
        t.created_at = datetime.now(timezone.utc) - timedelta(hours=5)  # past its 4 h deadline...
        t.sla_paused_at = datetime.now(timezone.utc)  # ...but on hold
        await db.commit()
    now = datetime.now(timezone.utc)
    assert "(late)" not in await _answer("ravi@kjsindia.com", "/tickets", now)
    assert "Tickets due" not in await _answer("ravi@kjsindia.com", "/today", now)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, held["id"])).sla_paused_at = None
        await db.commit()
        sev = (await ticket_settings_service.get_settings(db))["severities"]
    await settings({"severities": [s | {"resolve_hours": None} for s in sev]})  # no deadlines at all
    assert "(late)" not in await _answer("ravi@kjsindia.com", "/tickets", now)
    assert "Tickets due" not in await _answer("ravi@kjsindia.com", "/today", now)


# ---------- The bot button on every portal page: POST /chat/bot ----------


async def test_the_button_makes_my_bot_chat_and_the_copies_land_in_the_same_one(client):
    ids = await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    first = await client.post(f"{C}/bot", headers=HDR)
    assert first.status_code == 200, first.text
    chat = first.json()
    assert (chat["kind"], chat["title"], chat["muted"]) == ("bot", "KJS Bot", True)
    assert [m["id"] for m in chat["members"]] == [ids["ravi"]]
    assert (await client.post(f"{C}/bot", headers=HDR)).json()["id"] == chat["id"]
    assert await _bot_chat_of(client, ids["ravi"]) == chat["id"]  # the notification copy went there too
    assert "/today" in (await _ask(client, chat["id"], "/help"))["body"]


async def test_the_button_pressed_twice_at_once_makes_one_chat():
    ids = await _team("ravi")
    async with (
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as a,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as b,
    ):
        await login(a, "ravi@kjsindia.com")
        await login(b, "ravi@kjsindia.com")
        ra, rb = await asyncio.gather(a.post(f"{C}/bot", headers=HDR), b.post(f"{C}/bot", headers=HDR))
    assert ra.status_code == rb.status_code == 200 and ra.json()["id"] == rb.json()["id"]
    async with AsyncSessionLocal() as db:
        members = (
            await db.scalars(select(ChatMember.user_id).where(ChatMember.channel_id == ra.json()["id"]))
        ).all()
    assert members == [ids["ravi"]]


async def test_the_button_gives_each_person_only_their_own_chat(client):
    await _team("ravi", "meena")
    await login(client, "ravi@kjsindia.com")
    ravis = (await client.post(f"{C}/bot", headers=HDR)).json()["id"]
    await login(client, "meena@kjsindia.com")
    assert (await client.post(f"{C}/bot", headers=HDR)).json()["id"] != ravis
    assert (await client.get(f"{C}/channels/{ravis}", headers=HDR)).status_code == 404


async def test_the_button_needs_a_login(client):
    assert (await client.post(f"{C}/bot", headers=HDR)).status_code == 401


@pytest.mark.parametrize("off", ["BOT", "CHAT"])
async def test_the_button_is_refused_and_makes_nothing_while_switched_off(client, monkeypatch, off):
    await _team("ravi")
    await login(client, "ravi@kjsindia.com")
    monkeypatch.setenv(f"KJS__MODULES__{off}", "off")
    ini.reload_now()
    r = await client.post(f"{C}/bot", headers=HDR)
    assert r.status_code == 404 and r.json()["code"] == "module_off"
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(ChatChannel.id).where(ChatChannel.kind == "bot")) is None
