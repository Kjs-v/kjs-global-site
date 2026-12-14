"""Moved from tests/test_tickets_list.py: shared with other test files."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from tests.conftest import HDR

T = "/api/v1/tickets"


GOOD = {
    "title": "Printer on floor two jammed",
    "description": "It stops after every single page.",
    "severity": "Medium",
    "kind": "Incident",
    "project": "FACTORY_IT",
}


async def uid(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def raise_(client, **change) -> dict:
    r = await client.post(T, json=GOOD | change, headers=HDR)
    assert r.status_code == 201, r.text
    return r.json()


async def tickets_of(email: str | None = None, source: str | None = None) -> list[tuple[str, str]]:
    """(title, status) of the tickets one person is on, or of one source (board, lead, task), by title."""
    async with AsyncSessionLocal() as db:
        q = select(Ticket.title, Ticket.status).order_by(Ticket.title)
        if email:
            q = q.join(TicketAssignee, TicketAssignee.ticket_id == Ticket.id).where(
                TicketAssignee.user_id == await uid(email)
            )
        if source:
            q = q.where(Ticket.source == source)
        return [tuple(r) for r in (await db.execute(q)).all()]
