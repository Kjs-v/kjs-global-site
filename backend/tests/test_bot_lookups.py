"""The questions KJS Bot answers through the AI (services/bot_lookups.py). The AI is faked (test_bot_ai.py)."""

from datetime import timedelta

import pytest

from app.core.clock import today_local
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.calendar import Holiday
from app.models.user import User
from app.services import bot_ai, bot_commands, llm
from tests.conftest import HDR, make_user
from tests.helpers.chat import _team
from tests.helpers.leave import ask, credit, live_since, team, uid
from tests.test_bot_ai import FakeAI, _open, _say, ai, tool  # noqa: F401


async def _ticket(client, **over) -> dict:
    body = {
        "title": "Printer is broken", "description": "No paper comes out of the printer on floor two",
        "severity": "High", "kind": "Incident", "project": "",
    }  # fmt: skip
    settings = (await client.get("/api/v1/tickets/settings")).json()
    r = await client.post(
        "/api/v1/tickets", json=body | {"project": settings["projects"][0]["key"]} | over, headers=HDR
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_two_things_in_one_sentence_are_both_answered(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    ai.say = tool("show", what=["my_tickets", "leave_to_approve", "my_tickets"])
    assert (await _say(client, cid, "my tickets and tasks"))[
        "body"
    ] == "No open tickets on you.\n\nNo leave request is waiting for you."
    # Two calls do the same, and one bad name among them doesn't lose the rest
    ai.say = llm.Picked(
        "", [("show", {"what": ["leave_to_approve", "salaries", 7, None]}), ("delete_all", {})], 5
    )
    assert (await _say(client, cid, "again"))["body"] == "No leave request is waiting for you."


@pytest.mark.parametrize(
    "args", [{}, {"what": []}, {"what": "leave_to_approve"}, {"what": None}, {"what": [["leave_to_approve"]]}]
)
async def test_a_show_call_that_makes_no_sense_is_not_understood(client, ai, args):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    ai.say = tool("show", **args)
    assert (await _say(client, cid, "show"))["body"] == bot_ai.NOT_SURE


async def test_holidays_from_today_on(client, ai):  # noqa: F811
    await _team("ravi")
    cid, today = await _open(client), today_local()
    ai.say = tool("show", what=["holidays"])
    async with AsyncSessionLocal() as db:
        db.add_all(
            Holiday(day=today + timedelta(days=d), name=n)
            for d, n in ((-1, "Gone"), (0, "Today"), (9, "Later"))
        )
        await db.commit()
    text = (await _say(client, cid, "next holiday?"))["body"]
    assert "Gone" not in text and text.index("Today") < text.index("Later")


async def test_leave_balance_before_and_after_it_starts(client, ai, monkeypatch):  # noqa: F811
    await team()
    cid = await _open(client, "amy")
    ai.say = tool("show", what=["my_leave_balance"])
    assert "haven't started" in (await _say(client, cid, "leave left?"))["body"]
    await live_since()
    await credit(await uid("amy@kjsindia.com"), 7, "k1")
    assert ": 7 days" in (await _say(client, cid, "leave left?"))["body"]
    monkeypatch.setenv("KJS__MODULES__LEAVE", "off")
    ini.reload_now()
    assert (await _say(client, cid, "leave left?"))["body"] == bot_ai.NOT_SURE


async def test_leave_to_approve_is_the_managers_alone_and_never_says_why(client, ai):  # noqa: F811
    await team()
    await ask(client)
    ai.say = tool("show", what=["leave_to_approve"])
    text = (await _say(client, await _open(client, "mia"), "approvals?"))["body"]
    assert "waiting for you: 1" in text and "amy: " in text and "illness" not in text
    for other in ("amy", "zed"):
        body = (await _say(client, await _open(client, other), "approvals?"))["body"]
        assert body == "No leave request is waiting for you."


async def test_who_is_away_needs_people_view(client, ai):  # noqa: F811
    await make_user("ravi@kjsindia.com")
    await make_user("lead@kjsindia.com", permissions=["leads.view", "people.view"])
    ai.say = tool("show", what=["who_is_away"])
    assert (await _say(client, await _open(client), "who is away?"))["body"] == bot_ai.NOT_SURE
    assert "who_is_away" not in ai.sent[-1]["show"]
    text = (await _say(client, await _open(client, "lead"), "who is away?"))["body"]
    assert "who_is_away" in ai.sent[-1]["show"] and text not in (bot_ai.NOT_SURE, bot_commands.NOT_FOR_YOU)


async def test_ticket_details_and_its_odd_numbers(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    t = await _ticket(client)
    ai.say = tool("ticket_details", numbers=[t["number"]])
    text = (await _say(client, cid, f"status of {t['label']}"))["body"]
    assert (
        text.startswith(f"{t['label']} Printer is broken\nStatus: ")
        and "High" in text
        and "floor two" in text
    )
    ai.say = tool("ticket_details", numbers=[999_999])
    assert "no ticket" in (await _say(client, cid, "ticket 999999"))["body"]
    ai.say = tool("ticket_details", numbers=[t["number"], 999_999, t["number"]])
    both = (await _say(client, cid, "both"))["body"]
    assert both.count("Printer is broken") == 1 and "no ticket" in both
    for bad in (
        {},
        {"numbers": []},
        {"numbers": [0]},
        {"numbers": [10**12]},
        {"numbers": ["abc"]},
        {"numbers": None},
    ):
        ai.say = tool("ticket_details", **bad)
        assert (await _say(client, cid, "ticket ?"))["body"] == bot_ai.NOT_SURE


async def test_a_reported_problem_a_paused_and_a_renamed_ticket(client, ai):  # noqa: F811
    from datetime import datetime, timezone

    from sqlalchemy import update

    from app.models.ticket import Ticket, TicketSettings

    await _team("ravi")
    cid = await _open(client)
    t = await _ticket(client, title="Customer Mehta 98450", description="Call Mehta on 98450 12345 about it")
    ai.say = tool("ticket_details", numbers=[t["number"]])
    assert "Due: " in (await _say(client, cid, "that one"))["body"]
    async with AsyncSessionLocal() as db:
        await db.execute(update(Ticket).values(source="report", sla_paused_at=datetime.now(timezone.utc)))
        row = await db.get(TicketSettings, 1)
        row.data = {**row.data, "terms": {"High": "Urgent"}}
        await db.commit()
    text = (await _say(client, cid, "that one"))["body"]
    assert "Report a problem" in text and "Mehta" not in text and "98450" not in text
    assert "due" not in text.lower() and "Urgent" in text and "High" not in text


async def test_a_half_day_counts_as_away_even_after_punching_in(client, ai):  # noqa: F811
    from datetime import datetime, time, timezone

    from app.models.attendance import Attendance
    from app.models.leave import LeaveRequest

    await make_user("boss@kjsindia.com", role="admin")  # the top of the tree
    await make_user("lead@kjsindia.com", permissions=["leads.view", "people.view"])
    await make_user("amy@kjsindia.com")
    today, amy = today_local(), await uid("amy@kjsindia.com")
    async with AsyncSessionLocal() as db:
        u = await db.get(User, amy)
        u.branch, u.reporting_to = "Sales", await uid("boss@kjsindia.com")
        db.add(Attendance(user_id=amy, day=today, check_in_at=datetime.combine(today, time(4), timezone.utc)))
        db.add(
            LeaveRequest(
                user_id=amy, leave_type="casual", start_date=today, end_date=today, status="approved",
                is_half_day=True, half_day_session="second_half", reason="x",
            )
        )  # fmt: skip
        await db.commit()
    cid = await _open(client, "lead")
    placed = {p["name"] for p in (await client.get("/api/v1/people")).json()["people"]}
    ai.say = tool("show", what=["who_is_away"])
    text = (await _say(client, cid, "who is on a half day?"))["body"]
    assert "amy" in placed and "Half day (1): amy" in text


async def test_a_deleted_ticket_is_gone_for_the_bot_too(client, ai):  # noqa: F811
    from datetime import datetime, timezone

    from sqlalchemy import update

    from app.models.ticket import Ticket

    await _team("ravi")
    cid = await _open(client)
    t = await _ticket(client)
    async with AsyncSessionLocal() as db:
        await db.execute(update(Ticket).values(deleted_at=datetime.now(timezone.utc)))
        await db.commit()
    ai.say = tool("ticket_details", numbers=[t["number"]])
    assert "no ticket" in (await _say(client, cid, "that ticket"))["body"]


async def test_a_lookup_that_breaks_still_gives_an_answer(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)

    async def boom(db, u, now):
        raise RuntimeError("odd")

    monkeypatch.setitem(bot_ai.ACTIONS, "leave_to_approve", bot_ai.Action("x", boom))
    ai.say = tool("show", what=["leave_to_approve"])
    assert (await _say(client, cid, "my tasks"))["body"] == bot_ai.DOWN
    ai.say = tool("show", what=["leave_to_approve", "my_tickets"])  # one that works is still shown
    assert (await _say(client, cid, "both"))["body"] == f"{bot_ai.PART_DOWN}\n\nNo open tickets on you."


async def test_every_action_is_offered_to_someone_who_may_use_all():
    """A new action is reachable: in SHOW when it takes no values, else as its own function."""
    tools = {t["name"]: t for t in bot_ai.tools_for(bot_ai.ACTIONS)}
    listed = tools["show"]["parameters"]["properties"]["what"]["items"]["enum"]
    assert sorted([*listed, *(n for n in tools if n != "show")]) == sorted(bot_ai.ACTIONS)
