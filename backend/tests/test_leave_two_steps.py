"""Leave is approved twice: the employee's manager, then HR. Who may, what happens when the manager changes, double
clicks, and that "approved" (on leave) only ever means HR's yes."""

import asyncio
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal, engine
from app.models.attendance import Attendance
from app.models.audit import AuditLog
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.notification import Notification
from app.models.user import User
from app.services import people_service
from app.services.auth_service import set_status
from app.services.leave import approval
from tests.conftest import HDR, login, make_user

A = "/api/v1/attendance"
DAY = date(2026, 11, 10)  # a Tuesday


async def _id(who: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == f"{who}@kjsindia.com"))


async def _reports(who: str, boss: str | None) -> None:
    async with AsyncSessionLocal() as db:
        u = await db.get(User, await _id(who))
        u.reporting_to = await _id(boss) if boss else None
        await db.commit()


@pytest.fixture
async def team(client):
    """amy reports to mia (no permission at all beyond a colleague's); hr has the HR step; zed is nobody to amy."""
    for who, perms in (("amy", []), ("mia", []), ("zed", []), ("hr", ["leave.approve_hr"])):
        await make_user(f"{who}@kjsindia.com", permissions=["leads.view", *perms])
    await make_user("att@kjsindia.com", permissions=["attendance.manage"])
    await _reports("amy", "mia")


async def _ask(client, who="amy", day=DAY, **over) -> int:
    await login(client, f"{who}@kjsindia.com")
    body = {
        "leave_type": "sick",
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
        "reason": "A private illness",
    } | over
    r = await client.post(f"{A}/leaves", json=body, headers=HDR)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _decide(client, who: str, leave: int, step="manager", approve=True, reason="No cover that day"):
    await login(client, f"{who}@kjsindia.com")
    body = {"approve": approve, "step": step} | ({} if approve else {"rejection_reason": reason})
    return await client.post(f"{A}/leaves/approvals/{leave}", json=body, headers=HDR)


async def _waiting(client, who: str) -> list[tuple[int, str, bool]]:
    await login(client, f"{who}@kjsindia.com")
    rows = (await client.get(f"{A}/leaves/approvals")).json()
    return [(r["id"], r["stage"], r["can_decide"]) for r in rows]


async def _rung(leave: int, step: str) -> list[int]:
    """Who has an unread bell for this step."""
    async with AsyncSessionLocal() as db:
        q = select(Notification.user_id).where(
            Notification.kind == "leave.request",
            Notification.link.endswith(f"leave={leave}&step={step}"),
            Notification.read_at.is_(None),
            Notification.team_copy.is_(False),
        )
        return sorted((await db.scalars(q)).all())


async def _steps(leave: int) -> list[tuple[str, str]]:
    async with AsyncSessionLocal() as db:
        q = select(LeaveApproval).where(LeaveApproval.request_id == leave).order_by(LeaveApproval.id)
        return [(a.step, a.decision) for a in await db.scalars(q)]


async def _on_leave_days() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).where(Attendance.source == "leave"))


# ---------- The two steps ----------
async def test_manager_then_hr_and_only_then_is_it_approved(client, team):
    leave = await _ask(client)
    assert await _rung(leave, "manager") == [await _id("mia")]
    assert await _waiting(client, "mia") == [(leave, "manager", True)]
    r = await _decide(client, "mia", leave)
    assert r.status_code == 200 and (r.json()["status"], r.json()["stage"]) == ("pending", "hr")
    assert await _on_leave_days() == 0  # nobody is on leave yet
    assert await _rung(leave, "manager") == [] and await _rung(leave, "hr") == [await _id("hr")]
    assert await _waiting(client, "mia") == [] and await _waiting(client, "hr") == [(leave, "hr", True)]
    r = await _decide(client, "hr", leave, "hr")
    assert r.json()["status"] == "approved" and await _on_leave_days() == 1
    assert await _steps(leave) == [("manager", "approved"), ("hr", "approved")]
    await login(client, "amy@kjsindia.com")
    mine = (await client.get(f"{A}/leaves")).json()[0]
    assert [(s["step"], s["by"]) for s in mine["steps"]] == [("manager", "mia"), ("hr", "hr")]


