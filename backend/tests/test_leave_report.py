"""The leave report: who may see and download it, its numbers, its filters, and never a reason in it."""

import io
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from app.core.config import ini
from tests.conftest import login, make_user
from tests.helpers.leave import MON, ask, both_yes, credit, live_since, send, team, uid

R = "/api/v1/leave/report"
WEEK = {"start": MON.isoformat(), "end": (MON + timedelta(days=5)).isoformat()}


async def _get(client, who="hr", path="", **filters):
    await login(client, f"{who}@kjsindia.com")
    return await client.get(R + path, params=WEEK | filters)


@pytest.mark.parametrize(
    "perms, screen, file",
    [
        (["leave.approve_hr"], 200, 403),
        (["leave.adjust", "attendance.download"], 200, 200),
        (["attendance.manage", "attendance.download"], 403, 403),
        ([], 403, 403),
    ],
)
async def test_who_may_see_and_download(client, perms, screen, file):
    await make_user("x@kjsindia.com", permissions=perms)
    assert (await _get(client, "x")).status_code == screen
    assert (await _get(client, "x", ".xlsx")).status_code == file


async def test_switched_off(client, monkeypatch):
    await make_user("hr@kjsindia.com", permissions=["leave.manage", "attendance.download"])
    monkeypatch.setenv("KJS__MODULES__LEAVE", "off")
    ini.reload_now()
    try:
        assert (await _get(client)).status_code == 404
        assert (await _get(client, path=".xlsx")).status_code == 404
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_days_are_only_those_inside_the_dates(client):
    await team()
    await live_since()
    await credit(await uid("amy@kjsindia.com"), 3, "a")
    leave = await ask(client, days=6)  # Monday to Saturday: 3 from the balance, 3 short
    row = (await _get(client)).json()["requests"][0]
    assert row["days"] == 6 and row["split"] == {"paid": 3, "unpaid": 0, "advance": 0, "short": 3}
    assert (await both_yes(client, leave, unpaid=3, advance=0)).status_code == 200
    two = {"start": (MON + timedelta(days=2)).isoformat(), "end": (MON + timedelta(days=3)).isoformat()}
    row = (await _get(client, **two)).json()["requests"][0]
    assert row["days"] == 2 and row["split"] == {"paid": 1, "unpaid": 1, "advance": 0, "short": 0}


async def test_the_columns_are_the_whole_change(client):
    await team()
    day = await live_since()
    await credit(await uid("amy@kjsindia.com"), 5, "a")
    await both_yes(client, await ask(client, days=2))
    await ask(client, MON + timedelta(days=3))
    got = (await _get(client, start=day.isoformat())).json()["balances"]
    assert len(got) == 1  # nobody else has a ledger
    b = got[0]
    assert (b["given"], b["leave"], b["waiting"], b["balance"]) == (5, -2, -1, 2)
    moves = ("given", "carried", "leave", "waiting", "by_hand", "ended", "encashed")
    assert sum(b[k] for k in moves) == b["balance"]


async def test_filters(client):
    await team()
    await ask(client)
    zed = await ask(client, MON + timedelta(days=1), who="zed", leave_type="sick")
    await send(client, "zed", f"/{zed}/cancel")
    mia, amy = await uid("mia@kjsindia.com"), await uid("amy@kjsindia.com")

    async def names(**filters):
        r = await _get(client, **filters)
        assert r.status_code == 200, r.text
        return [x["name"] for x in r.json()["requests"]]

    assert await names() == ["amy", "zed"]
    assert await names(manager_id=mia) == ["amy"]
    assert await names(user_id=amy) == ["amy"]
    assert await names(leave_type="sick") == ["zed"]
    assert await names(status="cancelled") == ["zed"]
    assert await names(department="Nowhere") == []


async def test_bad_filters(client):
    await team()
    assert (await _get(client, start="2027-01-02", end="2027-01-01")).status_code == 422
    assert (await _get(client, start="2020-01-01")).status_code == 422
    assert (await _get(client, status="maybe")).status_code == 422
    assert (await _get(client, user_id=0)).status_code == 422


async def test_the_file_has_the_same_rows_and_no_reason(client):
    await team()
    await live_since()
    await make_user("boss@kjsindia.com", permissions=["leave.manage", "attendance.download"])
    await credit(await uid("amy@kjsindia.com"), 5, "a")
    await ask(client, days=2)
    screen = await _get(client, "boss")
    assert "illness" not in screen.text and "reason" not in screen.text
    r = await _get(client, "boss", ".xlsx")
    assert r.status_code == 200 and "KJS_Leave_" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    requests, balances = (list(wb[n].values) for n in ("Leave requests", "Balances"))
    assert len(requests) == 2 and len(balances) == 1 + len(screen.json()["balances"])
    assert requests[1][1] == "amy" and requests[1][9:] == (2, 2, 0, 0, 0)
    assert "illness" not in str(requests)
