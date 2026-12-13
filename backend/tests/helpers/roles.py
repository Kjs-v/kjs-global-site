"""Moved from tests/test_roles.py: shared with other test files."""

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import role_service
from tests.conftest import uid_of

SUPER, ADMIN, ADMIN2, HR, MANAGER, STAFF = (
    "tech@kjsindia.com",
    "admin@kjsindia.com",
    "admin2@kjsindia.com",
    "hr@kjsindia.com",
    "manager@kjsindia.com",
    "staff@kjsindia.com",
)


async def person(email: str, role: str, status: str = "active", extras: list[str] | None = None) -> int:
    """A staff account with this role (the starting roles made first, as migration 0044 does)."""
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        u = User(
            name=email.split("@")[0],
            email=email,
            firebase_uid=uid_of(email),
            status=status,
            permissions=extras or [],
            phone="9876543210",
            employee_code="E" + email[:3],
            branch="Sales",
        )
        role_service.apply_role(u, await role_service.by_name(db, role))
        db.add(u)
        await db.commit()
        return u.id
