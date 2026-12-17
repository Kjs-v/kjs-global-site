"""Office TV screen, step 4a: who shows in "Working on now" (Manage dashboard > People), their status and the
ticket they picked up (allowed, forbidden, hidden, defaults, every status, and what is never sent)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.clock import local_day
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance, AttendancePunch
from app.models.audit import AuditLog
from app.models.breaks import Break
from app.models.screen import ScreenPerson
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import screen_data
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person

P = "/api/v1/screen"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "BREAKS"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "on")
    ini.reload_now()
    screen_data.clear_cache()
    yield
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "BREAKS"):
        monkeypatch.delenv(f"KJS__MODULES__{area}", raising=False)
    ini.reload_now()


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _super(client) -> int:
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    return await _id("tech@kjsindia.com")


async def _id(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _staff(name: str, available: bool = True) -> int:
    u = await make_user(f"{name.lower()}@kjsindia.com")
    async with AsyncSessionLocal() as db:
        row = await db.get(User, u.id)
        row.name, row.is_available = name, available
        await db.commit()
    return u.id


async def _check_in(user_id: int, out: bool = False, break_: bool = False) -> None:
    now = _now()
    async with AsyncSessionLocal() as db:
        a = Attendance(user_id=user_id, day=local_day(now), check_in_at=now - timedelta(hours=2))
        db.add(a)
        await db.flush()
        db.add(
            AttendancePunch(
                attendance_id=a.id, user_id=user_id, day=a.day, punch_type="in", punched_at=a.check_in_at
            )
        )
        if out:
            db.add(
                AttendancePunch(
                    attendance_id=a.id, user_id=user_id, day=a.day, punch_type="out", punched_at=now
                )
            )
        if break_:
            db.add(Break(user_id=user_id, attendance_id=a.id, started_at=now - timedelta(minutes=10)))
        await db.commit()


async def _ticket(user_id: int, status: str, title: str = "Fix the label printer") -> None:
    async with AsyncSessionLocal() as db:
        t = Ticket(
            title=title,
            description="x",
            status=status,
            severity="Medium",
            kind="Task",
            project="FACTORY_IT",
            assignee_id=user_id,
        )
        db.add(t)
        await db.flush()
        db.add(TicketAssignee(ticket_id=t.id, user_id=user_id))
        await db.commit()


async def _working(client) -> dict:
    r = await client.get(f"{P}/working")
    assert r.status_code == 200, r.text
    return r.json()


def _by_name(w: dict) -> dict:
    return {p["name"]: p for p in w["people"]}


# ---------- Manage dashboard > People ----------


async def test_only_the_super_admin_lists_and_saves_people(client):
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        assert (await client.get(f"{P}/people")).status_code == 403, who
        assert (await client.put(f"{P}/people", json={"people": []}, headers=HDR)).status_code == 403
        assert (await client.get(f"{P}/working")).status_code == 401  # not the super admin: like no TV


async def test_everyone_starts_shown_and_a_save_is_kept_and_audited(client):
    await _super(client)
    ravi = await _staff("Ravi")
    people = (await client.get(f"{P}/people")).json()["people"]
    assert all(p["show"] and p["show_work"] for p in people)  # new people: shown by default
    body = {"people": [{"user_id": ravi, "show": False, "show_work": False}]}
    r = await client.put(f"{P}/people", json=body, headers=HDR)
    assert r.status_code == 200
    assert {p["id"]: p["show"] for p in r.json()["people"]}[ravi] is False
    async with AsyncSessionLocal() as db:
        log = (await db.scalars(select(AuditLog).where(AuditLog.action == "screen_people.update"))).one()
        assert log.before == {str(ravi): [True, True]} and log.after == {str(ravi): [False, False]}


@pytest.mark.parametrize("bad", ["nobody", "text_id", "one_for_true", "twice"])
async def test_bad_people_changes_are_refused(client, bad):
    me = await _super(client)
    ok = {"user_id": me, "show": True, "show_work": True}
    body = {
        "nobody": [ok | {"user_id": 999999}],
        "text_id": [ok | {"user_id": "12"}],  # strict: text is not a number
        "one_for_true": [ok | {"show": 1}],  # strict: 1 is not true
        "twice": [ok, ok | {"show": False}],
    }[bad]
    assert (await client.put(f"{P}/people", json={"people": body}, headers=HDR)).status_code == 422


async def test_someone_who_left_cannot_be_saved(client):
    await _super(client)
    gone = await _staff("Gone")
    async with AsyncSessionLocal() as db:
        (await db.get(User, gone)).status = "disabled"
        await db.commit()
    body = {"people": [{"user_id": gone, "show": True, "show_work": True}]}
    assert (await client.put(f"{P}/people", json=body, headers=HDR)).status_code == 422


# ---------- Working on now: status ----------


async def test_every_status_and_the_order(client):
    await _super(client)  # the super admin: not checked in, offline
    for name, kw in (("Asha", {}), ("Bina", {"break_": True}), ("Chet", {"out": True})):
        await _check_in(await _staff(name), **kw)
    await _check_in(await _staff("Dev", available=False))
    w = await _working(client)
    names = [p["name"] for p in w["people"]]
    s = _by_name(w)
    assert s["Asha"]["status"] == "available" and s["Asha"]["status_label"] == "Available"
    assert (
        s["Dev"]["status"] == "busy" and s["Bina"]["status"] == "break" and s["Chet"]["status"] == "offline"
    )
    assert (
        names.index("Asha") < names.index("Dev") < names.index("Bina") < names.index("Chet")
    )  # offline last
    assert s["Asha"]["initials"] == "A"


async def test_hidden_people_are_never_sent(client):
    await _super(client)
    ravi = await _staff("Ravi")
    await _check_in(ravi)
    await client.put(
        f"{P}/people", json={"people": [{"user_id": ravi, "show": False, "show_work": True}]}, headers=HDR
    )
    w = await _working(client)
    assert "Ravi" not in _by_name(w) and all(p["id"] != ravi for p in w["people"])


async def test_people_on_a_break_can_be_left_out(client):
    await _super(client)
    await _check_in(await _staff("Bina"), break_=True)
    s = (await client.get(f"{P}/settings")).json()
    s["panel"]["breaks"] = False
    assert (await client.put(f"{P}/settings", json=s, headers=HDR)).status_code == 200
    assert "Bina" not in _by_name(await _working(client))


async def test_the_panel_switched_off_sends_nobody(client):
    await _super(client)
    await _staff("Ravi")
    s = (await client.get(f"{P}/settings")).json()
    s["panel"]["show"] = False
    await client.put(f"{P}/settings", json=s, headers=HDR)
    assert await _working(client) == {"show": False, "people": [], "count": 0}


async def test_the_longest_list_cuts_the_offline_people_first(client, monkeypatch):
    await _super(client)
    monkeypatch.setenv("KJS__SCREEN__PEOPLE_MAX", "5")
    ini.reload_now()
    for i in range(3):
        await _check_in(await _staff(f"In{i}"))
    for i in range(5):
        await _staff(f"Out{i}")
    w = await _working(client)
    assert w["count"] == 5 and [p["status"] for p in w["people"]][:3] == ["available"] * 3


# ---------- Working on now: the picked-up ticket ----------


async def test_only_a_picked_up_ticket_shows(client):
    await _super(client)
    asha, bina, chet = await _staff("Asha"), await _staff("Bina"), await _staff("Chet")
    for u in (asha, bina, chet):
        await _check_in(u)
    await _ticket(asha, "In progress")
    await _ticket(bina, "Open")  # assigned, not picked up
    await _ticket(chet, "Resolved")  # finished
    s = _by_name(await _working(client))
    t = s["Asha"]["ticket"]
    assert (
        t["number"].startswith("KJS-")
        and t["title"] == "Fix the label printer"
        and t["status"] == "In progress"
    )
    assert s["Bina"]["ticket"] is None and s["Chet"]["ticket"] is None


async def test_work_hidden_per_person_and_titles_hidden_for_everyone(client):
    await _super(client)
    asha, bina = await _staff("Asha"), await _staff("Bina")
    for u in (asha, bina):
        await _check_in(u)
        await _ticket(u, "In progress", title="Secret buyer name")
    await client.put(
        f"{P}/people", json={"people": [{"user_id": bina, "show": True, "show_work": False}]}, headers=HDR
    )
    s = _by_name(await _working(client))
    assert s["Bina"]["ticket"] is None and s["Asha"]["ticket"]["title"] == "Secret buyer name"
    st = (await client.get(f"{P}/settings")).json()
    st["panel"]["details"] = False
    await client.put(f"{P}/settings", json=st, headers=HDR)
    r = await client.get(f"{P}/working")
    assert _by_name(r.json())["Asha"]["ticket"]["title"] is None and "Secret buyer" not in r.text


async def test_offline_people_and_tickets_switched_off_show_no_ticket(client, monkeypatch):
    await _super(client)
    asha = await _staff("Asha")
    await _ticket(asha, "In progress")
    assert _by_name(await _working(client))["Asha"]["ticket"] is None  # not checked in
    await _check_in(asha)
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    assert _by_name(await _working(client))["Asha"]["ticket"] is None


# ---------- Review fixes ----------


async def test_a_break_left_open_yesterday_is_not_a_break_today(client):
    await _super(client)
    asha = await _staff("Asha")
    now = _now()
    async with AsyncSessionLocal() as db:
        y = Attendance(
            user_id=asha, day=local_day(now) - timedelta(days=1), check_in_at=now - timedelta(days=1)
        )
        db.add(y)
        await db.flush()
        db.add(
            AttendancePunch(
                attendance_id=y.id, user_id=asha, day=y.day, punch_type="in", punched_at=y.check_in_at
            )
        )
        db.add(
            AttendancePunch(
                attendance_id=y.id,
                user_id=asha,
                day=y.day,
                punch_type="out",
                punched_at=now - timedelta(hours=20),
            )
        )
        db.add(Break(user_id=asha, attendance_id=y.id, started_at=now - timedelta(hours=11)))
        await db.commit()
    await _check_in(asha)  # checked in today, no break today
    assert _by_name(await _working(client))["Asha"]["status"] == "available"
    assert (await client.get(f"{P}/today")).json()["people"]["on_break"] == 0


async def test_the_ticket_being_worked_on_wins_over_one_on_hold(client):
    await _super(client)
    asha = await _staff("Asha")
    await _check_in(asha)
    await _ticket(asha, "In progress", title="The real work")
    await _ticket(asha, "On hold", title="Waiting on a part")  # assigned later, but nobody works on it
    assert _by_name(await _working(client))["Asha"]["ticket"]["title"] == "The real work"


async def test_a_second_save_moves_the_time_it_was_changed(client):
    await _super(client)
    ravi = await _staff("Ravi")
    body = {"people": [{"user_id": ravi, "show": False, "show_work": True}]}
    await client.put(f"{P}/people", json=body, headers=HDR)
    async with AsyncSessionLocal() as db:
        first = (await db.get(ScreenPerson, ravi)).updated_at
        await db.execute(update(ScreenPerson).values(updated_at=first - timedelta(days=4)))
        await db.commit()
    body["people"][0]["show"] = True
    await client.put(f"{P}/people", json=body, headers=HDR)
    async with AsyncSessionLocal() as db:
        assert (await db.get(ScreenPerson, ravi)).updated_at > first - timedelta(minutes=1)
