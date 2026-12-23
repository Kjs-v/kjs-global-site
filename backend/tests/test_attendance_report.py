"""Team attendance report: on screen with attendance.manage, as Excel only with attendance.download too, same rows."""

import importlib.util
import io
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal, engine
from app.models.role import Role
from app.models.user import User
from app.services import attendance_service as att
from app.services import monitoring_report_service
from app.services.attendance import export
from tests.conftest import HDR, login, make_user
from tests.helpers.clock import ist
from tests.helpers.monitoring import use_fake_monitoring
from tests.test_monitoring_report import FakeMonitoring

R, X = "/api/v1/attendance/report", "/api/v1/attendance/export"
WEEK = {"start_date": "2026-10-26", "end_date": "2026-11-01"}  # Monday to Sunday


async def _id(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _boss(client, *perms):
    await make_user("boss@kjsindia.com", permissions=list(perms))
    await login(client, "boss@kjsindia.com")


async def _worker(name="amy") -> int:
    """Worked Tuesday 10:00-18:00; everything else is absent or off."""
    await make_user(f"{name}@kjsindia.com")
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == f"{name}@kjsindia.com"))
        u.joined_on = date(2026, 1, 1)
        await db.commit()
        await att.check_in(db, u, now=ist("2026-10-27", "10:00"))
        await att.check_out(db, u, now=ist("2026-10-27", "18:00"))
        return u.id


@pytest.mark.parametrize(
    "perms,see,get",
    [
        (["attendance.manage"], 200, 403),
        (["attendance.manage", "attendance.download"], 200, 200),
        (["attendance.download"], 403, 403),
        ([], 403, 403),
    ],
)
async def test_seeing_and_downloading_are_two_permissions(client, perms, see, get):
    await _boss(client, *perms)
    assert (await client.get(R, params=WEEK, headers=HDR)).status_code == see
    assert (await client.get(X, params=WEEK, headers=HDR)).status_code == get


async def test_not_logged_in(client):
    assert (await client.get(R, params=WEEK)).status_code == 401


@pytest.mark.parametrize("status", [None, "present", "absent", "half_day"])
async def test_the_screen_and_the_excel_say_the_same(client, status):
    amy = await _worker()
    await _boss(client, "attendance.manage", "attendance.download")
    q = {**WEEK, "user_id": amy, **({"status": status} if status else {})}
    seen = (await client.get(R, params=q, headers=HDR)).json()
    book = load_workbook(io.BytesIO((await client.get(X, params=q, headers=HDR)).content))
    detail = [[c.value for c in r] for r in book["Detailed Attendance"].iter_rows(min_row=2)]
    assert [
        (d["day"], d["state"].replace("_", " ").title(), d["check_in"] or "—") for d in seen["detail"]
    ] == [(r[3], r[9], r[6]) for r in detail]
    total = [c.value for c in book["Employee Summary"][2]]
    s = seen["summary"][0]
    assert [s[k] for k in ("present", "leave", "absent", "total_hours", "avg_hours")] == total[3:]
    if status is None:
        assert seen["total"] == 7 and s["present"] == 1 and s["total_hours"] == 8
    if status == "present":
        assert [d["day"] for d in seen["detail"]] == ["2026-10-27"] and s["absent"] == 0
    if status == "half_day":
        assert seen["detail"] == [] and seen["pages"] == 1


async def test_pages_hold_every_row_once_and_a_page_too_far_is_the_last(client, monkeypatch):
    amy = await _worker()
    await _boss(client, "attendance.manage")
    monkeypatch.setenv("KJS__ATTENDANCE__REPORT_PAGE_SIZE", "10")
    ini.reload_now()
    q = {"start_date": "2026-10-01", "end_date": "2026-10-25", "user_id": amy}
    pages = [(await client.get(R, params={**q, "page": n}, headers=HDR)).json() for n in (1, 2, 3, 99)]
    monkeypatch.undo()
    ini.reload_now()
    days = [d["day"] for p in pages[:3] for d in p["detail"]]
    assert len(days) == 25 == len(set(days)) and pages[0]["pages"] == 3
    assert pages[3]["page"] == 3 and pages[3]["detail"] == pages[2]["detail"]
    assert pages[0]["summary"] == pages[2]["summary"]  # totals are of the whole range, not of the page


async def test_bad_filters_get_a_clear_answer(client):
    await _boss(client, "attendance.manage")
    for q, code in [
        ({"start_date": "2026-10-02", "end_date": "2026-10-01"}, "bad_dates"),
        ({"start_date": "2024-01-01", "end_date": "2026-10-01"}, "range_too_large"),
    ]:
        r = await client.get(R, params=q, headers=HDR)
        assert r.status_code == 422 and r.json()["code"] == code
    r = await client.get(R, params={**WEEK, "user_id": 999999}, headers=HDR)
    assert r.status_code == 404
    assert (await client.get(R, params={**WEEK, "page": 0}, headers=HDR)).status_code == 422


