"""The rollback script: after it, every open session ends in a check-in, the only kind the old code can close."""
from datetime import timedelta

import pytest

from app import rollback_breaks
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.services import attendance_service as att
from app.services import break_service as br
from tests.test_breaks_monitoring import DAY, _do, _events, _kinds, _laptop, _user, _valid, ist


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
    u = await _user(email)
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
    u, other = await _after_a_break(), await _user("other@kjsindia.com")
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
    assert await _run() == {"refused": "", "on_break": [], "resent": 0}
    plain, done = await _user(), await _user("done@kjsindia.com")
    await _do(plain, att.check_in, DAY, "09:30")
    await _do(done, att.check_in, DAY, "09:30")
    await _do(done, br.start, DAY, "13:00")
    await _do(done, att.check_out, DAY, "13:30")
    assert (await _run())["resent"] == 0
    assert await _kinds(plain) == ["punch_in"] and (await _kinds(done))[-1] == "punch_out"
