"""Moved from tests/test_tickets_foundation.py: shared with other test files."""

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import role_service
from tests.conftest import uid_of


async def person(email: str, role: str) -> None:
    """A staff account with one of the starting roles."""
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        u = User(
            name=email.split("@")[0], email=email, firebase_uid=uid_of(email), status="active", permissions=[]
        )
        role_service.apply_role(u, await role_service.by_name(db, role))
        db.add(u)
        await db.commit()