@pytest.mark.parametrize("step", ["manager", "hr"])
async def test_either_may_reject_and_must_say_why(client, team, step):
    leave = await _ask(client)
    if step == "hr":
        await _decide(client, "mia", leave)
    who = "mia" if step == "manager" else "hr"
    for empty in ("", "  ", "no"):
        r = await _decide(client, who, leave, step, False, empty)
        assert r.status_code == 422 and r.json()["code"] == "reason_needed"
    r = await _decide(client, who, leave, step, False)
    assert (r.json()["status"], r.json()["stage"]) == ("rejected", step)
    assert await _rung(leave, "manager") == await _rung(leave, "hr") == [] and await _on_leave_days() == 0


async def test_the_illness_and_the_reason_never_leave_the_page(client, team):
    leave = await _ask(client)
    await _decide(client, "mia", leave)
    await _decide(client, "hr", leave, "hr", False, "The illness is not proven")
    async with AsyncSessionLocal() as db:
        bells = [(n.title, n.body) for n in await db.scalars(select(Notification))]
        logs = [(x.before, x.after) for x in await db.scalars(select(AuditLog))]
    assert "illness" not in str(bells) and "illness" not in str(logs)


# ---------- Who may ----------
@pytest.mark.parametrize("who", ["zed", "att", "hr", "amy"])
async def test_only_the_manager_does_the_manager_step(client, team, who):
    """Not a stranger, not attendance.manage alone, not HR (they can give the step to someone), not the employee."""
    leave = await _ask(client)
    assert (await _decide(client, who, leave)).status_code == 403
    assert await _steps(leave) == []


@pytest.mark.parametrize("who", ["mia", "zed", "att"])
async def test_only_hr_does_the_hr_step(client, team, who):
    leave = await _ask(client)
    await _decide(client, "mia", leave)
    assert (await _decide(client, who, leave, "hr")).status_code == 403


async def test_nobody_else_sees_the_request(client, team):
    leave = await _ask(client)
    assert (
        await _waiting(client, "zed") == await _waiting(client, "att") == await _waiting(client, "amy") == []
    )
    assert await _waiting(client, "hr") == [
        (leave, "manager", False)
    ]  # HR sees it, to give it to someone else


async def test_a_manager_who_is_also_hr_decides_twice(client, team):
    await _reports("amy", "hr")
    leave = await _ask(client)
    r = await _decide(client, "hr", leave, "manager")
    assert (r.json()["status"], r.json()["stage"]) == ("pending", "hr")
    again = await _decide(client, "hr", leave, "manager")  # the second click of a double click
    assert again.status_code == 409 and again.json()["code"] == "other_step"
    assert (await _decide(client, "hr", leave, "hr")).json()["status"] == "approved"
    assert await _steps(leave) == [("manager", "approved"), ("hr", "approved")]


async def test_hr_cannot_go_first(client, team):
    leave = await _ask(client)
    r = await _decide(client, "hr", leave, "hr")
    assert r.status_code == 409 and r.json()["code"] == "other_step"


async def test_your_own_request_is_someone_elses_except_for_an_admin(client, team):
    leave = await _ask(client, "hr")  # no manager: HR's step, and hr is the only HR
    r = await _decide(client, "hr", leave, "hr")
    assert r.status_code == 403 and r.json()["code"] == "own_request"
    await make_user("admin@kjsindia.com", role="admin")
    await _reports("admin", "mia")
    own = await _ask(client, "admin")
    assert (
        await _decide(client, "admin", own)
    ).status_code == 200  # for now (22 Dec): either step of their own
    assert (await _decide(client, "admin", own, "hr")).json()["status"] == "approved"


