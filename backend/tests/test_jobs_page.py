"""Settings > Background jobs (plan B1): jobs.manage only, switch a job off, Run now, last run saved."""

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.permissions import ADMIN_BASE
from app.jobs import runner
from app.models.audit import AuditLog
from app.models.job_setting import JobSetting
from tests.conftest import HDR, login, make_user, signed_in

CHEAP = "notification_copies_purge"  # quick, touches nothing in an empty test database


@pytest.fixture
def jobs_on(monkeypatch):
    monkeypatch.setenv("KJS__APP__JOBS_ENABLED", "true")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


async def test_without_jobs_manage_everything_is_refused(client):
    await make_user("admin@kjsindia.com", role="admin")  # admins don't get it by themselves
    await make_user("e@kjsindia.com")
    assert "jobs.manage" not in ADMIN_BASE
    for who in ("admin@kjsindia.com", "e@kjsindia.com"):
        await login(client, who)
        assert (await client.get("/api/v1/admin/jobs")).status_code == 403
        r = await client.put(f"/api/v1/admin/jobs/{CHEAP}", json={"enabled": False}, headers=HDR)
        assert r.status_code == 403
        assert (await client.post(f"/api/v1/admin/jobs/{CHEAP}/run", headers=HDR)).status_code == 403


async def test_lists_every_job(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    body = (await client.get("/api/v1/admin/jobs")).json()
    assert {j["name"] for j in body["jobs"]} == set(runner.JOBS)
    assert all(j["enabled"] for j in body["jobs"])  # no row = on
    auto = next(j for j in body["jobs"] if j["name"] == "auto_assign")
    assert auto["area"] == "batches"


async def test_switch_off_skips_it_in_the_loop_and_is_logged(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"/api/v1/admin/jobs/{CHEAP}", json={"enabled": False}, headers=HDR)
    assert r.status_code == 200 and r.json() == {"name": CHEAP, "enabled": False}
    assert await runner.disabled_jobs() == {CHEAP}
    again = await client.put(f"/api/v1/admin/jobs/{CHEAP}", json={"enabled": True}, headers=HDR)
    assert again.status_code == 200 and await runner.disabled_jobs() == set()
    async with AsyncSessionLocal() as db:
        actions = (await db.scalars(select(AuditLog.action).where(AuditLog.entity_id == CHEAP))).all()
    assert actions.count("job.switched") == 2


async def test_unknown_job_is_404(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    assert (
        await client.put("/api/v1/admin/jobs/nope", json={"enabled": False}, headers=HDR)
    ).status_code == 404
    assert (await client.post("/api/v1/admin/jobs/nope/run", headers=HDR)).status_code == 404


async def test_run_now_refused_while_master_switch_is_off(client, monkeypatch):
    monkeypatch.setenv("KJS__APP__JOBS_ENABLED", "false")
    ini.reload_now()
    try:
        await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
        r = await client.post(f"/api/v1/admin/jobs/{CHEAP}/run", headers=HDR)
        assert r.status_code == 409 and r.json()["code"] == "jobs_off"
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_run_now_refused_when_its_area_is_off(client, jobs_on, monkeypatch):
    monkeypatch.setenv("KJS__MODULES__BATCHES", "off")
    ini.reload_now()
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.post("/api/v1/admin/jobs/auto_assign/run", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "module_off"


async def test_run_now_saves_how_it_went(client, jobs_on):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.post(f"/api/v1/admin/jobs/{CHEAP}/run", headers=HDR)
    assert r.status_code == 202
    job = next(j for j in (await client.get("/api/v1/admin/jobs")).json()["jobs"] if j["name"] == CHEAP)
    assert job["last_status"] == "ok" and job["last_manual"] is True and job["last_result"] == {"deleted": 0}


async def test_a_failing_job_keeps_its_error(client, monkeypatch):
    async def broken(db):
        raise RuntimeError("storage is down")

    monkeypatch.setitem(runner.JOBS, "broken_job", broken)
    assert await runner.run_job("broken_job") is None
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, "broken_job")
    assert row.last_status == "failed" and row.last_error.startswith("RuntimeError")


async def test_a_timeout_inside_the_job_is_a_failure_with_its_own_message(client, monkeypatch):
    async def slow_smtp(db):
        raise TimeoutError("SMTP server did not answer")

    monkeypatch.setitem(runner.JOBS, "smtp_job", slow_smtp)
    await runner.run_job("smtp_job")
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, "smtp_job")
    assert row.last_status == "failed" and row.last_error.startswith("TimeoutError")  # not "timeout"


async def test_saved_error_leaves_out_sql_and_its_values(client, monkeypatch):
    async def leaky(db):
        raise ValueError("duplicate key [SQL: INSERT INTO x] [parameters: {'email': 'client@x.com'}]")

    monkeypatch.setitem(runner.JOBS, "leaky_job", leaky)
    await runner.run_job("leaky_job")
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, "leaky_job")
    assert "client@x.com" not in row.last_error and row.last_error.startswith("ValueError")


async def test_run_now_while_it_is_already_running_says_so(client):
    import zlib

    from sqlalchemy import text

    async with AsyncSessionLocal() as holder:  # the loop's run of it, holding its lock
        await holder.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(CHEAP.encode())})
        assert await runner.run_job(CHEAP, manual=True) is None
        await holder.rollback()
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, CHEAP)
    assert row.last_status == "skipped" and "Already running" in row.last_error


