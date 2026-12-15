"""Closing assignment tickets with nothing still open with their person."""

from sqlalchemy import (
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.assignment import AssignmentItem
from app.models.batch import Batch, BuyerRecord
from app.models.lead import Lead
from app.models.ticket import Ticket
from app.models.user import User
from app.services import ticket_work_service


# ---------- Closing assignment tickets ----------
async def close_finished(db: AsyncSession, actor: User | None, ticket_ids: list[int] | None = None) -> int:
    """Assignment tickets with nothing still open with their person get closed. An enquiry is open while it is
    with them and not closed; a record while it is with them and not worked. ticket_ids=None: every open one."""
    # Per ticket: is any of its items still open with its person? (an alias: the outer query reads the same table)
    it = aliased(AssignmentItem)
    open_lead = select(Lead.id).where(
        Lead.id == it.lead_id, Lead.assigned_to == it.user_id, Lead.status != "closed"
    )
    open_rec = (
        select(BuyerRecord.id)
        .join(Batch, Batch.id == BuyerRecord.batch_id)
        .where(BuyerRecord.id == it.record_id, BuyerRecord.status == "assigned", Batch.user_id == it.user_id)
    )
    still = select(it.ticket_id).where(or_(open_lead.exists(), open_rec.exists())).correlate_except(it)
    q = (
        select(AssignmentItem.ticket_id)
        .join(Ticket, Ticket.id == AssignmentItem.ticket_id)
        .where(Ticket.done_at.is_(None), Ticket.deleted_at.is_(None), AssignmentItem.ticket_id.not_in(still))
        .distinct()
    )
    if ticket_ids is not None:
        if not ticket_ids:
            return 0
        q = q.where(AssignmentItem.ticket_id.in_(ticket_ids))
    n = 0
    for tid in sorted(await db.scalars(q)):
        n += await ticket_work_service.close_work(db, actor, tid, "None of its leads is still open.")
    return n


async def tickets_of(
    db: AsyncSession, *, lead_id: int | None = None, record_id: int | None = None
) -> list[int]:
    col, v = (AssignmentItem.lead_id, lead_id) if lead_id else (AssignmentItem.record_id, record_id)
    return list(await db.scalars(select(AssignmentItem.ticket_id).where(col == v)))
