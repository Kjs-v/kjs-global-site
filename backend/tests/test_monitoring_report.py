"""Employee Monitoring, Reports: everyone's totals for a range, on the page and as Excel."""

import io
from datetime import timedelta

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.audit import AuditLog
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.models.task import Task
from app.services import attendance_service as att
from app.services import monitoring_link_service as link
from app.services import monitoring_report_service as svc
from tests.conftest import login, make_user
from tests.test_monitoring_team import NOON, _person

TODAY = att.today_local()
URL = "/api/v1/monitoring/reports/team"


class FakeMonitoring:
    def __init__(self):
        self.calls, self.status, self.people = [], 200, []

    def __call__(self, r):
        if r.url.path.endswith("/push"):
            return httpx.Response(200, json={})
        self.calls.append(r)
        if self.status == 0:
            raise httpx.ConnectError("down")
        return httpx.Response(
            self.status, json={"people": self.people} if self.status == 200 else {"detail": "x"}
        )


@pytest.fixture
def mon(monkeypatch):
    fake = FakeMonitoring()
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://mon-api:8000")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "mon-key")
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="http://mon-api:8000"),
    )
    yield fake


def _lap(u, days=2):
    return {
        "employee_id": str(u.id),
        "days": days,
        "worked_min": 900,
        "active_min": 700,
        "idle_min": 100,
        "productive_min": 600,
        "neutral_min": 60,
        "unproductive_min": 40,
        "unaccounted_min": 0,
        "lock_count": 3,
        "productive_pct": 85.7,
    }


async def _report(user, start, end):
    async with AsyncSessionLocal() as db:
        out = await svc.report(db, await db.merge(user), start, end, NOON)
    return {**out, "by": {p["name"]: p for p in out["people"]}}