async def test_a_name_like_a_formula_stays_text(client):
    amy = await _worker()
    async with AsyncSessionLocal() as db:
        (await db.get(User, amy)).name = "=1+1"
        await db.commit()
    await _boss(client, "attendance.manage", "attendance.download")
    r = await client.get(X, params={**WEEK, "user_id": amy}, headers=HDR)
    cell = load_workbook(io.BytesIO(r.content))["Detailed Attendance"]["B2"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")


async def test_attendance_switched_off(client, monkeypatch):
    await _boss(client, "attendance.manage")
    for area in (
        "ATTENDANCE",
        "BREAKS",
        "MEETINGS",
        "MONITORING",
        "BATCHES",
        "PEOPLE",
        "LEAVE",
    ):  # the others need it
        monkeypatch.setenv(f"KJS__MODULES__{area}", "off")
    ini.reload_now()
    code = (await client.get(R, params=WEEK, headers=HDR)).status_code
    monkeypatch.undo()
    ini.reload_now()
    assert code == 404


@pytest.mark.parametrize("extra,has", [([], False), (["attendance.download"], True)])
async def test_the_monitoring_excel_is_no_way_round(monkeypatch, extra, has):
    use_fake_monitoring(monkeypatch, FakeMonitoring())
    await make_user("lead@kjsindia.com", permissions=["monitoring.view", "attendance.manage", *extra])
    today = att.today_local()
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "lead@kjsindia.com"))
        seen = await monitoring_report_service.report(db, u, today - timedelta(days=1), today)
        assert seen["sees"]["attendance"] is True  # on screen as before
        data = await monitoring_report_service.excel(db, u, today - timedelta(days=1), today, None)
    heads = [c.value for c in load_workbook(io.BytesIO(data)).active[1]]
    assert ("Days present" in heads) is has


def _run(name: str):
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0073_attendance_download.py"
    spec = importlib.util.spec_from_file_location("m0073", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def go(conn):
        mod.op = Operations(MigrationContext.configure(conn))
        getattr(mod, name)()

    return go


async def test_the_migration_gives_it_once_to_whoever_has_attendance_manage():
    ids = {}
    async with AsyncSessionLocal() as db:
        for name, perms in (("Seer", ["attendance.manage", "audit.view"]), ("Other", ["audit.view"])):
            role = Role(name=name, permissions=perms)
            db.add(role)
            await db.flush()
            ids[name] = role.id
        await db.commit()
    for who, role, copy, extras in [
        ("a", "Seer", ["attendance.manage", "audit.view"], []),
        ("b", "Other", ["audit.view"], ["attendance.manage"]),
        ("c", "Other", ["audit.view"], []),
    ]:
        await make_user(f"{who}@kjsindia.com")
        async with AsyncSessionLocal() as db:
            u = await db.scalar(select(User).where(User.email == f"{who}@kjsindia.com"))
            u.role_id, u.role_permissions, u.permissions = ids[role], copy, extras
            await db.commit()

    async def state():
        async with AsyncSessionLocal() as db:
            out = {n: (await db.get(Role, i)).permissions for n, i in ids.items()}
            for who in "abc":
                u = await db.get(User, await _id(f"{who}@kjsindia.com"))
                out[who] = (u.role_permissions, u.permissions)
            return out

    before = await state()
    async with engine.begin() as conn:
        await conn.run_sync(_run("upgrade"))
        await conn.run_sync(_run("upgrade"))  # again: nothing twice
    after = await state()
    got = ["attendance.manage", "audit.view", "attendance.download"]
    assert after["Seer"] == got and after["a"] == (got, [])
    assert after["b"] == (["audit.view"], ["attendance.manage", "attendance.download"])
    assert after["Other"] == ["audit.view"] and after["c"] == (["audit.view"], [])
    async with engine.begin() as conn:
        await conn.run_sync(_run("downgrade"))
    assert await state() == before


def test_a_long_excel_takes_no_longer_per_row(monkeypatch):
    """6,000 rows took 48 s: each row looked through all the rows before it."""
    looked = 0  # how often every cell so far was read
    real = Worksheet.max_row.fget

    def counting(self):
        nonlocal looked
        looked += 1
        return real(self)

    monkeypatch.setattr(Worksheet, "max_row", property(counting))
    ws = Workbook().active
    export.write_sheet(ws, ["Name", "Note"], [["=1+1", n] for n in range(300)], 5)
    assert looked < 10
    assert ws["A301"].value == "=1+1" and ws["A301"].data_type == "s" and ws["B301"].value == 299
