"""KJS Bot prepares a change as a card; only Confirm saves it, once (bot_changes.py, bot_cards.py). The AI is faked."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatMessage
from app.models.leave import LeaveRequest
from app.models.ticket import Ticket, TicketComment
from app.models.user import User
from app.services import bot_cards, bot_changes, bot_commands
from tests.conftest import HDR, login, make_user
from tests.helpers.chat import C, _team
from tests.helpers.leave import MON, team
from tests.test_bot_ai import _open, _say, ai, tool  # noqa: F401

TICKET = {
    "title": "Printer on floor two broken", "description": "The printer on floor two prints nothing since morning",
    "severity": "High", "type": "Incident", "project": "?", "assignee": "",
}  # fmt: skip


async def _project(client) -> str:
    return (await client.get("/api/v1/tickets/settings")).json()["projects"][0]["key"]


async def _card(client, ai, cid: int, **change) -> dict:  # noqa: F811
    ai.say = tool("raise_ticket", **(TICKET | {"project": await _project(client)} | change))
    return await _say(client, cid, "raise a ticket for the printer")


async def _decide(client, message_id: int, confirm=True):
    return await client.post(f"{C}/bot/cards/{message_id}", json={"confirm": confirm}, headers=HDR)


async def _count(model) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def test_nothing_is_saved_before_confirm_then_exactly_what_the_card_said(client, ai):  # noqa: F811
    ids = await _team("ravi", "meena")
    cid = await _open(client)
    m = await _card(client, ai, cid, assignee="Meena")
    assert m["meta"]["card"]["state"] == "pending" and m["body"].startswith("Raise this ticket?")
    assert "Assigned to: meena" in m["body"] and "Severity: High" in m["body"]
    assert await _count(Ticket) == 0
    out = (await _decide(client, m["id"])).json()
    assert out["meta"]["card"]["state"] == "done" and out["meta"]["card"]["note"].startswith("Raised as ")
    async with AsyncSessionLocal() as db:
        t = await db.scalar(select(Ticket))
    assert (t.title, t.severity, t.kind) == (TICKET["title"], "High", "Incident")
    assert (t.created_by, t.assignee_id) == (ids["ravi"], ids["meena"])
    assert out["meta"]["link"] == f"/employee/tasks?ticket={t.id}"


async def test_cancel_saves_nothing_and_stays_cancelled(client, ai):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    assert (await _decide(client, m["id"], False)).json()["meta"]["card"]["state"] == "cancelled"
    assert (await _decide(client, m["id"], True)).json()["meta"]["card"]["state"] == "cancelled"
    assert await _count(Ticket) == 0


async def test_five_clicks_at_once_save_one_ticket(client, ai):  # noqa: F811
    ids = await _team("ravi")
    m = await _card(client, ai, await _open(client))
    now = datetime.now(timezone.utc)
    got = await asyncio.gather(*(bot_cards.decide(ids["ravi"], m["id"], True, now) for _ in range(5)))
    assert {g["meta"]["card"]["state"] for g in got} <= {"done", "saving"} and await _count(Ticket) == 1
    assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "done"
    assert await _count(Ticket) == 1


async def test_only_your_own_card(client, ai):  # noqa: F811
    await _team("ravi", "meena")
    cid = await _open(client)
    m = await _card(client, ai, cid)
    plain = (await client.get(f"{C}/channels/{cid}/messages", headers=HDR)).json()["messages"][0]["id"]
    for wrong in (plain, 999_999):
        assert (await _decide(client, wrong)).status_code == 404
    await _open(client, "meena")
    assert (await _decide(client, m["id"])).status_code == 404
    client.cookies.clear()
    assert (await _decide(client, m["id"])).status_code == 401
    assert await _count(Ticket) == 0


@pytest.mark.parametrize("bad", [None, 1, "yes", "true"])
async def test_confirm_must_be_a_real_yes(client, ai, bad):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    assert (await _decide(client, m["id"], bad)).status_code == 422 and await _count(Ticket) == 0


async def test_an_old_card_cannot_be_confirmed(client, ai):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ChatMessage).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=31))
        )
        await db.commit()
    assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "expired"
    assert await _count(Ticket) == 0


async def test_rights_taken_away_between_card_and_confirm(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    card = (await _decide(client, m["id"])).json()["meta"]["card"]
    assert (
        card["state"] == "failed" and bot_commands.NOT_FOR_YOU in card["note"] and await _count(Ticket) == 0
    )


async def test_a_change_replaces_the_older_card(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    first = await _card(client, ai, cid)
    second = await _card(client, ai, cid, severity="Low", correction=True)
    sent = ai.sent[-1]["messages"]
    assert sent[-2]["content"] == bot_cards.FOR_AI["pending"]  # the AI knows it was not saved
    assert (await _decide(client, first["id"])).json()["meta"]["card"]["state"] == "replaced"
    assert (await _decide(client, second["id"])).json()["meta"]["card"]["state"] == "done"
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Ticket.severity))).all() == ["Low"]


async def test_saving_that_breaks_is_told_as_unknown_and_never_tried_again(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    tries = []

    async def boom(db, u, v):
        tries.append(1)
        raise RuntimeError("odd")

    real = bot_changes.CHANGES["raise_ticket"]
    broken = type(real)(real.description, area=real.area, takes=real.takes, prepare=real.prepare, save=boom)
    monkeypatch.setitem(bot_changes.CHANGES, "raise_ticket", broken)
    for _ in range(2):
        assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "unsure"
    assert tries == [1]


@pytest.mark.parametrize(
    "change, says",
    [
        ({"title": "Printer"}, "at least 3 words in the title"), ({"description": ""}, "words in the description"),
        ({"severity": "Huge"}, "Which severity"), ({"project": "Moon"}, "Which project"),
        ({"assignee": "Zorro"}, "can't find Zorro"), ({"assignee": "me e"}, "Which one: "), ({"title": "a b " * 60}, "title under 200"),
    ],
)  # fmt: skip
async def test_something_missing_is_asked_not_guessed(client, ai, change, says):  # noqa: F811
    await _team("ravi")
    for n in ("Meena Rao", "Meeta Edwin", "Mela Euler"):
        await _named(n)
    m = await _card(client, ai, await _open(client), **change)
    assert says in m["body"] and "card" not in m["meta"], m["body"]


async def _named(name: str) -> None:
    email = f"{name.split()[0].lower()}@kjsindia.com"
    await make_user(email)
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == email).values(name=name))
        await db.commit()


async def test_names_from_our_list_are_not_sent_to_the_ai(client, ai):  # noqa: F811
    await _team("ravi")
    for n in ("Meena Rao", "Meenakshi Iyer"):
        await _named(n)
    cid = await _open(client)
    assert "Meenakshi Iyer" in (await _card(client, ai, cid, assignee="Meen"))["body"]
    await _say(client, cid, "the first one")
    assert "Iyer" not in str(ai.sent[-1]["messages"]) and "several match" in str(ai.sent[-1]["messages"])


async def test_a_comment(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    m = await _card(client, ai, cid)
    await _decide(client, m["id"])
    async with AsyncSessionLocal() as db:
        number = await db.scalar(select(Ticket.number))
    ai.say = tool("comment_on_ticket", number=number, comment="The vendor comes tomorrow")
    m = await _say(client, cid, "comment on it")
    assert "Printer on floor two" in m["body"] and await _count(TicketComment) == 0
    assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "done"
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(TicketComment.body)) == "The vendor comes tomorrow"
    ai.say = tool("comment_on_ticket", number=999_999, comment="x")
    assert "no ticket" in (await _say(client, cid, "comment"))["body"]
    ai.say = tool("comment_on_ticket", number=number, comment="  \x00 ")
    assert "Write something" in (await _say(client, cid, "comment"))["body"]


LEAVE = {
    "leave_type": "casual",
    "first_day": MON.isoformat(),
    "last_day": MON.isoformat(),
    "reason": "Family function",
}


async def test_leave_goes_to_the_manager_like_from_the_form(client, ai):  # noqa: F811
    await team()
    cid = await _open(client, "amy")
    ai.say = tool("ask_leave", **LEAVE)
    m = await _say(client, cid, "leave please")
    assert (
        "Working days: 1" in m["body"]
        and f"{MON:%a %d %b %Y}" in m["body"]
        and await _count(LeaveRequest) == 0
    )
    card = (await _decide(client, m["id"])).json()["meta"]["card"]
    assert card["state"] == "done" and "mia" in card["note"]
    async with AsyncSessionLocal() as db:
        r = await db.scalar(select(LeaveRequest))
    assert (r.start_date, r.end_date, r.reason, r.status) == (MON, MON, "Family function", "pending")
    m = await _say(client, cid, "again the same")  # overlaps: the page's own refusal
    card = (await _decide(client, m["id"])).json()["meta"]["card"]
    assert card["state"] == "failed" and "already have" in card["note"] and await _count(LeaveRequest) == 1


async def test_half_a_day(client, ai):  # noqa: F811
    await team()
    cid = await _open(client, "amy")
    ai.say = tool("ask_leave", **LEAVE, half_day="second_half")
    m = await _say(client, cid, "half day")
    assert "Working days: 0.5" in m["body"]
    await _decide(client, m["id"])
    async with AsyncSessionLocal() as db:
        r = await db.scalar(select(LeaveRequest))
    assert r.is_half_day and r.half_day_session == "second_half"


@pytest.mark.parametrize(
    "change, says",
    [
        ({"reason": ""}, "What is the reason"), ({"reason": "x" * 600}, "reason under 500"), ({"leave_type": "moon"}, "Which leave"),
        ({"last_day": (MON - timedelta(days=1)).isoformat()}, "End date cannot be earlier"),
        ({"last_day": "9999-01-01"}, "can be at most"),
        ({"last_day": (MON + timedelta(days=1)).isoformat(), "half_day": "first_half"}, "one day only"),
        ({"first_day": (MON - timedelta(days=1)).isoformat(), "last_day": (MON - timedelta(days=1)).isoformat()}, "Sundays"),
    ],
)  # fmt: skip
async def test_leave_that_makes_no_sense_is_asked_about(client, ai, change, says):  # noqa: F811
    await team()
    cid = await _open(client, "amy")
    ai.say = tool("ask_leave", **(LEAVE | change))
    m = await _say(client, cid, "leave")
    assert says in m["body"] and "card" not in m["meta"], m["body"]


async def test_two_changes_at_once_give_one_card_and_say_so(client, ai):  # noqa: F811
    from app.services import llm

    await _team("ravi")
    cid = await _open(client)
    values = TICKET | {"project": await _project(client)}
    ai.say = llm.Picked("", [("raise_ticket", values), ("raise_ticket", values | {"severity": "Low"})], 5)
    m = await _say(client, cid, "two tickets")
    assert "One thing at a time" in m["body"] and m["meta"]["card"]["state"] == "pending"


async def test_the_bot_off_or_logged_out_cannot_confirm(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    monkeypatch.setenv("KJS__MODULES__BOT", "off")
    ini.reload_now()
    assert (await _decide(client, m["id"])).status_code == 404 and await _count(Ticket) == 0
    await login(client, "ravi@kjsindia.com")


async def test_a_separate_request_leaves_the_first_card_alone(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    first = await _card(client, ai, cid)
    second = await _card(client, ai, cid, title="Lights on floor three broken")
    for m in (first, second):
        assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "done"
    assert await _count(Ticket) == 2


async def test_a_correction_replaces_only_the_newest_card(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    printer = await _card(client, ai, cid)
    lights = await _card(client, ai, cid, title="Lights on floor three broken")
    await _card(client, ai, cid, title="Lights on floor three broken", severity="Low", correction=True)
    states = [(await _decide(client, m["id"])).json()["meta"]["card"]["state"] for m in (printer, lights)]
    assert states == ["done", "replaced"]


async def test_a_correction_after_confirm_never_makes_a_second_ticket(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    await _decide(client, (await _card(client, ai, cid))["id"])
    m = await _card(client, ai, cid, severity="Low", correction=True)
    assert m["body"] == bot_cards.SAVED and "card" not in m["meta"] and await _count(Ticket) == 1
    assert (
        "card" in (await _card(client, ai, cid, title="Something else is broken"))["meta"]
    )  # a new one is fine


async def test_comments_switched_off_in_the_settings(client, ai):  # noqa: F811
    from app.models.ticket import TicketSettings

    await _team("ravi")
    cid = await _open(client)
    await _decide(client, (await _card(client, ai, cid))["id"])
    async with AsyncSessionLocal() as db:
        number = await db.scalar(select(Ticket.number))
    ai.say = tool("comment_on_ticket", number=number, comment="Hello there")
    m = await _say(client, cid, "comment")
    async with AsyncSessionLocal() as db:
        row = await db.get(TicketSettings, 1)
        row.data = {**row.data, "hidden_tabs": ["Comments"]}
        await db.commit()
    card = (await _decide(client, m["id"])).json()["meta"]["card"]
    assert card["state"] == "failed" and "switched off" in card["note"] and await _count(TicketComment) == 0
    assert "switched off" in (await _say(client, cid, "comment"))["body"]


@pytest.mark.parametrize("area", ["on", "off"])
async def test_the_balance_is_told_only_when_balances_are_open(client, ai, monkeypatch, area):  # noqa: F811
    from tests.helpers.leave import live_since

    await team()
    await live_since()
    cid = await _open(client, "amy")
    monkeypatch.setenv("KJS__MODULES__LEAVE", area)
    ini.reload_now()
    ai.say = tool("ask_leave", **LEAVE)
    assert ("balance does not cover" in (await _say(client, cid, "leave"))["body"]) is (area == "on")


async def test_a_colleague_with_my_name_is_not_me(client, ai):  # noqa: F811
    await _team("ravi")
    await make_user("ravi2@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).values(name="Amit Kumar"))
        await db.commit()
    cid = await _open(client)
    assert "more than one Amit Kumar" in (await _card(client, ai, cid, assignee="amit kumar"))["body"]
    assert "card" in (await _card(client, ai, cid, assignee="me"))["meta"]


def test_a_renamed_word_wins_over_what_another_is_saved_as():
    s = {"severities": [{"key": "High"}, {"key": "Medium"}], "terms": {"High": "Urgent", "Medium": "High"}}
    assert [bot_changes._key(s, "severities", w) for w in ("high", "Urgent", "Medium", "x")] == [
        "Medium", "High", "Medium", None,
    ]  # fmt: skip


def test_odd_characters_in_what_the_ai_sends():
    from app.services import bot_ai

    said = {"number": 5, "comment": "fails on \\u0000 and \x00here", "correction": False}
    ((_, got),) = bot_ai._wanted([("comment_on_ticket", said)], bot_ai.ACTIONS)
    assert got["comment"] == "fails on \\u0000 and here"


def test_changes_this_person_may_not_ask_for_are_not_named():
    from app.services import bot_ai

    now = datetime.now(timezone.utc)
    assert "raise_ticket" not in bot_ai.system_prompt(now, []) and "Confirm" not in bot_ai.system_prompt(
        now, []
    )
    assert "ask_leave only prepare" in bot_ai.system_prompt(now, ["ask_leave"])


async def _show(client, message_id: int, confirm=False):
    return await client.post(
        f"{C}/bot/cards/{message_id}", json={"confirm": confirm, "show": True}, headers=HDR
    )


@pytest.mark.parametrize("confirm", [False, True])
async def test_show_me_saves_nothing_and_uses_up_the_card(client, ai, confirm):  # noqa: F811
    ids = await _team("ravi", "meena")
    cid = await _open(client)
    m = await _card(client, ai, cid, assignee="Meena")
    card = (await _show(client, m["id"], confirm)).json()["meta"]["card"]
    assert card["state"] == "shown" and card["values"]["assignee_id"] == ids["meena"]
    assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "shown"  # not saved as well
    assert await _count(Ticket) == 0
    m = await _card(
        client, ai, cid, severity="Low", correction=True
    )  # it may be raised from the form already
    assert m["body"] == bot_cards.SHOWN and "card" not in m["meta"]


async def test_show_me_only_where_there_are_steps(client, ai):  # noqa: F811
    await team()
    cid = await _open(client, "amy")
    ai.say = tool("ask_leave", **LEAVE)
    m = await _say(client, cid, "leave please")
    assert m["meta"]["card"]["guided"] is False
    assert (await _show(client, m["id"])).status_code == 409
    assert (await _decide(client, m["id"])).json()["meta"]["card"]["state"] == "done"  # still usable


async def test_show_me_of_someone_else_too_late_or_not_allowed(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi", "meena")
    cid = await _open(client)
    late, taken = (
        await _card(client, ai, cid),
        await _card(client, ai, cid, title="Lights on floor three broken"),
    )
    async with AsyncSessionLocal() as db:
        old = datetime.now(timezone.utc) - timedelta(minutes=31)
        await db.execute(update(ChatMessage).where(ChatMessage.id == late["id"]).values(created_at=old))
        await db.commit()
    assert (await _show(client, late["id"])).json()["meta"]["card"]["state"] == "expired"
    await _open(client, "meena")
    assert (await _show(client, taken["id"])).status_code == 404
    await _open(client)
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    assert (await _show(client, taken["id"])).json()["meta"]["card"]["state"] == "failed"


async def _raise(client, card_id: int, **change):
    body = {k: v for k, v in TICKET.items() if k not in ("type", "assignee")} | {"kind": "Incident"}
    body |= {"project": await _project(client), "bot_card": card_id} | change
    return await client.post("/api/v1/tickets", json=body, headers=HDR)


async def test_the_form_uses_up_the_card_so_two_tabs_raise_one_ticket(client, ai):  # noqa: F811
    await _team("ravi", "meena")
    cid = await _open(client)
    m = await _card(client, ai, cid)
    assert (
        await _raise(client, m["id"])
    ).status_code == 409  # not opened with Show me: Confirm is still there
    await _show(client, m["id"])
    assert (await _raise(client, m["id"], severity="Huge")).status_code == 422
    await _open(client, "meena")
    assert (await _raise(client, m["id"])).status_code == 404  # someone else's card
    await _open(client)
    got = [(await _raise(client, m["id"])) for _ in range(2)]  # after a refused try it still works, once
    assert [g.status_code for g in got] == [201, 409] and await _count(Ticket) == 1
    label = got[0].json()["label"]
    assert label in got[1].json()["message"]
    card = (await _show(client, m["id"])).json()  # Show me from a tab that didn't hear of it
    assert card["meta"]["card"]["state"] == "done" and label in card["meta"]["card"]["note"]
    assert card["meta"]["link"].endswith(str(got[0].json()["id"]))
    assert (await _raise(client, 999_999)).status_code == 404


async def test_two_forms_sent_at_the_same_moment(client, ai):  # noqa: F811
    await _team("ravi")
    m = await _card(client, ai, await _open(client))
    await _show(client, m["id"])
    got = await asyncio.gather(*(_raise(client, m["id"]) for _ in range(4)))
    assert sorted(g.status_code for g in got) == [201, 409, 409, 409] and await _count(Ticket) == 1
