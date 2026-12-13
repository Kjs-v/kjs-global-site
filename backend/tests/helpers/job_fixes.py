"""Moved from tests/test_job_fixes.py: shared with other test files."""

from datetime import datetime, time, timezone

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services.attendance_service import local_day
from app.services.calendar_service import CalendarService, holiday_set
from tests.conftest import HDR, login, make_user, signed_in

CSV = "Company,Email,Category\nAl Noor,omar@alnoor.ae,coffee\nLagos Foods,ada@lagos.ng,coffee\n"


MORE = "Company,Email,Category\nDubai Mart,x@dm.ae,coffee\nCairo Beans,y@cb.eg,coffee\n"


@pytest.fixture
def take_back_3(monkeypatch):
    monkeypatch.setenv("KJS__ASSIGN__TAKE_BACK_DAYS", "3")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _setup(client, *emails, csv=CSV):
    """boss imports, each person gets coffee and checks in today."""
    await signed_in(client, "boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.status_code == 201, r.text
    ids = []
    for e in emails:
        await make_user(e)
        uid = await _uid(e)
        ids.append(uid)
        await login(client, "boss@kjsindia.com")
        await client.post(
            f"/api/v1/assign/staff/{uid}/categories", json={"categories": ["coffee"]}, headers=HDR
        )
        await login(client, e)
        await client.post("/api/v1/attendance/check-in", headers=HDR)
    await login(client, "boss@kjsindia.com")
    return ids


async def _at(working_days: int) -> datetime:
    """Late morning (IST) of the day `working_days` working days after today."""
    async with AsyncSessionLocal() as db:
        today = local_day(datetime.now(timezone.utc))
        hol = await holiday_set(db, today.year - 1, today.year + 1)
    day = CalendarService.add_working_days(today, working_days, hol)
    return datetime.combine(day, time(6, 0), tzinfo=timezone.utc)  # 11:30 IST
