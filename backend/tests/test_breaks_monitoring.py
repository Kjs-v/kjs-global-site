"""Breaks and the laptop-monitoring feed: a break pauses tracking, and a forgotten check-out leaves nobody tracked
overnight or untracked the next day. _laptop() replays the events with the monitoring server's own rules."""

import asyncio
import random
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.attendance import Regularization
from app.models.breaks import Break
from app.models.monitoring_link import AttendanceEvent
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from app.services import monitoring_link_service as svc
from app.services.attendance import regularization
from app.services.monitoring_link import feed
from tests.conftest import make_user

KEY = "k" * 40
DAY, NEXT = "2026-10-26", "2026-10-27"
SEC = timedelta(seconds=1)


def ist(d: str, hhmm: str) -> datetime:
    return att.to_utc(date.fromisoformat(d), hhmm)


AUTO = ist(DAY, "18:30") + timedelta(minutes=60)  # default shift end + auto_out_grace_minutes


async def _do(u: User, fn, d: str, hhmm: str, plus: int = 0):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(d, hhmm) + timedelta(seconds=plus))


async def _auto_out(now: datetime) -> dict:
    async with AsyncSessionLocal() as db:
        return await svc.auto_out(db, now=now)


async def _events(u: User) -> list[AttendanceEvent]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(AttendanceEvent)
                    .where(AttendanceEvent.user_id == u.id)
                    .order_by(AttendanceEvent.at, AttendanceEvent.id)
                )
            ).all()
        )


async def _kinds(u: User) -> list[str]:
    return [e.event for e in await _events(u)]


async def _breaks(u: User) -> list[tuple]:
    async with AsyncSessionLocal() as db:
        return [
            (b.started_at, b.ended_at, b.end_source)
            for b in (await db.scalars(select(Break).where(Break.user_id == u.id).order_by(Break.id))).all()
        ]


async def _fix(u: User, check_in: str, check_out: str | None):
    async with AsyncSessionLocal() as db:
        if not await db.scalar(select(User.id).where(User.email == "boss@kjsindia.com")):
            await make_user("boss@kjsindia.com", permissions=["attendance.manage"])
        reg = Regularization(
            user_id=u.id,
            day=date.fromisoformat(DAY),
            check_in_at=ist(DAY, check_in),
            check_out_at=ist(DAY, check_out) if check_out else None,
            reason="fix",
            status="pending",
        )
        db.add(reg)
        await db.commit()
        boss = await db.scalar(select(User).where(User.email == "boss@kjsindia.com"))
        await regularization.decide(db, boss, reg.id, True)


def _sessions(events) -> list[dict]:
    """crm_sync.apply_changes of the monitoring server: sessions with their breaks."""
    out: list[dict] = []
    for e in sorted(events, key=lambda x: x.at):
        s = next((x for x in reversed(out) if x["out"] is None and x["in"] <= e.at), None)
        open_br = next((b for b in s["breaks"] if b[1] is None), None) if s else None
        if e.event == "punch_in" and s is None:
            out.append({"in": e.at, "out": None, "breaks": []})
        elif e.event == "punch_out" and s:
            if open_br:
                open_br[1] = e.at
            s["out"] = e.at
        elif e.event == "break_start" and s and not open_br:
            s["breaks"].append([e.at, None])
        elif e.event == "break_end" and open_br:
            open_br[1] = e.at
    return out


def _laptop(events, at: datetime) -> str:
    s = next(
        (x for x in reversed(_sessions(events)) if x["in"] <= at and (x["out"] is None or x["out"] > at)),
        None,
    )
    if s is None:
        return "OFF_DUTY"
    return "BREAK" if any(b[0] <= at and (b[1] is None or b[1] > at) for b in s["breaks"]) else "WORKING"


def _valid(events) -> bool:
    """in -> (break_start -> break_end)* -> out, times always forward, and monitoring ignores none of them."""
    after = {
        None: {"punch_in"},
        "punch_in": {"punch_out", "break_start"},
        "break_start": {"break_end", "punch_out"},
        "break_end": {"break_start", "punch_out"},
        "punch_out": {"punch_in"},
    }
    prev = None
    for e in events:
        if e.event not in after[prev and prev.event] or (prev and e.at <= prev.at):
            return False
        prev = e
    return True


