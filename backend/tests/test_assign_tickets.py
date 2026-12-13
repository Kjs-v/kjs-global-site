"""Plan D: every batch is a ticket for its person, closed by itself when the batch is finished or taken back."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.batch import Batch
from app.models.ticket import Ticket, TicketAssignee, TicketSettings
from app.models.user import User
from app.services import assign_service
from tests.conftest import HDR, login
from tests.test_job_fixes import _at, _setup, take_back_3  # noqa: F401 (fixture)


async def _ticket(uid):
    async with AsyncSessionLocal() as db:
        batch = await db.scalar(select(Batch).where(Batch.user_id == uid).order_by(Batch.id.desc()))
        t = await db.get(Ticket, batch.ticket_id) if batch.ticket_id else None
        people = (
            (await db.scalars(select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == t.id))).all()
            if t
            else []
        )
    return batch, t, people


async def test_the_job_raises_a_ticket_for_the_person(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)  # the job: nobody behind it
    batch, t, people = await _ticket(a)
    assert t is not None and people == [a] and t.created_by is None and t.source == "batch"
    assert t.severity == "Low" and t.status == "Open" and "2 buyer records" in t.description
    assert "omar@alnoor.ae" not in t.description  # no customer details: everyone can read tickets


async def test_run_now_names_who_ran_it(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    r = await client.post("/api/v1/assign/run", headers=HDR)
    assert r.status_code == 200, r.text
    _, t, _ = await _ticket(a)
    async with AsyncSessionLocal() as db:
        boss = await db.scalar(select(User.id).where(User.email == "boss@kjsindia.com"))
    assert t.created_by == boss


async def test_the_ticket_closes_when_every_record_has_a_result(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "done", "outcome": "", "result": "quote_sent"},
        headers=HDR,
    )
    assert (await _ticket(a))[1].status == "Open"  # one left
    await client.patch(
        f"/api/v1/assign/records/{second['id']}",
        json={"status": "done", "outcome": "", "result": "spam"},
        headers=HDR,
    )
    _, t, _ = await _ticket(a)
    assert t.status == "Resolved" and t.done_at is not None


async def test_taken_back_closes_it_too(client, take_back_3):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        await assign_service.take_back(db, await _at(3))
        await db.commit()
    batch, t, _ = await _ticket(a)
    assert batch.status == "returned" and t.status == "Resolved"


async def test_someone_leaving_closes_it(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        await assign_service.return_open_batch(db, a)
        await db.commit()
    assert (await _ticket(a))[1].status == "Resolved"


async def test_empty_ticket_lists_never_stop_the_batch(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        db.add(TicketSettings(id=1, data={"types": []}, version=2))
        await db.commit()
        out = await assign_service.run(db)
    batch, t, _ = await _ticket(a)
    assert out["batches"] == 1 and batch.status == "open" and t is None
