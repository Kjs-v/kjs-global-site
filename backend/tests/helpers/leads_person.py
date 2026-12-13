"""Moved from tests/test_leads_person.py: shared with other test files."""

from datetime import datetime

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.schemas.lead import LeadIn
from app.services.leads import intake
from tests.conftest import signed_in

HUB = "/api/v1/admin/leads-hub"


BOSS = "boss2@kjsindia.com"


PHONE = "+971 50 123 4821"


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _web(name="Sara", phone=PHONE, email=None, source="enquiry_form") -> int:
    """A website enquiry, saved the way the site saves it (so it is tied to its buyer)."""
    async with AsyncSessionLocal() as db:
        data = LeadIn(name=name, phone=phone, email=email, consent=True, source=source)
        lead = await intake.create(db, data, ip_hash=None, rate_key=f"t-{datetime.now().timestamp()}-{name}")
        return lead.id


async def _boss(client):
    await signed_in(client, BOSS, permissions=["leads.view", "leads.view_all", "leads.assign"])