# ---------- Normal use ----------
async def test_a_break_pauses_the_laptop_and_ending_it_resumes():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    await _do(u, att.check_out, DAY, "18:30")
    ev = await _events(u)
    assert [(e.event, e.at) for e in ev] == [
        ("punch_in", ist(DAY, "09:30")),
        ("break_start", ist(DAY, "13:00")),
        ("break_end", ist(DAY, "13:45")),
        ("punch_out", ist(DAY, "18:30")),
    ]
    assert [_laptop(ev, ist(DAY, t)) for t in ("12:00", "13:20", "14:00", "19:00")] == [
        "WORKING",
        "BREAK",
        "WORKING",
        "OFF_DUTY",
    ]


async def test_check_out_during_a_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, att.check_out, DAY, "13:30")
    ev = await _events(u)
    assert _valid(ev) and _laptop(ev, ist(DAY, "14:00")) == "OFF_DUTY"
    assert _sessions(ev)[0]["breaks"] == [[ist(DAY, "13:00"), ist(DAY, "13:30")]]


# ---------- Forgotten check-out (the reason this needs care) ----------
async def test_forgot_check_out_after_a_break_is_not_tracked_overnight():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    assert (await _auto_out(ist(DAY, "20:00")))["closed"] == 1
    ev = await _events(u)
    assert ev[-1].event == "punch_out" and ev[-1].at == AUTO and _valid(ev)
    assert _laptop(ev, ist(DAY, "23:00")) == _laptop(ev, ist(NEXT, "08:00")) == "OFF_DUTY"


async def test_forgot_check_out_during_a_break_ends_the_break_too():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:00")
    assert (await _auto_out(ist(DAY, "20:00")))["closed"] == 1
    assert await _breaks(u) == [(ist(DAY, "18:00"), AUTO, "auto")]
    assert (await _do(u, att.today, DAY, "20:01"))["on_break_since"] is None
    assert (await _auto_out(ist(DAY, "20:05")))["closed"] == 0  # once only


@pytest.mark.parametrize("ended", [True, False])
async def test_next_day_is_tracked_even_when_auto_out_never_ran(ended):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    if ended:
        await _do(u, br.end, DAY, "13:45")
    await _do(u, att.check_in, NEXT, "09:30")  # jobs were off all night
    ev = await _events(u)
    assert _valid(ev) and _laptop(ev, ist(NEXT, "10:00")) == "WORKING"
    assert _laptop(ev, ist(DAY, "23:00")) == "OFF_DUTY"


async def test_auto_out_is_worked_out_from_the_check_in_not_the_break():
    """A break at 18:40 (after shift end) must not turn into "overtime from 18:40"."""
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:40")
    await _do(u, br.end, DAY, "18:50")
    await _auto_out(ist(DAY, "19:31"))
    assert (await _events(u))[-1].at == AUTO


async def test_the_next_check_in_closes_from_the_check_in_not_the_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:40")
    await _do(u, br.end, DAY, "18:50")
    await _do(u, att.check_in, NEXT, "09:30")  # auto-out never ran
    ev = await _events(u)
    assert ev[-2].event == "punch_out" and ev[-2].at == AUTO and _valid(ev)


async def test_a_break_event_after_the_planned_time_keeps_the_order():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "19:20")
    await _do(u, br.end, DAY, "19:29")
    await _do(u, br.start, DAY, "19:40")  # auto-out (19:30) hasn't run yet
    await _auto_out(ist(DAY, "19:41"))
    ev = await _events(u)
    assert ev[-1].event == "punch_out" and ev[-1].at == ist(DAY, "19:40") + SEC and _valid(ev)