async def test_odd_result_keys_dont_turn_a_good_run_into_a_failure(client, monkeypatch):
    async def odd(db):
        return {(1, 2): 3, "message": "x"}

    monkeypatch.setitem(runner.JOBS, "odd_job", odd)
    assert await runner.run_job("odd_job") is not None
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, "odd_job")
    assert row.last_status == "ok"


async def test_skipped_click_never_hides_a_newer_real_result(client, jobs_on):
    from datetime import datetime, timedelta, timezone

    await runner.run_job(CHEAP)  # the real run saved ok
    await runner._save_skipped(
        CHEAP, datetime.now(timezone.utc) - timedelta(minutes=1)
    )  # click from before it
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, CHEAP)
    assert row.last_status == "ok"


async def test_jobs_manage_never_makes_an_admin_senior_to_other_admins():
    """An admin given jobs.manage (through a role) must not be able to change or disable another admin."""
    from app.core.errors import AppError
    from app.models.user import User
    from app.services import role_service

    holder = User(id=901, email="a1@kjsindia.com", name="a1", role="admin", status="active", permissions=[])
    other = User(id=902, email="a2@kjsindia.com", name="a2", role="admin", status="active", permissions=[])
    holder.role_id, holder.role_permissions = 2, sorted(ADMIN_BASE | {"jobs.manage"})
    other.role_id, other.role_permissions = 3, sorted(ADMIN_BASE)
    with pytest.raises(AppError) as e:
        role_service.check_can_change(holder, other)
    assert e.value.code == "not_below_you"


def test_jobs_manage_doesnt_let_you_give_a_role_equal_to_your_own():
    from app.core.errors import AppError
    from app.models.user import User
    from app.services import role_service

    base = ADMIN_BASE - {"roles.give_equal"}
    holder = User(id=903, email="a3@kjsindia.com", name="a3", role="admin", status="active", permissions=[])
    holder.role_id, holder.role_permissions = 2, sorted(base | {"jobs.manage"})
    with pytest.raises(AppError) as e:
        role_service.check_can_give(holder, sorted(base), role=True)
    assert e.value.code == "equal_role"


async def test_run_now_refused_while_the_job_is_switched_off(client, jobs_on):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    await client.put(f"/api/v1/admin/jobs/{CHEAP}", json={"enabled": False}, headers=HDR)
    r = await client.post(f"/api/v1/admin/jobs/{CHEAP}/run", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "job_off"


def test_someone_without_jobs_manage_cant_change_a_person_who_has_it():
    from app.core.errors import AppError
    from app.models.user import User
    from app.services import role_service

    admin = User(id=904, email="a4@kjsindia.com", name="a4", role="admin", status="active", permissions=[])
    admin.role_id, admin.role_permissions = 2, sorted(ADMIN_BASE)
    emp = User(id=905, email="e5@kjsindia.com", name="e5", role="employee", status="active", permissions=[])
    emp.role_id, emp.role_permissions = 3, ["leads.view", "jobs.manage"]
    with pytest.raises(AppError):
        role_service.check_can_change(admin, emp)  # else they could untick jobs.manage


def test_only_the_super_admin_gives_jobs_manage_for_now():
    from app.core.errors import AppError
    from app.models.user import User
    from app.services import role_service

    holder = User(id=906, email="a6@kjsindia.com", name="a6", role="admin", status="active", permissions=[])
    holder.role_id, holder.role_permissions = 2, sorted(ADMIN_BASE | {"jobs.manage"})
    with pytest.raises(AppError):
        role_service.check_can_give(holder, ["leads.view", "jobs.manage"], extras=True)


def test_a_person_with_jobs_manage_is_changed_by_the_super_admin_only():
    from app.core.errors import AppError
    from app.models.user import User
    from app.services import role_service

    holder = User(id=907, email="a7@kjsindia.com", name="a7", role="admin", status="active", permissions=[])
    holder.role_id, holder.role_permissions = 2, sorted(ADMIN_BASE | {"jobs.manage"})
    emp = User(id=908, email="e8@kjsindia.com", name="e8", role="employee", status="active", permissions=[])
    emp.role_id, emp.role_permissions = 3, ["leads.view", "jobs.manage"]
    with pytest.raises(AppError) as e:
        role_service.check_can_change(holder, emp)  # a save of other ticks could quietly drop jobs.manage
    assert e.value.code == "protected_holder"


async def test_a_second_run_now_while_the_first_is_going_is_refused(client, jobs_on, monkeypatch):
    import asyncio

    from app.services import jobs_service

    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    pending = asyncio.get_running_loop().create_future()
    monkeypatch.setitem(jobs_service._running, CHEAP, pending)  # a click still going
    r = await client.post(f"/api/v1/admin/jobs/{CHEAP}/run", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "already_running"
    pending.cancel()


async def test_a_run_cut_short_is_saved_as_cancelled(client, monkeypatch):
    import asyncio

    async def cut(db):
        raise asyncio.CancelledError()

    monkeypatch.setitem(runner.JOBS, "cut_job", cut)
    with pytest.raises(asyncio.CancelledError):
        await runner.run_job("cut_job")
    async with AsyncSessionLocal() as db:
        row = await db.get(JobSetting, "cut_job")
    assert row.last_status == "cancelled"
