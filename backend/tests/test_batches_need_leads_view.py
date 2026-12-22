"""Records go only to people who work on leads (leads.view): someone else, like HR, can't open My batches."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.batch import Batch
from app.models.role import Role
from app.models.user import User
from tests.conftest import HDR, login, make_user
from tests.helpers.job_fixes import MORE, _setup, _uid


async def _no_leads(email: str, extras: list[str] | None = None) -> None:
    """Gives this person a role without leads.view (as HR has)."""
    async with AsyncSessionLocal() as db:
        role = await db.scalar(select(Role).where(Role.name == "No leads"))
        if role is None:
            role = Role(name="No leads", permissions=["attendance.manage"])
            db.add(role)
            await db.flush()
        u = await db.scalar(select(User).where(User.email == email))
        u.role_id, u.role_permissions, u.permissions = role.id, ["attendance.manage"], extras or []
        await db.commit()


async def _batches(uid: int) -> int:
    async with AsyncSessionLocal() as db:
        return len((await db.scalars(select(Batch.id).where(Batch.user_id == uid))).all())


async def test_the_saved_list_skips_someone_without_leads_view_and_says_so(client):
    hr, staff = await _setup(client, "hr@kjsindia.com", "staff@kjsindia.com")
    await _no_leads("hr@kjsindia.com")
    rows = {s["user_id"]: s for s in (await client.get("/api/v1/assign/overview")).json()["staff"]}
    assert rows[hr]["can_receive"] is False and rows[staff]["can_receive"] is True
    plan = (await client.get("/api/v1/assign/preview")).json()
    assert [p["user_id"] for p in plan] == [staff]
    r = await client.post("/api/v1/assign/run", headers=HDR)
    assert [g["user_id"] for g in r.json()["given"]] == [staff]
    assert await _batches(hr) == 0


async def test_added_for_one_run_is_skipped_too(client):
    await _setup(client, "staff@kjsindia.com")
    await make_user("hr@kjsindia.com")
    await _no_leads("hr@kjsindia.com")
    hr = await _uid("hr@kjsindia.com")
    body = {"people": [{"user_id": hr, "categories": ["coffee"], "size": 1, "added": True}]}
    r = await client.post("/api/v1/assign/run", json=body, headers=HDR)
    assert r.status_code == 200 and r.json()["given"] == []


async def test_the_extra_tick_brings_records_back(client):
    (hr,) = await _setup(client, "hr@kjsindia.com")
    await _no_leads("hr@kjsindia.com", extras=["leads.view"])
    r = await client.post("/api/v1/assign/run", headers=HDR)
    assert [g["user_id"] for g in r.json()["given"]] == [hr]


async def test_losing_leads_view_with_an_open_batch_they_can_still_finish_it(client):
    (hr,) = await _setup(client, "hr@kjsindia.com", csv=MORE)
    await client.post("/api/v1/assign/run", headers=HDR)
    assert await _batches(hr) == 1
    await _no_leads("hr@kjsindia.com")
    await login(client, "hr@kjsindia.com")
    assert (await client.get("/api/v1/assign/my-batches")).status_code == 200