async def test_a_break_after_auto_out_is_saved_but_not_sent():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _auto_out(ist(DAY, "19:31"))
    await _do(u, br.start, DAY, "20:00")  # still checked in in the CRM
    await _do(u, br.end, DAY, "20:15")
    await _do(u, att.check_out, DAY, "21:00")
    assert await _kinds(u) == ["punch_in", "punch_out"]
    assert await _breaks(u) == [(ist(DAY, "20:00"), ist(DAY, "20:15"), "button")]


async def test_ending_a_forgotten_break_next_morning_does_not_start_monitoring_again():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, NEXT, "09:00")  # auto-out never ran, not checked in today
    assert _laptop(await _events(u), ist(NEXT, "09:05")) != "WORKING"
    await _do(u, att.check_in, NEXT, "09:30")
    ev = await _events(u)
    assert _valid(ev) and _laptop(ev, ist(NEXT, "10:00")) == "WORKING"


# ---------- Regularization ----------
async def test_a_fix_before_a_sent_break_closes_just_after_it():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "17:00")
    await _fix(u, "09:30", "16:00")  # says they left at 16:00
    ev = await _events(u)
    assert ev[-1].event == "punch_out" and ev[-1].at == ist(DAY, "17:00") + SEC and _valid(ev)
    assert all(b[1] >= b[0] for s in _sessions(ev) for b in s["breaks"])
    assert await _breaks(u) == [(ist(DAY, "17:00"), ist(DAY, "17:00"), "auto")]  # zero minutes, not below


async def test_a_fix_leaves_saved_break_times_alone():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "10:00")
    await _do(u, br.end, DAY, "10:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    await _do(u, att.check_out, DAY, "18:30")
    await _fix(u, "10:15", "13:20")
    assert [(b[0], b[1]) for b in await _breaks(u)] == [
        (ist(DAY, "10:00"), ist(DAY, "10:30")),
        (ist(DAY, "13:00"), ist(DAY, "13:45")),
    ]


async def test_a_fix_of_the_check_in_only_keeps_an_open_break_open():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _fix(u, "09:00", None)
    assert (await _breaks(u))[0][1] is None and _laptop(await _events(u), ist(DAY, "13:10")) == "BREAK"


async def test_a_fix_for_a_day_already_closed_changes_no_events():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    await _auto_out(ist(DAY, "20:00"))
    before = await _kinds(u)
    await _fix(u, "09:30", "18:00")
    assert await _kinds(u) == before


# ---------- The feed ----------
async def test_a_monitoring_server_that_starts_mid_break_learns_it(client, monkeypatch):
    monkeypatch.setattr(settings, "MONITORING_FEED_KEY", KEY)
    u = await make_user("e@kjsindia.com")
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        me = await db.merge(u)
        await att.check_in(db, me, now=now - timedelta(minutes=5))
        await br.start(db, me, now=now - timedelta(minutes=2))
    later = (now + timedelta(hours=1)).isoformat()  # a cursor long past both
    body = (
        await client.get(
            "/api/v1/integrations/monitoring/api/attendance/changes",
            params={"since": later},
            headers={"x-api-key": KEY},
        )
    ).json()
    assert [c["event"] for c in body["changes"]] == ["punch_in", "break_start"]
    assert {c["break_type"] for c in body["changes"]} == {None}
    assert len({c["id"] for c in body["changes"]}) == 2


async def test_the_feed_never_lists_earlier_sessions_or_other_peoples_closed_ones():
    u, other = await make_user("e@kjsindia.com"), await make_user("o@kjsindia.com")
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        for fn, mins, who in (
            (att.check_in, 50, u),
            (att.check_out, 40, u),
            (att.check_in, 30, u),
            (br.start, 20, u),
            (att.check_in, 45, other),
            (att.check_out, 35, other),
        ):
            await fn(db, await db.merge(who), now=now - timedelta(minutes=mins))
        out = await feed.changes(db, now + timedelta(hours=1))
    assert [(c["employee_id"], c["event"]) for c in out["changes"]] == [
        (str(u.id), "punch_in"),
        (str(u.id), "break_start"),
    ]


async def test_a_refused_break_sends_nothing():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    with pytest.raises(AppError):
        await _do(u, br.start, DAY, "13:05")
    with pytest.raises(AppError):
        await _do(u, br.end, DAY, "13:00", plus=1)  # too soon
    assert await _kinds(u) == ["punch_in", "break_start"]


# ---------- At the same moment ----------
@pytest.mark.parametrize("n", range(5))
async def test_auto_out_and_a_click_at_once(n):
    """No deadlock, and whoever wins, the order stays valid and nobody is left tracked."""
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:00")
    click = (br.end, att.check_out)[n % 2]
    res = await asyncio.wait_for(
        asyncio.gather(
            _auto_out(ist(DAY, "20:00")),
            _do(u, click, DAY, "20:00"),
            _auto_out(ist(DAY, "20:00")),
            return_exceptions=True,
        ),
        30,
    )
    assert all(not isinstance(r, Exception) or isinstance(r, AppError) for r in res), res
    await _auto_out(ist(DAY, "20:05"))
    ev = await _events(u)
    assert _valid(ev) and ev[-1].event == "punch_out"
    assert all(b[1] is not None for b in await _breaks(u))


async def test_start_and_end_clicks_in_the_same_second_keep_the_order():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "09:30")  # the same second as the check-in
    await _do(u, att.check_out, DAY, "09:30")
    await _do(u, att.check_in, DAY, "09:30")
    ev = await _events(u)
    assert _valid(ev) and ev[-1].at - ist(DAY, "09:30") <= timedelta(seconds=5)  # monitoring looks 5 s ahead


