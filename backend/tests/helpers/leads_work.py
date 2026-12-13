"""Moved from tests/test_leads_work.py: shared with other test files."""

from datetime import datetime

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.lead import Lead
from tests.conftest import HDR

ENQ = {
    "name": "Omar",
    "email": "omar@alnoor.ae",
    "consent": True,
    "phone": "+91 98765 43210",
    "message": "Need 3-in-1 sticks",
}


async def _new_lead(client, created_at: datetime) -> int:
    assert (await client.post("/api/v1/public/leads", json=ENQ, headers=HDR)).status_code == 201
    async with AsyncSessionLocal() as db:
        lead = await db.scalar(select(Lead).order_by(Lead.id.desc()))
        lead.created_at = created_at
        await db.commit()
        return lead.id
