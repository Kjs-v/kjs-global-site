"""The error_alerts job: who is told, once, and nothing is lost when the alert can't be saved."""

import logging

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.error_watch import watch
from app.jobs.runner import run_job
from app.models.notification import Notification
from app.models.user import User
from app.services import notification_service
from tests.conftest import make_user

log = logging.getLogger("app.test_alerts")


@pytest.fixture(autouse=True)
def fresh():
    watch.clear()
    yield
    watch.clear()


async def _told() -> list[tuple[str, str]]:
    async with AsyncSessionLocal() as db:
        q = select(User.email, Notification.email_status).join(User, User.id == Notification.user_id)
        q = q.where(Notification.kind == "system.errors").order_by(User.email)
        return [tuple(r) for r in (await db.execute(q)).all()]


async def test_only_people_with_jobs_manage_get_one_email_each():
    await make_user("ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    await make_user("e@kjsindia.com")
    assert await run_job("error_alerts") == {"errors": 0}
    for _ in range(3):
        log.error("config.invalid")
    assert await run_job("error_alerts") == {"errors": 1, "people": 1}
    assert await _told() == [("ops@kjsindia.com", "pending")]
    log.error("config.invalid")  # again within the hour
    assert await run_job("error_alerts") == {"errors": 0}
    assert len(await _told()) == 1


async def test_errors_wait_until_there_is_somebody_to_tell():
    log.error("config.invalid")
    assert await run_job("error_alerts") == {"errors": 0, "people": 0}
    await make_user("ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    assert await run_job("error_alerts") == {"errors": 1, "people": 1}


async def test_a_failed_save_is_told_the_next_time_and_makes_no_alert_about_itself(monkeypatch):
    await make_user("ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    log.error("config.invalid")
    with monkeypatch.context() as m:
        m.setattr(notification_service, "notify", lambda *a, **k: 1 / 0)
        assert await run_job("error_alerts") is None  # failed
    assert await run_job("error_alerts") == {"errors": 1, "people": 1}
