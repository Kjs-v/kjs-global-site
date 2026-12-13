"""The rollback script: after it, every open session ends in a check-in, the only kind the old code can close."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import rollback_breaks
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.breaks import Break
from app.services import attendance_service as att
from app.services import break_service as br
from tests.conftest import make_user
from tests.helpers.breaks_monitoring import DAY, _do, _events, _kinds, _laptop, _valid
from tests.helpers.clock import ist


@pytest.fixture(autouse=True)
def breaks_off(monkeypatch):
    monkeypatch.setenv("KJS__MODULES__BREAKS", "off")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


async def _run(apply=True, at="15:00"):
    async with AsyncSessionLocal() as db:
        return await rollback_breaks.run(db, apply, now=ist(DAY, at))


async def _after_a_break(email="e@kjsindia.com"):
    u = await make_user(email)
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    return u


async def test_a_session_after_a_break_ends_in_a_check_in_and_stays_tracked():
    u = await _after_a_break()
    assert (await _run())["resent"] == 1
    ev = await _events(u)
    assert await _kinds(u) == ["punch_in", "break_start", "break_end", "punch_out", "punch_in"] and _valid(ev)
    assert ev[-1].at - ev[-2].at == timedelta(seconds=2) and _laptop(ev, ist(DAY, "15:01")) == "WORKING"
    await _do(u, att.check_out, DAY, "18:30")  # the CRM day was never closed: checking out still works
    assert _laptop(await _events(u), ist(DAY, "18:31")) == "OFF_DUTY"


async def test_looking_changes_nothing():
    u = await _after_a_break()
    before = await _kinds(u)
    assert (await _run(apply=False))["resent"] == 1
    assert await _kinds(u) == before


async def test_twice_sends_once():
    u = await _after_a_break()
    await _run()
    once = await _kinds(u)
    assert (await _run(at="15:10"))["resent"] == 0 and await _kinds(u) == once


async def test_someone_on_a_break_refuses_everything():
    u, other = await _after_a_break(), await make_user("other@kjsindia.com")
    await _do(other, att.check_in, DAY, "09:30")
    await _do(other, br.start, DAY, "14:50")
    out = await _run()
    assert out["refused"] and out["on_break"] == ["other"]
    assert (await _kinds(u))[-1] == "break_end" and (await _kinds(other))[-1] == "break_start"
    await _do(other, att.check_out, DAY, "15:05")
    assert (await _run(at="15:10"))["resent"] == 1


async def test_refused_while_breaks_can_still_be_started(monkeypatch):
    u = await _after_a_break()
    monkeypatch.setenv("KJS__MODULES__BREAKS", "on")
    ini.reload_now()
    assert (await _run())["refused"] and (await _kinds(u))[-1] == "break_end"


async def test_nobody_checked_in_and_people_without_breaks_are_left_alone():
    assert await _run() == {"refused": "", "on_break": [], "resent": 0, "closed": 0, "crm_only": 0}
    plain, done = await make_user("e@kjsindia.com"), await make_user("done@kjsindia.com")
    await _do(plain, att.check_in, DAY, "09:30")
    await _do(done, att.check_in, DAY, "09:30")
    await _do(done, br.start, DAY, "13:00")
    await _do(done, att.check_out, DAY, "13:30")
    assert (await _run())["resent"] == 0
    assert await _kinds(plain) == ["punch_in"] and (await _kinds(done))[-1] == "punch_out"


# ---------- Found by the code review ----------
async def test_review_someone_who_left_is_closed_at_the_auto_check_out_time_not_tracked_again():
    u = await _after_a_break()  # 09:30, break, forgot to check out (shift end 18:30 + 60 min)
    out = await _run(at="20:00")
    assert (out["resent"], out["closed"]) == (0, 1)
    ev = await _events(u)
    assert ev[-1].event == "punch_out" and ev[-1].at == ist(DAY, "19:30") and _valid(ev)


async def test_review_a_break_forgotten_days_ago_never_blocks_the_rollback():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    async with AsyncSessionLocal() as db:
        out = await rollback_breaks.run(db, True, now=ist("2026-10-29", "10:00"))
    assert (out["refused"], out["closed"]) == ("", 1)
    assert (await _events(u))[-1].at == ist(DAY, "19:30")
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(Break.ended_at))) == ist(DAY, "19:30")


async def test_review_a_mistake_in_modules_ini_refuses(monkeypatch):
    u = await _after_a_break()
    monkeypatch.setattr(ini, "REFUSED", {"modules": "its last good values"})
    assert (await _run())["refused"] and (await _kinds(u))[-1] == "break_end"


async def test_review_a_refusal_does_not_claim_nobody_is_on_a_break(monkeypatch, capsys):
    monkeypatch.setenv("KJS__MODULES__BREAKS", "on")
    ini.reload_now()
    assert await rollback_breaks.main(True) == 1
    said = capsys.readouterr().out
    assert "NOTHING WAS CHANGED" in said and "nobody" not in said


async def test_review_a_break_open_only_in_the_crm_is_reported():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    async with AsyncSessionLocal() as db:
        await rollback_breaks.svc.auto_out(db, now=ist(DAY, "19:31"))
    await _do(u, br.start, DAY, "19:40")
    out = await _run(at="19:50")
    assert (out["on_break"], out["crm_only"], out["refused"]) == ([], 1, "")


async def test_review_a_look_never_makes_anyone_wait():
    import asyncio

    u = await _after_a_break()
    async with AsyncSessionLocal() as db:
        await rollback_breaks.svc._lock(db, u.id)  # someone is checking out right now
        async with AsyncSessionLocal() as other:
            out = await asyncio.wait_for(rollback_breaks.run(other, False, now=ist(DAY, "15:00")), 5)
        assert out["resent"] == 1
        await db.rollback()


async def test_review2_the_pair_is_dated_right_after_the_last_event():
    """Dated at "now" it would restart the overtime clock, and a later fix for 14:30 would be ignored."""
    u = await _after_a_break()
    await _run(at="18:45")  # in the grace time after shift end
    ev = await _events(u)
    assert [e.at for e in ev[-2:]] == [ist(DAY, "13:45") + timedelta(seconds=s) for s in (1, 3)]
    assert await _laptop_auto_out(u) == ist(DAY, "19:30")


async def _laptop_auto_out(u):
    async with AsyncSessionLocal() as db:
        return await rollback_breaks.svc.planned_out(db, await rollback_breaks.svc.last_event(db, u.id))


async def test_review2_a_disabled_person_on_a_break_never_blocks_it():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    async with AsyncSessionLocal() as db:
        (await db.get(type(u), u.id)).status = "disabled"
        await db.commit()
    out = await _run()
    assert (out["refused"], out["closed"], out["crm_only"]) == ("", 1, 0)
    assert (await _kinds(u))[-1] == "punch_out"


async def test_review2_close_breaks_closes_people_who_cannot_be_reached():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "14:00")
    async with AsyncSessionLocal() as db:
        out = await rollback_breaks.run(db, True, close_breaks=True, now=ist(DAY, "15:00"))
    assert (out["refused"], out["closed"]) == ("", 1)
    await _do(u, att.check_out, DAY, "15:30")  # and they are not stuck
    await _do(u, att.check_in, DAY, "15:31")
    ev = await _events(u)
    assert _valid(ev) and _laptop(ev, ist(DAY, "15:40")) == "WORKING"


async def test_review2_a_look_says_what_would_refuse(monkeypatch, capsys):
    monkeypatch.setenv("KJS__MODULES__BREAKS", "on")
    ini.reload_now()
    assert await rollback_breaks.main(False) == 1
    said = capsys.readouterr().out
    assert "breaks = off" in said and "Add --apply" not in said
