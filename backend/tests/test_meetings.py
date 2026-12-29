"""Meetings (config/meetings.ini): start, end with the minutes (MoM), check-out, approval past the mark, the
monitoring feed (a break of type "meeting"), meetings made from laptop unlocks, and who may see and decide what."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.jobs.runner import should_run
from app.models.meetings import Meeting
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from app.services import meeting_service as ms
from app.services import monitoring_link_service as link
from tests.conftest import HDR, login, make_user
from tests.helpers.breaks_monitoring import DAY, _events, _laptop, _sessions, _valid
from tests.helpers.clock import ist

MOM = "Agreed the price list; Rahul sends the quote on Friday."


async def _user(email="e@kjsindia.com", role="employee", **fields) -> User:
    await make_user(email, role=role)
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email.lower()))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


async def _call(u: User, fn, hhmm: str, *args):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), *args, now=ist(DAY, hhmm))


async def _in(u: User, hhmm="09:30"):
    await _call(u, att.check_in, hhmm)


async def _start(u: User, hhmm: str, kind="office", title="Sales review"):
    return await _call(u, ms.start, hhmm, kind, title)


async def _end(u: User, hhmm: str, mom=MOM):
    return await _call(u, ms.end, hhmm, mom)


async def _meetings(u: User) -> list[Meeting]:
    async with AsyncSessionLocal() as db:
        return list(
            (await db.scalars(select(Meeting).where(Meeting.user_id == u.id).order_by(Meeting.id))).all()
        )


async def _told(kind: str) -> list[tuple[int, str]]:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(Notification).where(Notification.kind == kind).order_by(Notification.id))
        ).all()
        return [(n.user_id, n.title) for n in rows]


async def _code(coro) -> str:
    with pytest.raises(AppError) as e:
        await coro
    return e.value.code


# ---------- Normal use ----------
async def test_a_meeting_pauses_the_laptop_as_a_meeting_and_ending_it_resumes():
    u = await _user()
    await _in(u)
    await _start(u, "11:00", "online", "Call with the Pune dealer")
    await _end(u, "11:40")
    await _call(u, att.check_out, "18:30")
    ev = await _events(u)
    assert [(e.event, e.break_type) for e in ev] == [
        ("punch_in", None),
        ("break_start", "meeting"),
        ("break_end", None),
        ("punch_out", None),
    ]
    assert _valid(ev)
    assert [_laptop(ev, ist(DAY, t)) for t in ("10:00", "11:20", "12:00")] == ["WORKING", "BREAK", "WORKING"]
    [m] = await _meetings(u)
    assert (m.kind, m.title, m.end_source, m.mom) == ("online", "Call with the Pune dealer", "button", MOM)
    assert m.ended_at == ist(DAY, "11:40")


async def test_the_feed_sends_the_meeting_type():
    from app.services.monitoring_link import feed

    u = await _user()
    await _in(u)
    await _start(u, "11:00")
    out = [feed._out(e) for e in await _events(u)]
    assert [o["break_type"] for o in out] == [None, "meeting"]


async def test_ending_needs_the_minutes():
    u = await _user()
    await _in(u)
    await _start(u, "11:00")
    assert await _code(_end(u, "11:30", "ok")) == "mom_too_short"
    assert await _code(_end(u, "11:30", "   " + "x" * 5 + "   ")) == "mom_too_short"
    [m] = await _meetings(u)
    assert m.ended_at is None and m.mom is None
    assert [e.event for e in await _events(u)] == ["punch_in", "break_start"]


async def test_the_minimum_comes_from_the_ini(monkeypatch):
    monkeypatch.setenv("KJS__MEETINGS__MOM_MIN_CHARS", "3")
    ini.reload_now()
    try:
        u = await _user()
        await _in(u)
        await _start(u, "11:00")
        await _end(u, "11:30", "ok!")
        assert (await _meetings(u))[0].mom == "ok!"
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_refused_starts():
    u = await _user()
    assert await _code(_start(u, "09:00")) == "not_checked_in"
    await _in(u)
    assert await _code(_start(u, "11:00", "party", "x")) == "bad_kind"
    assert await _code(_start(u, "11:00", "office", "   ")) == "title_missing"
    await _start(u, "11:00")
    assert await _code(_start(u, "11:10")) == "already_in_meeting"
    assert len(await _meetings(u)) == 1


async def test_a_break_and_a_meeting_never_run_together():
    u = await _user()
    await _in(u)
    await _start(u, "11:00")
    assert await _code(_call(u, br.start, "11:10")) == "in_meeting"
    await _end(u, "11:30")
    await _call(u, br.start, "13:00")
    assert await _code(_start(u, "13:10")) == "on_break"
    ev = await _events(u)
    assert _valid(ev) and [e.event for e in ev] == ["punch_in", "break_start", "break_end", "break_start"]


async def test_a_meeting_does_not_use_the_break_time():
    u = await _user()
    await _in(u)
    await _start(u, "10:00")
    await _end(u, "11:45")  # 105 minutes of meeting; the break limit is 60
    await _call(u, br.start, "13:00")  # still allowed


async def test_check_out_ends_the_meeting_and_the_minutes_wait():
    u = await _user()
    other = await _user("o@kjsindia.com")
    await _in(u)
    await _start(u, "16:00")
    await _call(u, att.check_out, "17:00")
    [m] = await _meetings(u)
    assert (m.ended_at, m.end_source, m.mom) == (ist(DAY, "17:00"), "check_out", None)
    ev = await _events(u)
    assert _valid(ev) and _laptop(ev, ist(DAY, "17:30")) == "OFF_DUTY"
    async with AsyncSessionLocal() as db:
        assert await _code(ms.write_mom(db, await db.merge(other), m.id, MOM)) == "not_found"
    async with AsyncSessionLocal() as db:
        assert await _code(ms.write_mom(db, await db.merge(u), m.id, "short")) == "mom_too_short"
    async with AsyncSessionLocal() as db:
        await ms.write_mom(db, await db.merge(u), m.id, MOM)
    async with AsyncSessionLocal() as db:
        assert await _code(ms.write_mom(db, await db.merge(u), m.id, MOM + " again")) == "mom_written"
    assert (await _meetings(u))[0].mom == MOM


async def test_minutes_of_an_open_meeting_wait_for_its_end():
    u = await _user()
    await _in(u)
    m = await _start(u, "11:00")
    async with AsyncSessionLocal() as db:
        assert await _code(ms.write_mom(db, await db.merge(u), m.id, MOM)) == "still_open"


async def test_a_forgotten_check_out_closes_the_meeting_too():
    u = await _user()
    await _in(u)
    await _start(u, "17:00")
    async with AsyncSessionLocal() as db:
        await link.auto_out(db, now=ist(DAY, "23:00"))
    [m] = await _meetings(u)
    assert m.ended_at is not None and m.end_source == "auto" and m.mom is None
    ev = await _events(u)
    assert _valid(ev) and ev[-1].event == "punch_out"


async def test_the_next_check_in_closes_a_meeting_left_open():
    u = await _user()
    await _in(u)
    await _start(u, "17:00")
    async with AsyncSessionLocal() as db:
        await att.check_in(db, await db.merge(u), now=ist("2026-10-27", "09:30"))
    [m] = await _meetings(u)
    assert m.ended_at is not None and m.end_source == "auto"


# ---------- Approval past approval_after_minutes ----------
async def _ask(hhmm: str) -> dict:
    async with AsyncSessionLocal() as db:
        return await ms.ask_approval(db, now=ist(DAY, hhmm))


async def _decide(actor: User, m: Meeting, decision: str, hhmm: str, comment=None):
    async with AsyncSessionLocal() as db:
        return await ms.decide(db, await db.merge(actor), m.id, decision, comment, now=ist(DAY, hhmm))


async def test_past_two_hours_the_manager_is_asked_once():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    assert await _ask("12:59") == {"asked": 0}
    assert await _ask("13:00") == {"asked": 1}
    assert await _ask("13:05") == {"asked": 0}
    [m] = await _meetings(u)
    assert m.approval == "pending"
    told = await _told("attendance.meeting_approval")
    assert {t[0] for t in told} == {boss.id, u.id}


async def test_a_meeting_that_ended_in_time_is_never_asked():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _end(u, "12:30")
    assert await _ask("13:30") == {"asked": 0}


async def test_approved_the_meeting_goes_on():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    [m] = await _meetings(u)
    await _decide(boss, m, "approved", "13:10")
    await _end(u, "14:00")
    [m] = await _meetings(u)
    assert (m.approval, m.end_source, m.ended_at) == ("approved", "button", ist(DAY, "14:00"))
    assert await _code(_decide(boss, m, "rejected", "14:10")) == "already_decided"


async def test_rejected_the_meeting_ends_at_the_mark_and_tracking_starts_again():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    [m] = await _meetings(u)
    await _decide(boss, m, "rejected", "13:20", "Too long")
    [m] = await _meetings(u)
    assert (m.approval, m.end_source, m.ended_at, m.mom) == ("rejected", "rejected", ist(DAY, "13:00"), None)
    ev = await _events(u)
    assert _valid(ev)
    assert _sessions(ev)[0]["breaks"] == [[ist(DAY, "11:00"), ist(DAY, "13:00")]]
    assert _laptop(ev, ist(DAY, "13:10")) == "WORKING"
    assert (u.id, 'Your meeting "Sales review" was rejected') in await _told("attendance.meeting_decision")


async def test_rejected_after_the_end_only_the_first_two_hours_count():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    await _end(u, "13:30")
    [m] = await _meetings(u)
    await _decide(boss, m, "rejected", "14:00")
    async with AsyncSessionLocal() as db:
        row = await db.get(att.Attendance, m.attendance_id)
        assert (await ms.minutes(db, [row], now=ist(DAY, "15:00")))[row.id] == 120


@pytest.mark.parametrize("who", ["self", "stranger", "colleague"])
async def test_only_the_manager_or_an_admin_decides(who):
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    stranger = await _user("s@kjsindia.com")
    colleague = await _user("c@kjsindia.com", reporting_to=boss.id)
    admin = await _user("admin@kjsindia.com", role="admin")
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    [m] = await _meetings(u)
    actor = {"self": u, "stranger": stranger, "colleague": colleague}[who]
    assert await _code(_decide(actor, m, "approved", "13:10")) == "not_found"
    await _decide(admin, m, "approved", "13:10")


async def test_minutes_left_unwritten_are_reminded_once(monkeypatch):
    u = await _user()
    await _in(u)
    await _start(u, "16:00")
    await _call(u, att.check_out, "17:00")
    async with AsyncSessionLocal() as db:
        assert await ms.remind_mom(db, now=ist(DAY, "17:00") + timedelta(hours=23)) == {"reminded": 0}
    async with AsyncSessionLocal() as db:
        assert await ms.remind_mom(db, now=ist(DAY, "17:00") + timedelta(hours=24)) == {"reminded": 1}
    async with AsyncSessionLocal() as db:
        assert await ms.remind_mom(db, now=ist(DAY, "17:00") + timedelta(hours=25)) == {"reminded": 0}


# ---------- Meetings from laptop unlocks ----------
async def test_an_unlock_approved_as_a_meeting_becomes_one_that_needs_its_minutes(monkeypatch):
    from app.core.config import settings
    from app.services import monitoring_service

    monkeypatch.setenv("KJS__MEETINGS__UNLOCK_REASONS", "meeting, client_visit")  # the real file may be empty
    ini.reload_now()
    u = await _user()
    await _in(u)
    closed, reopened = ist(DAY, "11:00"), ist(DAY, "11:50")
    requests = [
        {
            "id": 1,
            "lock_event_id": 7,
            "employee_id": str(u.id),
            "reason_code": "client_visit",
            "reason_text": "Visit to Sharma Traders",
            "closed_at": closed.isoformat(),
            "reopened_at": reopened.isoformat(),
        },
        {
            "id": 2,
            "lock_event_id": 8,
            "employee_id": str(u.id),
            "reason_code": "power_cut",
            "reason_text": None,
            "closed_at": closed.isoformat(),
            "reopened_at": reopened.isoformat(),
        },
        {
            "id": 3,
            "lock_event_id": 9,
            "employee_id": "not-a-number",
            "reason_code": "meeting",
            "closed_at": closed.isoformat(),
            "reopened_at": reopened.isoformat(),
        },
    ]

    async def fake_call(method, path, **kw):
        assert (method, path, kw["params"]) == (
            "GET",
            "/api/crm/unlock-requests",
            {"status": "approved", "since": "2026-10-19T06:30:00Z"},  # a week before 12:00 IST
        )
        return {"requests": requests}

    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://monitoring")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "k")
    monkeypatch.setattr(monitoring_service, "call", fake_call)
    for _ in range(2):  # a second run makes nothing new
        async with AsyncSessionLocal() as db:
            await ms.from_unlocks(db, now=ist(DAY, "12:00"))
    [m] = await _meetings(u)
    assert (m.kind, m.title, m.started_at, m.ended_at, m.end_source, m.mom, m.lock_event_id) == (
        "outside",
        "Visit to Sharma Traders",
        closed,
        reopened,
        "unlock",
        None,
        7,
    )
    assert [e.event for e in await _events(u)] == ["punch_in"]  # nothing sent: monitoring counts it already
    assert await _told("attendance.meeting_mom") == [(u.id, "Please write the minutes of your meeting")]


async def test_with_no_unlock_reasons_nothing_is_asked(monkeypatch):
    """Meetings switched off: unlock_reasons is empty, so unlocks no longer become meetings."""
    from app.core.config import settings
    from app.services import monitoring_service

    async def fake_call(*a, **k):
        raise AssertionError("not called")

    monkeypatch.setenv("KJS__MEETINGS__UNLOCK_REASONS", "")
    ini.reload_now()
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://monitoring")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "k")
    monkeypatch.setattr(monitoring_service, "call", fake_call)
    async with AsyncSessionLocal() as db:
        assert await ms.from_unlocks(db) == {"made": 0}


async def test_without_the_monitoring_server_nothing_is_asked(monkeypatch):
    from app.services import monitoring_service

    async def fake_call(*a, **k):
        raise AssertionError("not called")

    monkeypatch.setattr(monitoring_service, "call", fake_call)
    async with AsyncSessionLocal() as db:
        assert await ms.from_unlocks(db) == {"made": 0}


async def test_a_break_inside_a_meeting_from_an_unlock_is_not_meeting_time():
    # The laptop was shut 12:30-15:00 for a client visit, with a 13:00-13:30 break logged on the phone: the
    # monitoring server counts 120 meeting minutes (the gap less the break), and so does the CRM.
    from app.models.breaks import Break

    u = await _user()
    await _in(u)
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(att.Attendance).where(att.Attendance.user_id == u.id))
        db.add(
            Break(
                user_id=u.id, attendance_id=row.id, started_at=ist(DAY, "13:00"), ended_at=ist(DAY, "13:30")
            )
        )
        db.add(
            Meeting(
                user_id=u.id,
                attendance_id=row.id,
                kind="outside",
                title="Client visit (laptop was locked)",
                started_at=ist(DAY, "12:30"),
                ended_at=ist(DAY, "15:00"),
                end_source="unlock",
                approval="",
                lock_event_id=7,
            )
        )
        await db.commit()
        assert (await ms.minutes(db, [row], now=ist(DAY, "16:00")))[row.id] == 120
        assert (await br.minutes(db, [row], now=ist(DAY, "16:00")))[row.id] == 30  # breaks are unchanged
    d = ist(DAY, "12:00").date()
    async with AsyncSessionLocal() as db:
        listed = await ms.listing(db, await db.merge(u), d, d)
    assert [m["minutes"] for m in listed["meetings"]] == [120] and listed["total_minutes"] == 120


def test_outside_takes_out_only_the_break_time_inside():
    from app.services.break_time import outside

    t = lambda hhmm: ist(DAY, hhmm)  # noqa: E731
    mins = lambda d: int(d.total_seconds() // 60)  # noqa: E731
    assert mins(outside(t("12:00"), t("14:00"), [])) == 120
    assert mins(outside(t("12:00"), t("14:00"), [(t("12:30"), t("13:00"))])) == 90  # inside
    assert mins(outside(t("12:00"), t("14:00"), [(t("11:00"), t("12:30"))])) == 90  # over the start
    assert mins(outside(t("12:00"), t("14:00"), [(t("13:30"), t("15:00"))])) == 90  # over the end
    assert mins(outside(t("12:00"), t("14:00"), [(t("09:00"), t("10:00")), (t("15:00"), t("16:00"))])) == 120
    assert mins(outside(t("12:00"), t("14:00"), [(t("13:00"), t("13:20")), (t("12:10"), t("12:20"))])) == 90
    assert mins(outside(t("12:00"), t("14:00"), [(t("12:10"), t("12:40")), (t("12:20"), t("12:30"))])) == 90
    assert mins(outside(t("12:00"), t("14:00"), [(t("11:00"), t("15:00"))])) == 0
    assert mins(outside(t("14:00"), t("12:00"), [])) == 0  # ends before it starts


# ---------- Lists: who sees what ----------
async def _list(viewer: User, user_id=None) -> dict:
    async with AsyncSessionLocal() as db:
        d = ist(DAY, "12:00").date()
        return await ms.listing(db, await db.merge(viewer), d, d, user_id)


async def test_people_see_their_own_managers_their_team_admins_everyone():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    other = await _user("o@kjsindia.com")
    admin = await _user("admin@kjsindia.com", role="admin")
    for p in (u, other):
        await _in(p)
        await _start(p, "11:00")
    assert [m["user_id"] for m in (await _list(u))["meetings"]] == [u.id]
    assert [m["user_id"] for m in (await _list(boss))["meetings"]] == [u.id]
    assert {m["user_id"] for m in (await _list(admin))["meetings"]} == {u.id, other.id}
    async with AsyncSessionLocal() as db:
        d = ist(DAY, "12:00").date()
        assert await _code(ms.listing(db, await db.merge(u), d, d, other.id)) == "not_your_team"
        assert await _code(ms.listing(db, await db.merge(u), d, d + timedelta(days=93))) == "bad_range"


async def test_waiting_lists_only_what_this_person_decides():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    assert [m["user_id"] for m in (await _list(boss))["waiting"]] == [u.id]
    assert (await _list(u))["waiting"] == []


# ---------- The API: the allowed user and the forbidden one ----------
async def test_start_and_end_over_the_api(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    assert (await client.post("/api/v1/attendance/check-in", headers=HDR)).status_code == 200
    r = await client.post(
        "/api/v1/attendance/meeting/start", json={"kind": "online", "title": "Dealer call"}, headers=HDR
    )
    assert r.status_code == 200, r.text
    assert r.json()["meeting"]["title"] == "Dealer call"
    r = await client.post("/api/v1/attendance/meeting/end", json={"mom": "too short"}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "mom_too_short"
    r = await client.get("/api/v1/attendance/meetings", params={"start": "2020-01-01", "end": "2020-01-31"})
    assert r.status_code == 200 and r.json()["meetings"] == []


async def test_with_meetings_off_starting_is_refused_but_ending_works(client, monkeypatch):
    monkeypatch.setenv("KJS__MODULES__MEETINGS", "off")
    ini.reload_now()
    try:
        await make_user("e@kjsindia.com")
        await login(client, "e@kjsindia.com")
        await client.post("/api/v1/attendance/check-in", headers=HDR)
        r = await client.post(
            "/api/v1/attendance/meeting/start", json={"kind": "online", "title": "Dealer call"}, headers=HDR
        )
        assert r.status_code == 404 and r.json()["code"] == "module_off"
        r = await client.post("/api/v1/attendance/meeting/end", json={"mom": MOM}, headers=HDR)
        assert (
            r.status_code == 409 and r.json()["code"] == "not_in_meeting"
        )  # reached the service: not refused
    finally:
        monkeypatch.undo()
        ini.reload_now()


@pytest.mark.parametrize("state, runs", [("on", True), ("admin", True), ("off", False)])
def test_with_meetings_off_nobody_is_asked_or_reminded(monkeypatch, state, runs):
    """The Meetings page is hidden then: a manager can't decide there and nobody can write minutes there."""
    monkeypatch.setenv("KJS__MODULES__MEETINGS", state)
    ini.reload_now()
    try:
        assert should_run("meeting_approval", working=True) is runs
        assert should_run("meeting_mom_reminders", working=True) is runs
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_stranger_can_not_decide_over_the_api(client):
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _in(u)
    await _start(u, "11:00")
    await _ask("13:00")
    [m] = await _meetings(u)
    await make_user("s@kjsindia.com")
    await login(client, "s@kjsindia.com")
    r = await client.post(
        f"/api/v1/attendance/meetings/{m.id}/decision", json={"decision": "approved"}, headers=HDR
    )
    assert r.status_code == 404
    r = await client.post(
        f"/api/v1/attendance/meetings/{m.id}/decision", json={"decision": "maybe"}, headers=HDR
    )
    assert r.status_code == 422
    await login(client, "boss@kjsindia.com")
    r = await client.post(
        f"/api/v1/attendance/meetings/{m.id}/decision", json={"decision": "approved"}, headers=HDR
    )
    assert r.status_code == 200 and r.json()["approval"] == "approved"