async def test_an_old_page_or_button_is_told_to_reload(client, team):
    leave = await _ask(client)
    await login(client, "mia@kjsindia.com")
    r = await client.post(f"{A}/leaves/approvals/{leave}", json={"approve": True}, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "old_page"
    assert await _steps(leave) == []


# ---------- At the same moment ----------
async def test_two_clicks_at_once_count_once(client, team):
    leave = await _ask(client)

    async def click():
        async with AsyncSessionLocal() as db:
            mia = await db.get(User, await _id("mia"))
            try:
                await approval.decide_leave(db, mia, leave, True, step="manager")
                return "ok"
            except Exception as e:
                return getattr(e, "code", repr(e))

    assert sorted(await asyncio.gather(click(), click())) == ["ok", "other_step"]
    assert await _steps(leave) == [("manager", "approved")]


async def test_the_same_leave_sent_twice_at_once_is_saved_once(client, team):
    from app.services import leave_service

    async def ask():
        async with AsyncSessionLocal() as db:
            amy = await db.get(User, await _id("amy"))
            try:
                await leave_service.request_leave(db, amy, "casual", DAY, DAY, "Family")
                return "ok"
            except Exception as e:
                return getattr(e, "code", repr(e))

    assert sorted(await asyncio.gather(ask(), ask())) == ["ok", "overlapping_leave"]


# ---------- The manager changes, leaves, or is missing ----------
async def test_no_manager_goes_to_hr_and_says_so(client, team):
    leave = await _ask(client, "zed")
    assert await _steps(leave) == [("manager", "skipped")]
    assert await _rung(leave, "hr") == [await _id("hr")]
    assert (await _decide(client, "hr", leave, "hr")).json()["status"] == "approved"


async def test_a_new_manager_gets_it_and_the_old_one_is_out(client, team):
    leave = await _ask(client)
    await make_user("top@kjsindia.com", role="admin")  # the top of the tree, so mia and zed can be placed
    async with AsyncSessionLocal() as db:
        top = await db.get(User, await _id("top"))
        for who in ("mia", "zed", "amy"):
            (await db.get(User, await _id(who))).branch = "Sales"
        for who in ("mia", "zed"):
            (await db.get(User, await _id(who))).reporting_to = top.id
        await db.commit()
        await people_service.place(db, top, await _id("amy"), manager_id=await _id("zed"))
    assert await _rung(leave, "manager") == [await _id("zed")]
    assert (await _decide(client, "mia", leave)).status_code == 403
    assert (await _decide(client, "zed", leave)).status_code == 200


async def test_a_manager_switched_off_sends_it_to_hr(client, team):
    leave = await _ask(client)
    await make_user("admin@kjsindia.com", role="admin")
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, await _id("admin"))
        await set_status(db, admin, await _id("mia"), "disabled")
    assert await _steps(leave) == [("manager", "skipped")]
    assert await _id("hr") in await _rung(leave, "hr")


async def test_a_manager_who_vanished_unnoticed_never_blocks_it(client, team):
    """Switched off straight in the database: nothing told the request, HR can still decide it."""
    leave = await _ask(client)
    async with AsyncSessionLocal() as db:
        (await db.get(User, await _id("mia"))).status = "disabled"
        await db.commit()
    assert await _waiting(client, "hr") == [(leave, "hr", True)]
    assert (await _decide(client, "hr", leave, "hr")).json()["status"] == "approved"
    assert await _steps(leave) == [("manager", "skipped"), ("hr", "approved")]


# ---------- HR gives the manager step to someone else ----------
async def _give(client, who, leave, to: int, reason="Mia is away"):
    await login(client, f"{who}@kjsindia.com")
    body = {"user_id": to, "reason": reason}
    return await client.post(f"{A}/leaves/approvals/{leave}/reassign", json=body, headers=HDR)


async def test_hr_gives_the_step_to_someone_else(client, team):
    leave = await _ask(client)
    zed = await _id("zed")
    assert (await _give(client, "mia", leave, zed)).status_code == 403
    r = await _give(client, "hr", leave, zed)
    assert r.status_code == 200 and r.json()["waiting_for"] == "zed"
    assert await _rung(leave, "manager") == [zed]
    assert (await _decide(client, "mia", leave)).status_code == 403
    assert (await _decide(client, "zed", leave)).status_code == 200
    assert await _steps(leave) == [("manager", "reassigned"), ("manager", "approved")]


async def test_reassigning_that_makes_no_sense(client, team):
    leave = await _ask(client)
    assert (await _give(client, "hr", leave, await _id("amy"))).json()["code"] == "bad_user"
    assert (await _give(client, "hr", leave, 999999)).json()["code"] == "bad_user"
    assert (await _give(client, "hr", leave, await _id("mia"))).json()["code"] == "same_person"
    assert (await _give(client, "hr", leave, await _id("zed"), "x")).status_code == 422
    await _decide(client, "mia", leave)
    assert (await _give(client, "hr", leave, await _id("zed"))).json()["code"] == "other_step"


