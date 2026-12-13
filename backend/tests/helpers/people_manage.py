"""Moved from tests/test_people_manage.py: shared with other test files."""

from datetime import date

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import role_service
from tests.conftest import uid_of

TOP, ADMIN, HR, HRX, SALES, DIVYA, RAVI, POOJA = (
    "tech@kjsindia.com",
    "admin@kjsindia.com",
    "sunita@kjsindia.com",
    "pooja@kjsindia.com",
    "arjun@kjsindia.com",
    "divya@kjsindia.com",
    "ravi@kjsindia.com",
    "pm@kjsindia.com",
)


async def emp(
    email: str,
    role: str = "Staff",
    dept: str = "",
    mgr: int | None = None,
    extras: list[str] | None = None,
    status: str = "active",
) -> int:
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        u = User(
            name=email.split("@")[0].title(),
            email=email,
            firebase_uid=uid_of(email),
            status=status,
            permissions=extras or [],
            branch=dept,
            reporting_to=mgr,
            # a fixed past date: joined_on defaults to the real today, and test_people.py pretends today
            # is Mon 7 Dec 2026, so from 9 Dec on everyone showed "not_joined" there
            joined_on=date(2026, 1, 1),
        )
        role_service.apply_role(u, await role_service.by_name(db, role))
        db.add(u)
        await db.commit()
        return u.id


async def team() -> dict:
    """The super admin at the top; an admin; HR (Sunita, Pooja under her); Sales (Arjun, Divya under him);
    Ravi waiting to be placed; PM: a Staff member the admin let manage the hierarchy."""
    ids = {"top": await emp(TOP, "Super admin")}
    ids["admin"] = await emp(ADMIN, "Admin", "HR", ids["top"])
    ids["hr"] = await emp(HR, "Staff", "HR", ids["top"])
    ids["hrx"] = await emp(HRX, "Staff", "HR", ids["hr"])
    ids["sales"] = await emp(SALES, "Staff", "Sales", ids["top"])
    ids["divya"] = await emp(DIVYA, "Staff", "Sales", ids["sales"])
    ids["ravi"] = await emp(RAVI)
    ids["pm"] = await emp(POOJA, "Staff", "HR", ids["hr"], extras=["people.view", "people.manage"])
    return ids


async def get(uid: int) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)
