"""Working a lead: notes, close, hand-over, assign, bells. (No lead timers: tickets carry the deadlines.)"""

from datetime import date, datetime

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.jobs.runner import run_job
from app.models.lead import Lead
from app.models.user import User
from app.services import lead_service
from app.services.attendance_service import to_utc
from tests.conftest import HDR, login, make_user

ENQ = {
    "name": "Omar",
    "email": "omar@alnoor.ae",
    "consent": True,
    "phone": "+91 98765 43210",
    "message": "Need 3-in-1 sticks",
}


def ist(d: str, hhmm: str) -> datetime:
    return to_utc(date.fromisoformat(d), hhmm)


async def _new_lead(client, created_at: datetime) -> int:
    assert (await client.post("/api/v1/public/leads", json=ENQ, headers=HDR)).status_code == 201
    async with AsyncSessionLocal() as db:
        lead = await db.scalar(select(Lead).order_by(Lead.id.desc()))
        lead.created_at = created_at
        await db.commit()
        return lead.id


async def _user_id(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def test_logging_a_call_counts_as_response(client):
    await make_user("e@kjsindia.com")
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    await login(client, "e@kjsindia.com")
    r = await client.post(
        f"/api/v1/employee/leads/{lead_id}/notes",
        json={"kind": "call", "text": "Called, wants samples"},
        headers=HDR,
    )
    assert r.status_code == 204
    lead = (await client.get("/api/v1/employee/leads")).json()[0]
    assert lead["status"] == "contacted" and lead["responded_at"] and lead["owner_name"] == "e"
    assert lead["note_count"] == 1
    notes = (await client.get(f"/api/v1/employee/leads/{lead_id}/notes")).json()
    assert notes[0]["kind"] == "call" and notes[0]["user_name"] == "e"


async def test_close_with_outcome(client):
    await make_user("e@kjsindia.com")
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    await login(client, "e@kjsindia.com")
    r = await client.patch(
        f"/api/v1/employee/leads/{lead_id}", json={"status": "closed", "outcome": "quote_sent"}, headers=HDR
    )
    assert r.status_code == 204
    lead = (await client.get("/api/v1/employee/leads")).json()[0]
    assert (lead["status"], lead["outcome"]) == ("closed", "quote_sent") and lead["resolved_at"]


async def test_handover_notifies_colleague_and_hides_lead(client):
    await make_user("a@kjsindia.com")
    await make_user("b@kjsindia.com")
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    await login(client, "a@kjsindia.com")
    r = await client.post(
        f"/api/v1/employee/leads/{lead_id}/handover",
        json={"user_id": await _user_id("b@kjsindia.com")},
        headers=HDR,
    )
    assert r.status_code == 204
    assert (await client.get("/api/v1/employee/leads")).json() == []  # it is b's lead now
    assert (await client.get(f"/api/v1/employee/leads/{lead_id}/notes")).status_code == 404

    await login(client, "b@kjsindia.com")
    bell = (await client.get("/api/v1/employee/notifications")).json()
    # the lead's bell, and the ticket the hand-over raises (one buyer, one person: deadlines follow the buyer)
    assert bell["unread"] == 2 and any("assigned to you" in i["title"] for i in bell["items"])
    await client.post("/api/v1/employee/notifications/read", json={}, headers=HDR)
    assert (await client.get("/api/v1/employee/notifications")).json()["unread"] == 0


async def test_reassign_needs_view_all(client):
    await make_user("e@kjsindia.com")
    lead_id = await _new_lead(client, ist("2026-10-19", "10:00"))
    await login(client, "e@kjsindia.com")
    assert (
        await client.post(f"/api/v1/admin/leads/{lead_id}/assign", json={"user_id": 1}, headers=HDR)
    ).status_code == 403

    await make_user("m@kjsindia.com", permissions=["leads.view", "leads.view_all"])
    await login(client, "m@kjsindia.com")
    # The old All Enquiries list is gone (the leads page lists them); only assigning stays here
    assert (await client.get("/api/v1/admin/leads")).status_code == 404
    r = await client.post(
        f"/api/v1/admin/leads/{lead_id}/assign",
        json={"user_id": await _user_id("e@kjsindia.com")},
        headers=HDR,
    )
    assert r.status_code == 204
    assert (await client.get("/api/v1/admin/sla")).status_code == 404  # lead timers are gone


async def test_assign_to_disabled_user_rejected(client):
    await make_user("m@kjsindia.com", permissions=["leads.view", "leads.view_all"])
    await make_user("gone@kjsindia.com", status="disabled")
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    await login(client, "m@kjsindia.com")
    r = await client.post(
        f"/api/v1/admin/leads/{lead_id}/assign",
        json={"user_id": await _user_id("gone@kjsindia.com")},
        headers=HDR,
    )
    assert r.status_code == 422


async def test_send_emails_job_skips_without_smtp(client):
    await make_user("admin@kjsindia.com", role="admin")
    await _new_lead(client, ist("2026-10-26", "10:00"))
    assert await run_job("send_emails") == {"sent": 0, "skipped": 1, "failed": 0}


async def test_weekly_counts_for_overview_trend(client):
    # Rolling windows from "now": 2 leads in the last 7 days, 1 in the 7 days before, 1 older (not counted)
    now = ist("2026-11-03", "12:00")
    for d in ("2026-11-02", "2026-10-28", "2026-10-25", "2026-10-10"):
        await _new_lead(client, ist(d, "10:00"))
    async with AsyncSessionLocal() as db:
        assert await lead_service.weekly_counts(db, now=now) == (2, 1)


async def test_reopening_a_lead_keeps_its_first_reply_and_clears_closed(client):  # CR12
    await make_user("e@kjsindia.com", permissions=["leads.view"])
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    await login(client, "e@kjsindia.com")
    to = lambda body: client.patch(f"/api/v1/employee/leads/{lead_id}", json=body, headers=HDR)  # noqa: E731
    assert (await to({"status": "closed", "outcome": "quote_sent"})).status_code == 204
    assert (await to({"status": "contacted"})).status_code == 204  # the buyer wrote back: reopened now
    async with AsyncSessionLocal() as db:
        lead = await db.get(Lead, lead_id)
        # the timeline's "First reply" stays; "Closed" goes until it is closed again
        assert lead.reopened_at is not None and lead.responded_at is not None and lead.resolved_at is None