async def test_adds_up_a_range(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    mon.people = [_lap(me)]
    old = att.to_utc(TODAY - timedelta(days=40), "12:00")
    async with AsyncSessionLocal() as db:
        for back, sec in ((1, 8 * 3600), (2, 6 * 3600), (40, 9 * 3600)):
            day = TODAY - timedelta(days=back)
            db.add(
                Attendance(
                    user_id=me.id,
                    day=day,
                    status="present",
                    check_in_at=att.to_utc(day, "09:30"),
                    check_out_at=att.to_utc(day, "18:30"),
                    total_seconds=sec,
                )
            )
        y = att.to_utc(TODAY - timedelta(days=1), "12:00")
        a = Lead(
            source="internal",
            name="A",
            consent=True,
            consent_at=y,
            status="closed",
            assigned_to=me.id,
            resolved_at=y,
        )
        db.add_all(
            [
                a,
                Lead(
                    source="internal",
                    name="B",
                    consent=True,
                    consent_at=old,
                    status="closed",
                    assigned_to=me.id,
                    resolved_at=old,
                ),
            ]
        )
        await db.flush()
        db.add_all(
            [
                LeadNote(lead_id=a.id, user_id=me.id, kind=k, text="x", created_at=y)
                for k in ("call", "call", "email", "note")
            ]
        )
        db.add(Task(title="t", assignee_id=me.id, status="done", completed_at=y))
        await db.commit()
    r = await _report(admin, TODAY - timedelta(days=6), TODAY)
    p = r["by"]["me"]
    assert (p["attendance"]["present"], p["attendance"]["worked_min"]) == (2, 14 * 60)
    assert p["work"] == {"calls": 2, "emails": 1, "tasks_done": 1, "leads_closed": 1}
    assert (p["laptop"]["active_min"], p["laptop"]["locks"], p["laptop"]["productive_pct"]) == (
        350,
        3,
        85.7,
    )  # per laptop day
    assert dict(mon.calls[0].url.params) == {
        "from": (TODAY - timedelta(days=6)).isoformat(),
        "to": TODAY.isoformat(),
    }


async def test_leave_and_absence_are_counted_once_each(mon):
    admin, me = (
        await make_user("admin@kjsindia.com", role="admin"),
        await _person("me@kjsindia.com", joined_on=TODAY - timedelta(days=100)),
    )
    start = TODAY - timedelta(days=14)
    monday = start + timedelta(days=(7 - start.weekday()) % 7)
    async with AsyncSessionLocal() as db:
        db.add(Attendance(user_id=me.id, day=monday, status="leave"))
        await db.commit()
        holidays = await att.holiday_set(db, monday.year, (monday + timedelta(days=1)).year)
    n = (await _report(admin, monday, monday + timedelta(days=1)))["by"]["me"]["attendance"]
    assert (n["present"], n["leave"]) == (0, 1)
    assert n["absent"] == (0 if monday + timedelta(days=1) in holidays else 1)


async def test_someone_still_checked_in_counts_until_now(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await att.check_in(db, await db.merge(me), now=NOON - timedelta(hours=2))
    n = (await _report(admin, TODAY, TODAY))["by"]["me"]["attendance"]
    assert (n["present"], n["worked_min"]) == (1, 120)


@pytest.mark.parametrize("came, expect", [(True, (0.5, 0.5, 0)), (False, (0, 0.5, 0.5))])
async def test_half_a_day_of_leave_is_half_a_day(mon, came, expect):
    admin, me = (
        await make_user("admin@kjsindia.com", role="admin"),
        await _person("me@kjsindia.com", joined_on=TODAY - timedelta(days=100)),
    )
    day = TODAY - timedelta(days=3)
    async with AsyncSessionLocal() as db:
        db.add(
            Attendance(
                user_id=me.id,
                day=day,
                status="half_day",
                check_in_at=att.to_utc(day, "14:00") if came else None,
                check_out_at=att.to_utc(day, "18:00") if came else None,
                total_seconds=4 * 3600 if came else 0,
            )
        )
        await db.commit()
    n = (await _report(admin, day, day))["by"]["me"]["attendance"]
    assert (n["present"], n["leave"], n["absent"]) == expect


async def test_half_a_day_of_leave_counts_also_after_checking_in(mon):
    admin, me = (
        await make_user("admin@kjsindia.com", role="admin"),
        await _person("me@kjsindia.com", joined_on=TODAY - timedelta(days=100)),
    )
    day = TODAY - timedelta(days=3)
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=me.id,
                leave_type="casual",
                start_date=day,
                end_date=day,
                is_half_day=True,
                half_day_session="first_half",
                reason="x",
                status="approved",
            )
        )
        db.add(Attendance(user_id=me.id, day=day, status="half_day"))  # what approving it writes
        await db.commit()
        await att.check_in(db, await db.merge(me), now=att.to_utc(day, "14:00"))
        await att.check_out(db, await db.merge(me), now=att.to_utc(day, "18:00"))
    n = (await _report(admin, day, day))["by"]["me"]["attendance"]
    assert (n["present"], n["leave"], n["absent"], n["worked_min"]) == (0.5, 0.5, 0, 240)


