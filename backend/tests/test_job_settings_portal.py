"""Job settings changed in the portal (plan B2): jobs.manage only, same checks as the ini file, order
default < ini < portal < env, Reset, audit."""

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.services import config_override_service
from tests.conftest import HDR, login, make_user, signed_in

URL = "/api/v1/admin/jobs/auto_assign/settings"


def _row(rows, setting):
    return next(r for r in rows if r["setting"] == setting)


async def test_without_jobs_manage_everything_is_refused(client):
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("e@kjsindia.com")
    for who in ("admin@kjsindia.com", "e@kjsindia.com"):
        await login(client, who)
        assert (await client.get(URL)).status_code == 403
        r = await client.put(f"{URL}/assign.batch_size", json={"value": "15"}, headers=HDR)
        assert r.status_code == 403
        assert (await client.delete(f"{URL}/assign.batch_size", headers=HDR)).status_code == 403
    assert ini.cfg().assign.batch_size != 15 or ini.portal_values() == {}


async def test_lists_the_jobs_settings_with_where_each_comes_from(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    rows = (await client.get(URL)).json()
    assert [r["setting"] for r in rows] == [
        "assign.batch_size",
        "assign.max_batches_per_day",
        "assign.work_start",
        "assign.work_end",
        "assign.take_back_days",
    ]
    assert all(r["source"] in ("ini", "default", "env") for r in rows)
    assert _row(rows, "assign.batch_size")["ge"] == 1


async def test_a_portal_value_applies_now_and_is_logged(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{URL}/assign.batch_size", json={"value": "17"}, headers=HDR)
    assert r.status_code == 200, r.text
    row = _row(r.json(), "assign.batch_size")
    assert row["source"] == "portal" and row["value"] == 17
    assert ini.cfg().assign.batch_size == 17
    async with AsyncSessionLocal() as db:
        log = (await db.scalars(select(AuditLog).where(AuditLog.action == "config.portal_set"))).one()
    assert log.entity_id == "assign.batch_size" and log.after == {"portal_value": "17"}


@pytest.mark.parametrize("bad", ["0", "abc", "-5", "1.5", "  "])
async def test_bad_values_are_refused_like_in_the_ini_file(client, bad):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    before = ini.cfg().assign.batch_size
    r = await client.put(f"{URL}/assign.batch_size", json={"value": bad}, headers=HDR)
    assert r.status_code == 422
    assert ini.cfg().assign.batch_size == before and ini.portal_values() == {}


async def test_a_rule_between_two_keys_is_checked(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(
        "/api/v1/admin/jobs/auto_assign/settings/assign.work_start", json={"value": "23:00"}, headers=HDR
    )
    assert r.status_code == 422 and "work_start must be before work_end" in r.json()["message"]


async def test_only_the_jobs_own_settings(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    for url in (
        f"{URL}/notifications.email_attempts",
        f"{URL}/app.jobs_enabled",
        "/api/v1/admin/jobs/purge_deleted_files/settings/assign.batch_size",
    ):
        assert (await client.put(url, json={"value": "5"}, headers=HDR)).status_code == 404
    assert (await client.get("/api/v1/admin/jobs/nope/settings")).status_code == 404
    assert (await client.put(f"{URL}/assign", json={"value": "5"}, headers=HDR)).status_code == 422  # no key


async def test_env_beats_the_portal_and_cant_be_changed_here(client, monkeypatch):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    monkeypatch.setenv("KJS__ASSIGN__BATCH_SIZE", "40")
    ini.reload_now()
    try:
        r = await client.put(f"{URL}/assign.batch_size", json={"value": "17"}, headers=HDR)
        assert r.status_code == 409 and r.json()["code"] == "set_by_env"
        assert _row((await client.get(URL)).json(), "assign.batch_size")["locked_by_env"] is True
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_reset_brings_back_the_file_value(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    file_value = ini.cfg().assign.max_batches_per_day
    await client.put(f"{URL}/assign.max_batches_per_day", json={"value": str(file_value + 7)}, headers=HDR)
    assert ini.cfg().assign.max_batches_per_day == file_value + 7
    r = await client.delete(f"{URL}/assign.max_batches_per_day", headers=HDR)
    assert r.status_code == 200 and _row(r.json(), "assign.max_batches_per_day")["source"] != "portal"
    assert ini.cfg().assign.max_batches_per_day == file_value
    async with AsyncSessionLocal() as db:
        actions = (await db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "config"))).all()
    assert sorted(actions) == ["config.portal_reset", "config.portal_set"]


async def test_a_stray_row_for_a_key_not_allowed_is_ignored(client):
    from app.models.config_override import ConfigOverride

    async with AsyncSessionLocal() as db:
        db.add(ConfigOverride(section="app", key="jobs_enabled", value="true"))
        await db.commit()
        await config_override_service.load(db)
    assert ini.portal_values() == {}


async def test_a_portal_value_later_broken_by_the_file_falls_back_safely():
    """The portal says work_end 12:00; if the file's work_start became 13:00, the section keeps working values."""
    ini.set_portal_values({"assign": {"work_end": "12:00", "work_start": "13:00"}})  # an impossible pair
    c = ini.cfg().assign
    assert c.work_start < c.work_end  # never an impossible pair in use


def test_env_always_beats_a_portal_value_even_when_they_clash(monkeypatch):
    monkeypatch.setenv("KJS__ASSIGN__WORK_START", "13:00")
    try:
        ini.set_portal_values({"assign": {"work_end": "12:00"}})  # clashes with the env's work_start
        c = ini.cfg().assign
        assert c.work_start == "13:00" and c.work_end != "12:00"
        rows = {r["key"]: r["source"] for r in ini.effective_with_sources()}
        assert (
            rows["assign.work_start"] == "env" and rows["assign.work_end"] != "portal"
        )  # refused: not "in use"
    finally:
        monkeypatch.undo()
        ini.set_portal_values({})
        ini.reload_now()


def test_an_env_value_in_lower_case_is_seen(monkeypatch):
    monkeypatch.setenv("KJS__assign__batch_size", "40")
    assert ini.env_sets("assign", "batch_size")


async def test_keep_days_deletes_wait_until_the_portal_values_were_read(monkeypatch):
    """After a restart, nothing deletes by a keep-days value before the portal's value is known."""
    from datetime import datetime, timedelta, timezone

    from app.models.site_event import SiteEvent
    from app.services import monitoring_link_service, notification_service, site_insights_service

    async with AsyncSessionLocal() as db:  # a visit older than any keep_days: a real delete would remove it
        db.add(
            SiteEvent(
                at=datetime.now(timezone.utc) - timedelta(days=900),
                visit_id="v",
                kind="page",
                path="/",
                device="desktop",
            )
        )
        await db.commit()
    monkeypatch.setattr(ini, "_portal_loaded", False)  # a fresh process: not read yet (not a tunable)
    async with AsyncSessionLocal() as db:
        assert await site_insights_service.cleanup(db, force=True) == 0
        assert len((await db.scalars(select(SiteEvent))).all()) == 1  # still there
        assert (await monitoring_link_service.purge_events(db))["skipped"]
        assert (await notification_service.delete_old_copies(db))["skipped"]


def test_changes_wait_while_the_file_itself_is_refused(monkeypatch):
    """assign.ini has a mistake and is not in use: a change or Reset would not do what the page says."""
    from app.core.errors import AppError

    real = ini._read_raw

    def broken_file():
        raw = real()
        raw[ini.FILE_ONLY]["assign"] = {**raw[ini.FILE_ONLY].get("assign", {}), "batch_size": "abc"}
        return raw

    monkeypatch.setattr(ini, "_read_raw", broken_file)
    monkeypatch.setitem(ini.REFUSED, "assign", "its last good values")
    with pytest.raises(AppError) as e:
        config_override_service._file_ok("assign")
    assert e.value.code == "file_refused"
    monkeypatch.delitem(
        ini.REFUSED, "assign"
    )  # the file alone is bad, but with the portal values it is in use
    config_override_service._file_ok("assign")


async def test_reset_works_when_only_a_portal_value_clashes(client, monkeypatch):
    """The file is fine; the portal's work_end clashes with a new work_start from env: Reset must still work."""
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    url = "/api/v1/admin/jobs/auto_assign/settings/assign.work_end"
    assert (await client.put(url, json={"value": "12:00"}, headers=HDR)).status_code == 200
    monkeypatch.setenv("KJS__ASSIGN__WORK_START", "13:00")
    ini.reload_now()
    try:
        r = await client.delete(url, headers=HDR)
        assert r.status_code == 200 and ini.portal_values() == {}
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_value_is_saved_in_its_clean_form(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{URL}/assign.batch_size", json={"value": "017"}, headers=HDR)
    assert r.status_code == 200 and ini.portal_values() == {"assign": {"batch_size": "17"}}
    assert _row(r.json(), "assign.batch_size")["source"] == "portal"


async def test_reset_refused_when_it_would_quietly_drop_another_portal_value(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    base = "/api/v1/admin/jobs/auto_assign/settings"
    assert (
        await client.put(f"{base}/assign.work_start", json={"value": "07:00"}, headers=HDR)
    ).status_code == 200
    assert (
        await client.put(f"{base}/assign.work_end", json={"value": "08:00"}, headers=HDR)
    ).status_code == 200
    r = await client.delete(f"{base}/assign.work_start", headers=HDR)  # the file's 09:30 would be after 08:00
    assert r.status_code == 422 and r.json()["code"] == "reset_clash"
    assert ini.cfg().assign.work_start == "07:00" and ini.cfg().assign.work_end == "08:00"


async def test_reset_is_not_blocked_by_a_clash_it_doesnt_cause(client, monkeypatch):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    base = "/api/v1/admin/jobs/auto_assign/settings"
    await client.put(f"{base}/assign.work_end", json={"value": "12:00"}, headers=HDR)
    await client.put(f"{base}/assign.batch_size", json={"value": "30"}, headers=HDR)
    monkeypatch.setenv("KJS__ASSIGN__WORK_START", "13:00")  # now work_end 12:00 is dropped anyway
    ini.reload_now()
    try:
        r = await client.delete(f"{base}/assign.batch_size", headers=HDR)
        assert r.status_code == 200
    finally:
        monkeypatch.undo()
        ini.reload_now()
