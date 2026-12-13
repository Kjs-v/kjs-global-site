"""Giving a switched-off person's open leads back to unassigned.

The rest of the lead code is in app.services.leads. This stays here because callers (reset_staff,
auth_service) look it up as lead_service.return_open_leads, and tests patch it by that name.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lead import Lead, LeadNote
from app.models.user import User
from app.services import audit_service


async def return_open_leads(db: AsyncSession, by: User, owner: User) -> int:
    """The owner's account was disabled (R98, decided 18 Nov): their open (not closed) leads go back to
    unassigned so the team sees and picks them up; each gets a note and an audit row saying why. Closed leads
    keep their owner (the reports count them). Returns how many went back. The caller commits.
    Not moved (known gap, backlog): open tasks on those leads stay with the person."""
    leads = (
        await db.scalars(
            select(Lead).where(Lead.assigned_to == owner.id, Lead.status != "closed").with_for_update()
        )
    ).all()
    for lead in leads:
        lead.assigned_to = None
        db.add(
            LeadNote(
                lead_id=lead.id,
                user_id=by.id,
                kind="handover",
                text=f"Back to unassigned: {owner.name}'s account was switched off",
            )
        )
        audit_service.record(
            db,
            actor=by,
            action="lead.unassigned",
            entity_type="lead",
            entity_id=lead.id,
            before={"assigned_to": owner.id},
            after={"assigned_to": None, "why": "owner switched off"},
        )
    return len(leads)
