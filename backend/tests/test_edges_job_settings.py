"""Edge cases for job settings changed in the portal (plan B2): bounds, spaces, odd times, long input, repeats."""

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from tests.conftest import HDR, signed_in

AUTO = "/api/v1/admin/jobs/auto_assign/settings"


@pytest.mark.parametrize("value,ok", [("1", True), ("30", True), ("0", False), ("31", False)])
async def test_take_back_days_at_its_edges(client, value, ok):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{AUTO}/assign.take_back_days", json={"value": value}, headers=HDR)
    assert (r.status_code == 200) is ok
    assert (ini.cfg().assign.take_back_days == int(value)) is ok


async def test_spaces_around_a_value_are_dropped(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{AUTO}/assign.batch_size", json={"value": "  25 "}, headers=HDR)
    assert r.status_code == 200 and ini.portal_values()["assign"]["batch_size"] == "25"


@pytest.mark.parametrize("bad", ["9:30", "24:00", "09.30", "0930", "ab:cd", "09:60"])
async def test_odd_times_are_refused(client, bad):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{AUTO}/assign.work_start", json={"value": bad}, headers=HDR)
    assert r.status_code == 422 and ini.portal_values() == {}


async def test_a_very_long_value_is_refused_before_anything_else(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.put(f"{AUTO}/assign.batch_size", json={"value": "1" * 201}, headers=HDR)
    assert r.status_code == 422


async def test_reset_of_something_never_changed_is_quiet(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    r = await client.delete(f"{AUTO}/assign.batch_size", headers=HDR)
    assert r.status_code == 200
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(AuditLog).where(AuditLog.entity_type == "config"))).all() == []


async def test_saving_the_same_value_twice_keeps_one_row(client):
    from app.models.config_override import ConfigOverride

    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    for _ in range(2):
        assert (
            await client.put(f"{AUTO}/assign.batch_size", json={"value": "25"}, headers=HDR)
        ).status_code == 200
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(ConfigOverride))).all()) == 1


async def test_a_portal_value_survives_a_reload_of_the_files(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    await client.put(f"{AUTO}/assign.batch_size", json={"value": "25"}, headers=HDR)
    ini.reload_now()  # e.g. someone saved an ini file
    assert ini.cfg().assign.batch_size == 25


async def test_admin_settings_page_shows_portal_as_the_source(client):
    await signed_in(client, "ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    await client.put(f"{AUTO}/assign.batch_size", json={"value": "25"}, headers=HDR)
    await signed_in(client, "admin@kjsindia.com", role="admin")
    rows = {r["key"]: r for r in (await client.get("/api/v1/admin/config")).json()}
    assert rows["assign.batch_size"]["source"] == "portal" and rows["assign.batch_size"]["value"] == 25
