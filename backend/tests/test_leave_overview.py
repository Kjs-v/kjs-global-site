"""HR's view of everyone's leave: balances and the calendar, by permission, without a reason anywhere."""

from datetime import date, timedelta

import pytest

from app.core.config import ini
from tests.conftest import login, make_user
from tests.helpers.leave import MON, ask, both_yes, credit, live_since, send, team, uid

L = "/api/v1/leave"
DAYS = {"start": MON.isoformat(), "end": (MON + timedelta(days=6)).isoformat()}


@pytest.mark.parametrize(
    "perm, code",
    [("leave.approve_hr", 200), ("leave.manage", 200), ("leave.adjust", 200), ("attendance.manage", 403)],
)
async def test_who_may_look(client, perm, code):
    await make_user("x@kjsindia.com", permissions=[perm])
    await login(client, "x@kjsindia.com")
    assert (await client.get(f"{L}/people")).status_code == code
    assert (await client.get(f"{L}/calendar", params=DAYS)).status_code == code


async def test_everyones_balance_is_their_own(client):
    await team()
    await live_since()
    await credit(await uid("amy@kjsindia.com"), 5, "a")
    await credit(await uid("zed@kjsindia.com"), 2, "z")
    await ask(client, days=2)
    await login(client, "hr@kjsindia.com")
    people = {p["name"]: p for p in (await client.get(f"{L}/people")).json()["people"]}
    casual = {n: next(b for b in p["balances"] if b["code"] == "casual") for n, p in people.items()}
    assert [casual[n]["available"] for n in ("amy", "zed", "mia")] == [3, 2, 0]
    assert casual["amy"]["pending"] == 2 and "unpaid" not in {b["code"] for b in people["amy"]["balances"]}


async def test_the_calendar_shows_who_is_away_and_never_why(client):
    await team()
    first = await ask(client)
    await both_yes(client, first)
    await ask(client, MON + timedelta(days=1), who="zed")
    gone = await ask(client, MON + timedelta(days=2))
    await send(client, "amy", f"/{gone}/cancel")
    await login(client, "hr@kjsindia.com")
    r = await client.get(f"{L}/calendar", params=DAYS)
    assert [(x["name"], x["status"]) for x in r.json()] == [("amy", "approved"), ("zed", "pending")]
    assert "illness" not in r.text and "reason" not in r.text
    only = await client.get(f"{L}/calendar", params=DAYS | {"waiting": False})
    assert [x["name"] for x in only.json()] == ["amy"]
    assert (await client.get(f"{L}/calendar", params=DAYS | {"department": "Nowhere"})).json() == []
    assert (await client.get(f"{L}/calendar", params=DAYS | {"leave_type": "sick"})).json() == []
    bad = {"start": date(2027, 1, 1).isoformat(), "end": date(2026, 1, 1).isoformat()}
    assert (await client.get(f"{L}/calendar", params=bad)).status_code == 422


@pytest.mark.parametrize("level, setup", [("off", 0), ("admin", 1), ("on", 1)])
async def test_hr_is_told_when_the_page_works(client, monkeypatch, level, setup):
    await make_user("hr@kjsindia.com", permissions=["leave.manage"])
    monkeypatch.setenv("KJS__MODULES__LEAVE", level)
    ini.reload_now()
    try:
        me = (await login(client, "hr@kjsindia.com")).json()
        assert me["limits"]["leave_setup"] == setup
        assert (await client.get(f"{L}/people")).status_code == (200 if setup else 404)
    finally:
        monkeypatch.undo()
        ini.reload_now()
