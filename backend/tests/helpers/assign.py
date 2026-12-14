"""Moved from tests/test_assign.py: shared with other test files."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from tests.conftest import HDR, signed_in

CSV = (
    "Company,Contact,Email,Country,Category\n"
    "Al Noor Trading,Omar,omar@alnoor.ae,UAE,coffee\n"
    "Lagos Foods,Ada,,Nigeria,Coffee\n"
    ",Nobody,,India,coffee\n"
    "Tea House,Li,,China,tea\n"
)


async def _boss(client):
    await signed_in(client, "boss@kjsindia.com", permissions=["leads.view", "assign.manage"])


async def _import(client, text=CSV, name="buyers.csv"):
    return await client.post(
        "/api/v1/assign/import", files={"file": (name, text.encode(), "text/csv")}, headers=HDR
    )


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))
