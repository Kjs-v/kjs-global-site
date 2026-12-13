"""Plan E3: Run now with changes for ONE run (who, which categories, how many). The saved list never changes."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.batch import Batch
from app.models.user import User
from tests.conftest import HDR, make_user
from tests.helpers.job_fixes import MORE, _setup

CSV4 = (
    "Company,Email,Category\nAl Noor,omar@alnoor.ae,coffee\nLagos Foods,ada@lagos.ng,coffee\n"
    + MORE.split("\n", 1)[1]
)


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def test_one_run_adds_someone_and_leaves_the_list_as_it_was(client):
    (a,) = await _setup(client, "a@kjsindia.com", csv=CSV4)  # a: checked in, coffee
    await make_user("b@kjsindia.com")  # b: not checked in, no categories
    b = await _uid("b@kjsindia.com")
    body = {
        "people": [{"user_id": b, "categories": ["coffee"], "size": 3, "added": True}]
    }  # a left out, b added
    plan = (await client.post("/api/v1/assign/preview", json=body, headers=HDR)).json()
    assert [(p["user_id"], p["would_get"]) for p in plan] == [(b, 3)]
    r = await client.post("/api/v1/assign/run", json=body, headers=HDR)
    assert r.status_code == 200 and r.json()["given"] == [{"user_id": b, "name": "b", "records": 3}]
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Batch).where(Batch.user_id == a)) is None  # unticked: nothing
        assert (await db.get(User, b)).categories == []  # saved list unchanged
        assert (await db.get(User, a)).categories == ["coffee"]
        row = await db.scalar(select(AuditLog).where(AuditLog.action == "batches.assigned"))
    assert row.after["one_run"] == body["people"]


async def test_run_now_without_changes_still_uses_the_saved_list(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    r = await client.post("/api/v1/assign/run", headers=HDR)
    assert r.status_code == 200 and r.json()["given"][0]["user_id"] == a


async def test_someone_switched_off_or_unknown_categories_are_left_out_the_rest_run(client):
    await _setup(client, "a@kjsindia.com")
    await make_user("off@kjsindia.com", status="disabled")
    a, off = await _uid("a@kjsindia.com"), await _uid("off@kjsindia.com")
    body = {
        "people": [
            {"user_id": off, "categories": ["coffee"], "size": 2, "added": True},
            {"user_id": a, "categories": ["gold", "coffee"], "size": 2},
        ]
    }
    r = await client.post("/api/v1/assign/run", json=body, headers=HDR)
    assert r.status_code == 200 and [g["user_id"] for g in r.json()["given"]] == [a]
    twice = await client.post(
        "/api/v1/assign/run",
        json={"people": [{"user_id": a, "categories": ["coffee"], "size": 1}] * 2},
        headers=HDR,
    )
    assert twice.status_code == 422


async def test_someone_with_an_open_batch_is_left_out_not_given_two(client):
    (a,) = await _setup(client, "a@kjsindia.com", csv=CSV4)
    body = {"people": [{"user_id": a, "categories": ["coffee"], "size": 2}]}
    assert (await client.post("/api/v1/assign/run", json=body, headers=HDR)).json()["batches"] == 1
    again = await client.post("/api/v1/assign/run", json=body, headers=HDR)
    assert again.json()["batches"] == 0


async def test_someone_from_the_list_who_checked_out_since_is_left_out(client):
    from datetime import datetime, timezone

    from app.models.attendance import Attendance

    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(Attendance).where(Attendance.user_id == a))
        row.check_out_at = datetime.now(timezone.utc)
        await db.commit()
    r = await client.post(
        "/api/v1/assign/run",
        json={"people": [{"user_id": a, "categories": ["coffee"], "size": 2}]},
        headers=HDR,
    )
    assert r.json()["batches"] == 0
