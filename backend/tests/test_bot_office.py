"""KJS Bot asks to fix a punch, adds a holiday, and links to the page for the rest. The AI is faked."""

from datetime import date, timedelta

from sqlalchemy import select, update

from app.core.clock import to_utc, today_local
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance, Regularization
from app.models.calendar import Holiday
from app.models.user import User
from tests.conftest import make_user
from tests.helpers.chat import _team
from tests.test_bot_ai import _open, _say, ai, tool  # noqa: F401
from tests.test_bot_cards import _count, _decide

DAY = (today_local() - timedelta(days=1)).isoformat()


async def _do(client, ai, cid, action, /, **values):  # noqa: F811
    ai.say = tool(action, **values)
    return await _say(client, cid, "please")


def _state(r) -> str:
    return r.json()["meta"]["card"]["state"]


async def test_fix_a_punch(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    full = {"day": DAY, "check_in": "09:30", "check_out": "18:15", "reason": "Forgot"}
    for over, says in (
        ({"day": None}, "Which day"),
        ({"day": (today_local() + timedelta(days=1)).isoformat()}, "still to come"),
        ({"check_in": ""}, "When did you check in"),
        ({"check_in": "9.30"}, "like 09:30"),
        ({"check_out": "25:00"}, "like 09:30"),
        ({"check_out": "09:00"}, "after check-in"),
        ({"reason": ""}, "Why"),
        ({"reason": "y" * 501}, "under 500"),
    ):
        m = await _do(client, ai, cid, "fix_punch", **(full | over))
        assert says in m["body"] and "card" not in m["meta"], (over, m["body"])
    m = await _do(client, ai, cid, "fix_punch", **(full | {"check_out": ""}))
    assert "When did you leave" in m["body"] and "card" not in m["meta"]  # none recorded: 0 hours else
    today = {"day": today_local().isoformat(), "check_out": ""}
    assert "Check out: none yet" in (await _do(client, ai, cid, "fix_punch", **(full | today)))["body"]
    m = await _do(client, ai, cid, "fix_punch", **full)
    assert "Check out: 18:15" in m["body"] and await _count(Regularization) == 0
    assert _state(await _decide(client, m["id"])) == "done" and await _count(Regularization) == 1
    m = await _do(client, ai, cid, "fix_punch", **full)  # one waits for this day already
    assert _state(await _decide(client, m["id"])) == "failed" and await _count(Regularization) == 1


async def test_a_real_check_in_is_kept_or_shown_before_it_is_replaced(client, ai):  # noqa: F811
    ids = await _team("ravi")
    day = date.fromisoformat(DAY)
    async with AsyncSessionLocal() as db:
        db.add(Attendance(user_id=ids["ravi"], day=day, check_in_at=to_utc(day, "09:12")))
        await db.commit()
    cid = await _open(client)
    assert "When did you leave" in (await _do(client, ai, cid, "fix_punch", day=DAY, reason="Forgot"))["body"]
    m = await _do(client, ai, cid, "fix_punch", day=DAY, check_out="18:15", reason="Forgot")
    assert "Check in: 09:12" in m["body"] and "recorded" not in m["body"]
    await _decide(client, m["id"])
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Regularization.check_in_at)) == to_utc(day, "09:12")
    m = await _do(client, ai, cid, "fix_punch", day=DAY, check_in="09:30", check_out="18:15", reason="Forgot")
    assert "Check in: 09:30 (recorded: 09:12)" in m["body"]


async def test_a_wrong_check_in_when_both_are_recorded(client, ai):  # noqa: F811
    ids = await _team("ravi")
    day = date.fromisoformat(DAY)
    async with AsyncSessionLocal() as db:
        at = {"check_in_at": to_utc(day, "11:00"), "check_out_at": to_utc(day, "18:15")}
        db.add(Attendance(user_id=ids["ravi"], day=day, **at))
        await db.commit()
    cid = await _open(client)
    m = await _do(client, ai, cid, "fix_punch", day=DAY, reason="Forgot")
    assert "11:00 to 18:15" in m["body"] and "card" not in m["meta"]
    m = await _do(client, ai, cid, "fix_punch", day=DAY, check_in="09:30", reason="Forgot")
    assert "Check in: 09:30 (recorded: 11:00)" in m["body"] and "Check out: 18:15" in m["body"]


async def test_add_a_holiday_needs_the_permission_until_confirm(client, ai):  # noqa: F811
    await _team("ravi")
    await make_user("hana@kjsindia.com", permissions=["calendar.edit"])
    day = date(today_local().year + 1, 8, 15)
    m = await _do(client, ai, await _open(client), "add_holiday", day=day.isoformat(), name="X day")
    assert "card" not in m["meta"] and "add_holiday" not in ai.sent[-1]["tools"]
    cid = await _open(client, "hana")
    assert "called" in (await _do(client, ai, cid, "add_holiday", day=day.isoformat()))["body"]
    assert "Which day" in (await _do(client, ai, cid, "add_holiday", name="Republic Day"))["body"]
    m = await _do(client, ai, cid, "add_holiday", day=day.isoformat(), name="Independence Day")
    assert "whole office" in m["body"]
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.name == "hana").values(permissions=["leads.view"]))
        await db.commit()
    r = await _decide(client, m["id"])
    assert r.status_code == 403 or _state(r) == "failed"
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Holiday).where(Holiday.day == day)) is None
        await db.execute(update(User).where(User.name == "hana").values(permissions=["calendar.edit"]))
        await db.commit()
    m = await _do(client, ai, cid, "add_holiday", day=day.isoformat(), name="Independence Day")
    assert _state(await _decide(client, m["id"])) == "done"
    m = await _do(client, ai, cid, "add_holiday", day=day.isoformat(), name="Again")
    assert "already: Independence Day" in m["body"] and "card" not in m["meta"]


async def test_the_rest_is_a_link_only_to_pages_they_may_open(client, ai):  # noqa: F811
    await _team("ravi")
    await make_user("root@kjsindia.com", role="admin")
    cid = await _open(client)
    m = await _do(client, ai, cid, "open_page", page="Meetings")
    assert "on the Meetings page" in m["body"] and m["meta"]["link"] == "/employee/meetings"
    for page in ("Employees", "Nowhere", "/admin/users"):
        m = await _do(client, ai, cid, "open_page", page=page)
        assert "can't find that page" in m["body"] and "link" not in m["meta"], page
    m = await _do(client, ai, cid, "open_page", page="Chat")
    ai.say.calls.append(("open_page", {"page": "Meetings"}))
    m = await _say(client, cid, "both")
    assert "Chat page" in m["body"] and "Meetings page" in m["body"] and "opens the first one" in m["body"]
    assert m["meta"]["link"] == "/employee/chat"
    m = await _do(client, ai, await _open(client, "root"), "open_page", page="Employees")
    assert m["meta"]["link"] == "/admin/users"