# ---------- Anything, in any order ----------
@pytest.mark.parametrize("seed", range(12))
async def test_random_days_always_stay_valid(seed):
    rnd, u = random.Random(seed), await make_user("e@kjsindia.com")
    t = ist(DAY, "08:00")
    for _ in range(25):
        t += timedelta(minutes=rnd.choice([0, 1, 7, 40, 200]), seconds=rnd.randint(0, 9))
        fn = rnd.choice([att.check_in, att.check_out, br.start, br.end, br.start, br.end, None])
        if fn is None:
            await _auto_out(t)
            continue
        async with AsyncSessionLocal() as db:
            try:
                await fn(db, await db.merge(u), now=t)
            except AppError:
                pass
        ev = await _events(u)
        assert _valid(ev), [(e.event, e.at) for e in ev]
    await _auto_out(t + timedelta(hours=30))
    ev = await _events(u)
    assert _valid(ev) and (not ev or ev[-1].event == "punch_out")


# ---------- Found by the code review ----------
async def test_review_a_fix_with_a_check_out_later_today_does_not_leave_the_laptop_paused(monkeypatch):
    """The fix closes the CRM day early, but the person is still at work: ending the break must resume tracking."""
    u = await make_user("e@kjsindia.com")
    now = ist(DAY, "14:00")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:45")
    await _do_future_fix(u, "18:30", now, monkeypatch)
    assert (await _do(u, att.today, DAY, "14:10"))["on_break_since"] is not None  # or End is hidden: stuck
    await _do(u, br.end, DAY, "14:15")
    ev = await _events(u)
    assert _laptop(ev, ist(DAY, "14:20")) == "WORKING" and _valid(ev)
    assert (await _breaks(u))[0][:2] == (ist(DAY, "13:45"), ist(DAY, "14:15"))


async def _do_future_fix(u: User, check_out: str, now: datetime, monkeypatch):
    """Approve a fix at `now` (decide() reads the real clock, so it is stubbed for the two services)."""
    real_b, real_m = br.on_regularization, svc.on_regularization
    monkeypatch.setattr(br, "on_regularization", lambda db, row, actor: real_b(db, row, actor, now=now))
    monkeypatch.setattr(
        svc, "on_regularization", lambda db, uid, day, out, reg_id: real_m(db, uid, day, out, reg_id, now=now)
    )
    await _fix(u, "09:30", check_out)


async def test_review_a_mistyped_check_in_never_traps_anyone_on_a_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _fix(u, "19:00", None)  # meant 09:00
    await _do(u, br.end, DAY, "13:20")
    assert (await _breaks(u))[0][1] == ist(DAY, "13:20")


