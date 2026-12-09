"""People, step 3: what the Employees window shows (GET /api/v1/people): who is in the trees, who waits, today's
state, birthdays (month-day only), and who may see what."""

from datetime import date, datetime, time, timezone

import pytest

from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.calendar import Holiday
from app.models.shift import Shift
from app.models.user import User
from app.services import people_service as svc
from tests.conftest import HDR, login
from tests.test_people_manage import ADMIN, POOJA, emp, team

URL = "/api/v1/people"
# Monday 7 Dec 2026; 05:00 UTC = 10:30 IST (after the 09:30 default shift start), 03:00 UTC = 08:30 IST (before)
MON = date(2026, 12, 7)
AFTER, BEFORE = (
    datetime(2026, 12, 7, 5, 0, tzinfo=timezone.utc),
    datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc),
)


async def seen_by(email: str, now: datetime = AFTER) -> dict:
    async with AsyncSessionLocal() as db:
        viewer = (await db.execute(User.__table__.select().where(User.email == email))).first()
        return await svc.overview(db, await db.get(User, viewer.id), now=now)


def by_id(answer: dict, key: str = "people") -> dict:
    return {p["id"]: p for p in answer[key]}


async def edit(uid: int, **values):
    async with AsyncSessionLocal() as db:
        u = await db.get(User, uid)
        for k, v in values.items():
            setattr(u, k, v)
        await db.commit()


async def add(*rows):
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


# ---------- Who may see it ----------


async def test_people_view_sees_it_and_others_do_not(client):
    ids = await team()
    viewer = await emp("viewer@kjsindia.com", extras=["people.view"])
    await login(client, "viewer@kjsindia.com")
    r = await client.get(URL)
    assert r.status_code == 200, r.text
    assert r.json()["can_manage"] is False and viewer and ids
    await emp("nobody@kjsindia.com")
    await login(client, "nobody@kjsindia.com")
    r = await client.get(URL)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "people.view"


async def test_the_switch_off_hides_it(client, monkeypatch):
    from app.core.config import ini

    await team()
    monkeypatch.setenv("KJS__MODULES__PEOPLE", "off")
    ini.reload_now()
    await login(client, ADMIN)
    r = await client.get(URL)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


async def test_a_viewer_gets_no_manage_lists_and_no_ticks(client):
    ids = await team()
    await emp("viewer@kjsindia.com", extras=["people.view"])
    a = await seen_by("viewer@kjsindia.com")
    assert a["waiting"] == [] and a["removed"] == []
    assert all("can_open" not in p and "access_locked" not in p for p in a["people"])
    assert a["can_remove"] is False and a["can_restore"] is False
    assert ids["ravi"] not in by_id(a)  # waiting to be placed: not in the trees


async def test_a_manager_gets_waiting_removed_and_ticks(client):
    ids = await team()
    gone = await emp("gone@kjsindia.com", "Staff", "Sales", ids["sales"], status="disabled")
    a = await seen_by(POOJA)  # people.manage
    assert a["can_manage"] is True
    assert [p["id"] for p in a["waiting"]] == [ids["ravi"]]
    assert gone in by_id(a, "removed")
    assert by_id(a)[ids["pm"]]["can_open"] is True and by_id(a)[ids["divya"]]["can_open"] is False


async def test_the_screen_is_told_what_the_routes_will_refuse(client):
    ids = await team()
    pm = await seen_by(POOJA)  # people.manage only: remove needs staff.approve too, restore is admin-only
    assert pm["can_remove"] is False and pm["can_restore"] is False
    admin = await seen_by(ADMIN)
    assert admin["can_remove"] is True and admin["can_restore"] is True
    hr_role = await emp("hrhead@kjsindia.com", "Admin", "HR", ids["top"])  # the Admin role gives people.view
    a = by_id(await seen_by(ADMIN))
    assert (
        a[hr_role]["access_locked"] == "manage" and a[hr_role]["can_open"] is True
    )  # the Admin role manages
    assert a[ids["pm"]]["access_locked"] == "manage"  # people.manage opens it: the tick can't take it away
    assert (
        a[ids["divya"]]["access_locked"] is None and a[ids["divya"]]["can_open"] is False
    )  # the tick decides


# ---------- Who is in the trees ----------


async def test_the_trees_hold_the_top_and_everyone_who_reaches_it(client):
    ids = await team()
    a = by_id(await seen_by(ADMIN))
    assert set(a) == {ids[k] for k in ("top", "admin", "hr", "hrx", "sales", "divya", "pm")}
    assert a[ids["top"]]["top"] is True and a[ids["top"]]["manager_id"] is None
    assert a[ids["divya"]]["department"] == "Sales" and a[ids["divya"]]["manager_id"] == ids["sales"]


async def test_under_a_switched_off_manager_they_wait_and_so_does_everyone_below(client):
    ids = await team()
    kid = await emp("kid@kjsindia.com", "Staff", "Sales", ids["divya"])
    await edit(ids["sales"], status="disabled")  # as Manage employees does: nobody moved
    a = await seen_by(POOJA)
    assert not {ids["divya"], kid} & set(by_id(a))
    assert {ids["divya"], kid} <= set(by_id(a, "waiting"))


async def test_a_department_taken_off_the_list_sends_them_to_waiting(client, monkeypatch):
    from app.core.config import ini

    ids = await team()
    monkeypatch.setenv("KJS__PEOPLE__DEPARTMENTS", "HR, Operations")
    ini.reload_now()
    a = await seen_by(POOJA)
    assert {ids["sales"], ids["divya"]} <= set(by_id(a, "waiting"))
    assert ids["hr"] in by_id(a)