async def test_whoever_hr_gave_the_step_cant_do_hrs_step_too(client, team):
    await make_user("hr2@kjsindia.com", permissions=["leads.view", "leave.approve_hr"])
    hr = await _id("hr")
    mine = await _ask(client)  # to themselves
    other = await _ask(client, day=DAY + timedelta(days=1))  # and from a colleague in HR
    for giver, leave in (("hr", mine), ("hr2", other)):
        assert (await _give(client, giver, leave, hr)).status_code == 200
        r = await _decide(client, "hr", leave)
        assert r.status_code == 200 and r.json()["can_decide"] is False
        assert hr not in await _rung(leave, "hr")
        r = await _decide(client, "hr", leave, step="hr")
        assert r.status_code == 403 and r.json()["code"] == "did_first_step"
    listed = (await client.get(f"{A}/leaves/approvals")).json()
    assert listed == []
    assert (await client.get("/api/v1/employee/updates", headers=HDR)).json()["leave_waiting"] == 0
    r = await _decide(client, "hr2", mine, step="hr")
    assert r.status_code == 200 and r.json()["status"] == "approved"


async def test_the_real_manager_and_an_admin_may_do_both(client, team):
    await _reports("zed", "hr")  # HR's own person
    leave = await _ask(client, "zed")
    await _decide(client, "hr", leave)
    assert (await _decide(client, "hr", leave, step="hr")).json()["status"] == "approved"
    await make_user("boss@kjsindia.com", role="admin")
    leave = await _ask(client)
    assert (await _give(client, "hr", leave, await _id("boss"))).status_code == 200
    await _decide(client, "boss", leave)
    assert (await _decide(client, "boss", leave, step="hr")).json()["status"] == "approved"


# ---------- The 30-second check ----------
async def test_the_count_is_what_waits_for_me(client, team, monkeypatch):
    leave = await _ask(client)

    async def count(who):
        await login(client, f"{who}@kjsindia.com")
        r = (await client.get("/api/v1/employee/updates", headers=HDR)).json()
        return r["leave_waiting"], r["approvals"]

    assert await count("mia") == (1, None)  # no approval permission: her own button on Today
    assert await count("hr") == (0, 0)  # still the manager's
    assert await count("zed") == (0, None)
    await _decide(client, "mia", leave)
    assert await count("mia") == (0, None) and await count("hr") == (1, 1)


# ---------- The migration ----------
async def test_requests_waiting_on_release_day_start_at_the_manager(team):
    async with AsyncSessionLocal() as db:
        ids = {}
        for who, status in (("amy", "pending"), ("zed", "pending"), ("att", "approved")):
            r = LeaveRequest(
                user_id=await _id(who),
                leave_type="casual",
                start_date=DAY,
                end_date=DAY + timedelta(days=1),
                reason="x",
                status=status,
            )
            db.add(r)
            await db.flush()
            ids[who] = r.id
        db.add(
            Notification(
                user_id=await _id("att"),
                kind="leave.request",
                title="t",
                link=f"/admin/team-attendance?leave={ids['amy']}",
            )
        )
        await db.commit()
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0075_leave_two_steps.py"
    spec = importlib.util.spec_from_file_location("m0075", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def go(conn):
        mod.op = Operations(MigrationContext.configure(conn))
        mod.start_waiting_requests()

    async with engine.begin() as conn:
        await conn.run_sync(go)
    async with AsyncSessionLocal() as db:
        stages = {
            w: await db.scalar(select(LeaveRequest.stage).where(LeaveRequest.id == i)) for w, i in ids.items()
        }
        old = await db.scalar(select(Notification).where(Notification.link.like("/admin/team-attendance%")))
    assert stages == {"amy": "manager", "zed": "hr", "att": "hr"}
    assert old.read_at is not None and old.email_status == "skipped"
    assert await _steps(ids["zed"]) == [("manager", "skipped")] and await _steps(ids["amy"]) == []
    assert await _rung(ids["amy"], "manager") == [await _id("mia")]
    assert await _rung(ids["zed"], "hr") == [await _id("hr")]


async def test_attendance_switched_off_hides_it_all(client, team, monkeypatch):
    leave = await _ask(client)
    for area in ("ATTENDANCE", "BREAKS", "MEETINGS", "MONITORING", "BATCHES", "PEOPLE", "LEAVE"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "off")
    ini.reload_now()
    try:
        assert (await _decide(client, "mia", leave)).status_code == 404
        r = (await client.get("/api/v1/employee/updates", headers=HDR)).json()
        assert r["leave_waiting"] == 0
    finally:
        monkeypatch.undo()
        ini.reload_now()