async def test_review_a_wrong_fix_never_destroys_the_real_break_times():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "17:00")
    await _do(u, br.end, DAY, "17:30")
    await _do(u, att.check_out, DAY, "18:30")
    await _fix(u, "09:30", "16:00")  # mistyped
    await _fix(u, "09:30", "18:30")  # corrected
    assert (await _breaks(u))[0][:2] == (ist(DAY, "17:00"), ist(DAY, "17:30"))


async def test_review_a_fix_that_closes_a_break_is_audited():
    from app.models.audit import AuditLog

    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _fix(u, "09:30", "14:00")
    async with AsyncSessionLocal() as db:
        n = (await db.scalars(select(AuditLog).where(AuditLog.action == "attendance.break_end"))).all()
    assert len(n) == 1 and n[0].actor_label.startswith("boss")


async def test_review_a_late_break_is_not_cut_to_one_second_by_auto_out():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "19:30", plus=5)  # working late; auto-out (19:30) runs half a minute later
    await _auto_out(ist(DAY, "19:30") + timedelta(seconds=30))
    await _do(u, br.end, DAY, "19:50")
    assert (await _breaks(u))[0][:2] == (ist(DAY, "19:30") + 5 * SEC, ist(DAY, "19:50"))
    assert (await _kinds(u))[-1] == "punch_out"  # monitoring stays off


async def test_review_a_forgotten_break_is_not_shown_as_running_next_morning():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    assert (await _do(u, att.today, NEXT, "09:00"))["on_break_since"] is None


async def test_review_a_break_before_a_second_check_in_is_not_stretched():
    """Same attendance row, a later check-in: the forgotten break ends at the check-out after it, not at the new one."""
    from app.models.attendance import AttendancePunch

    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "11:00")
    async with AsyncSessionLocal() as db:  # a check-out written without closing the break (old code running)
        b = await db.scalar(select(Break))
        db.add(
            AttendancePunch(
                attendance_id=b.attendance_id,
                user_id=u.id,
                day=date.fromisoformat(DAY),
                punch_type="out",
                punched_at=ist(DAY, "11:30"),
            )
        )
        await db.commit()
    await _do(u, att.check_in, DAY, "16:00")
    assert (await _breaks(u))[0][:2] == (ist(DAY, "11:00"), ist(DAY, "11:30"))


async def test_review_a_second_break_inserted_at_the_same_moment_is_a_409_not_a_500(monkeypatch):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")

    async def none(*a, **k):
        return None

    monkeypatch.setattr(br, "open_break", none)  # as if the other break was saved just after we looked
    assert await _refused_start(u) == "already_on_break"


async def _refused_start(u: User) -> str:
    with pytest.raises(AppError) as e:
        await _do(u, br.start, DAY, "13:30")
    return e.value.code


async def test_review2_ending_a_forgotten_break_late_that_night_does_not_start_tracking():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "23:50")  # jobs were off: auto-out never ran
    ev = await _events(u)
    assert _laptop(ev, ist(DAY, "23:55")) == "OFF_DUTY" and _valid(ev) and ev[-1].at == AUTO


async def test_review2_a_second_fix_never_closes_the_break_without_telling_monitoring(monkeypatch):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:45")
    with monkeypatch.context() as m:
        await _do_future_fix(u, "14:30", ist(DAY, "14:00"), m)
    with monkeypatch.context() as m:
        await _do_future_fix(
            u, None, ist(DAY, "15:00"), m
        )  # check-in only; the 14:30 check-out is now in the past
    assert (await _breaks(u))[0][1] == ist(DAY, "14:30")
    assert _laptop(await _events(u), ist(DAY, "15:01")) == "OFF_DUTY"


async def test_review2_a_mistyped_check_in_does_not_stretch_a_forgotten_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _fix(u, "19:00", None)  # meant 09:00
    await _do(u, att.check_in, NEXT, "09:30")
    assert (await _breaks(u))[0][1] == AUTO