async def test_an_old_reporting_loop_never_hangs_and_waits(client):
    ids = await team()
    x = await emp("x@kjsindia.com", "Staff", "Sales")
    y = await emp("y@kjsindia.com", "Staff", "Sales", x)
    await edit(x, reporting_to=y)  # x <-> y, written before the loop check existed
    a = await seen_by(POOJA)
    assert {x, y} <= set(by_id(a, "waiting")) and ids


# ---------- Today ----------


async def test_today_state_and_check_in_time(client):
    ids = await team()
    await add(
        Attendance(
            user_id=ids["divya"],
            day=MON,
            check_in_at=datetime(2026, 12, 7, 3, 42, tzinfo=timezone.utc),
            status="present",
        ),
        Attendance(user_id=ids["hr"], day=MON, status="leave", source="leave"),
        Attendance(user_id=ids["hrx"], day=MON, status="half_day", source="leave"),
    )
    a = by_id(await seen_by(ADMIN))
    assert (a[ids["divya"]]["state"], a[ids["divya"]]["check_in"]) == ("present", "09:12")  # IST
    assert a[ids["hr"]]["state"] == "leave" and a[ids["hrx"]]["state"] == "half_day"
    assert a[ids["sales"]]["state"] == "absent" and a[ids["sales"]]["check_in"] is None


async def test_before_their_shift_starts_nobody_is_absent(client):
    ids = await team()
    assert by_id(await seen_by(ADMIN, BEFORE))[ids["sales"]]["state"] == "not_in_yet"
    async with AsyncSessionLocal() as db:
        s = Shift(name="Late", code="LATE", start_time=time(11, 0), end_time=time(20, 0))
        db.add(s)
        await db.commit()
        late = s.id
    await edit(ids["sales"], shift_id=late)
    assert (
        by_id(await seen_by(ADMIN, AFTER))[ids["sales"]]["state"] == "not_in_yet"
    )  # 10:30, their shift is 11:00


async def test_holidays_and_sundays(client):
    ids = await team()
    await add(Holiday(day=MON, name="Test holiday"))
    assert by_id(await seen_by(ADMIN))[ids["sales"]]["state"] == "holiday"
    sunday = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)
    assert by_id(await seen_by(ADMIN, sunday))[ids["sales"]]["state"] == "off"


# ---------- Birthdays ----------


async def test_birthdays_are_month_day_only_and_within_the_window(client):
    ids = await team()
    await edit(ids["divya"], date_of_birth=date(1996, 12, 10))
    await edit(ids["sales"], date_of_birth=date(1990, 1, 20))  # 44 days away: outside 30
    await edit(ids["hr"], date_of_birth=date(1988, 12, 7))  # today
    a = await seen_by(ADMIN)
    p = by_id(a)
    assert (p[ids["divya"]]["birthday"], p[ids["divya"]]["birthday_in_days"]) == ("12-10", 3)
    assert (p[ids["sales"]]["birthday"], p[ids["sales"]]["birthday_in_days"]) == ("01-20", None)
    assert p[ids["hr"]]["birthday_in_days"] == 0
    assert "1996" not in str(a) and "1988" not in str(a)  # never the year
    assert p[ids["admin"]]["birthday"] is None  # not given


@pytest.mark.parametrize(
    "today,expect",
    [
        (date(2027, 2, 28), 0),  # not a leap year: kept on 28 Feb
        (date(2028, 2, 28), 1),  # a leap year: the real day
        (date(2027, 3, 1), 365),  # just past: next year, a leap year (29 Feb 2028)
    ],
)
def test_29_february(today, expect):
    assert svc.birthday_in_days(date(1996, 2, 29), today) == expect


def test_31_december_to_1_january():
    assert svc.birthday_in_days(date(1990, 1, 1), date(2026, 12, 31)) == 1


async def test_the_window_follows_people_ini(client, monkeypatch):
    from app.core.config import ini

    ids = await team()
    await edit(ids["sales"], date_of_birth=date(1990, 1, 20))
    monkeypatch.setenv("KJS__PEOPLE__BIRTHDAY_DAYS", "60")
    ini.reload_now()
    a = await seen_by(ADMIN)
    assert by_id(a)[ids["sales"]]["birthday_in_days"] == 44 and a["birthday_days"] == 60


# ---------- Review of #211 ----------


async def test_the_window_and_the_manage_tab_agree_on_who_is_placed(client, monkeypatch):
    from app.core.config import ini

    ids = await team()
    monkeypatch.setenv("KJS__PEOPLE__DEPARTMENTS", "HR, Operations, Accounts, IT")  # Sales off: Arjun waits
    ini.reload_now()
    await login(client, ADMIN)
    await edit(ids["divya"], branch="HR")  # Divya (HR) still reports to Arjun (now waiting)
    r = await client.patch(
        f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "HR", "manager_id": ids["divya"]}
    )
    assert r.status_code == 422 and r.json()["code"] == "manager_not_placed", (
        r.text
    )  # Divya is not in the trees
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"department": "IT"})
    assert r.status_code == 200 and r.json()["placed"] is False  # what the window says too
    assert ids["divya"] in by_id(await seen_by(ADMIN), "waiting")


async def test_someone_who_joins_later_is_not_absent(client):
    ids = await team()
    await edit(ids["sales"], joined_on=date(2026, 12, 14))
    assert by_id(await seen_by(ADMIN))[ids["sales"]]["state"] == "not_joined"