async def test_a_forgotten_check_out_stops_at_the_next_check_in(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    async with AsyncSessionLocal() as db:
        y = TODAY - timedelta(days=1)
        db.add(
            Attendance(
                user_id=me.id,
                day=y,
                status="present",
                check_in_at=NOON - timedelta(hours=15),
                total_seconds=0,
            )
        )
        await db.commit()
        db.add(
            Attendance(
                user_id=me.id,
                day=TODAY,
                status="present",
                check_in_at=NOON - timedelta(hours=1),
                total_seconds=0,
            )
        )
        await db.commit()
    assert (await _report(admin, TODAY - timedelta(days=1), TODAY))["by"]["me"]["attendance"][
        "worked_min"
    ] == 60
    assert (await _report(admin, TODAY - timedelta(days=1), TODAY - timedelta(days=1)))["by"]["me"][
        "attendance"
    ]["worked_min"] == 0


async def test_a_manager_sees_only_their_people_and_allowed_parts(mon):
    boss = await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view"])
    mine, other = (
        await _person("mine@kjsindia.com", reporting_to=boss.id),
        await _person("other@kjsindia.com"),
    )
    mon.people = [_lap(mine), _lap(other)]
    r = await _report(boss, TODAY, TODAY)
    assert (
        list(r["by"]) == ["mine"]
        and r["by"]["mine"]["attendance"] is None
        and r["by"]["mine"]["work"] is None
    )
    assert r["sees"] == {"attendance": False, "work": False}


@pytest.mark.parametrize("status", [0, 500, 404])
async def test_without_the_monitoring_server_ours_still_shows(mon, status):
    admin = await make_user("admin@kjsindia.com", role="admin")
    await _person("me@kjsindia.com")  # needed in the report, but not read here
    mon.status = status
    r = await _report(admin, TODAY, TODAY)
    assert r["link"] == "down" and r["by"]["me"]["laptop"] is None and r["by"]["me"]["work"]["calls"] == 0


@pytest.mark.parametrize("people", [[{"employee_id": "1"}], None, "x"])
async def test_an_answer_that_is_not_ours_never_breaks_it(mon, people):
    admin = await make_user("admin@kjsindia.com", role="admin")
    mon.people = people
    assert (await _report(admin, TODAY, TODAY))["link"] == "down"


async def test_the_range_is_checked(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    await login(client, "admin@kjsindia.com")
    for back_from, back_to in ((0, 1), (92, 0), (0, -1)):
        q = {
            "from": (TODAY - timedelta(days=back_from)).isoformat(),
            "to": (TODAY - timedelta(days=back_to)).isoformat(),
        }
        assert (await client.get(URL, params=q)).status_code == 422
    q = {"from": (TODAY - timedelta(days=91)).isoformat(), "to": TODAY.isoformat()}
    assert (await client.get(URL, params=q)).status_code == 200


async def test_excel(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com", name="=1+1", branch="Sales")
    await _person("two@kjsindia.com", name="Two", branch="Stores")
    mon.people = [_lap(me)]
    q = {"from": TODAY.isoformat(), "to": TODAY.isoformat()}
    await login(client, "admin@kjsindia.com")
    r = await client.get(f"{URL}.xlsx", params=q)
    assert (
        r.status_code == 200
        and "spreadsheetml" in r.headers["content-type"]
        and ".xlsx" in r.headers["content-disposition"]
    )
    ws = load_workbook(io.BytesIO(r.content)).active
    heads = [c.value for c in ws[1]]
    row = next(r for r in ws.iter_rows(min_row=2) if r[0].value == "=1+1")
    assert row[0].data_type == "s"  # text, not a formula
    assert row[heads.index("Active per day (min)")].value == 350
    ws = load_workbook(
        io.BytesIO((await client.get(f"{URL}.xlsx", params={**q, "department": "Stores"})).content)
    ).active
    assert [r[0].value for r in ws.iter_rows(min_row=2)] == ["Two"]
    async with AsyncSessionLocal() as db:
        assert (
            len(
                (
                    await db.scalars(select(AuditLog).where(AuditLog.action == "monitoring.report_exported"))
                ).all()
            )
            == 2
        )
    mon.status = 500
    assert (await client.get(f"{URL}.xlsx", params=q)).status_code == 503  # never a file that misses half


async def test_permissions(client, mon, monkeypatch):
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("me@kjsindia.com", permissions=["leads.view"])
    q = {"from": TODAY.isoformat(), "to": TODAY.isoformat()}
    for path in (URL, f"{URL}.xlsx"):
        client.cookies.clear()
        assert (await client.get(path, params=q)).status_code == 401
        await login(client, "me@kjsindia.com")
        assert (await client.get(path, params=q)).status_code == 403
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    await login(client, "admin@kjsindia.com")
    assert (await client.get(URL, params=q)).status_code == 404
