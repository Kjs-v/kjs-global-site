"""People, step 4: the example people script (app/seed_people_demo.py). Local only; adds once; removes cleanly."""

from datetime import datetime, timezone

from sqlalchemy import func, select

from app import seed_people_demo as demo
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.audit import AuditLog
from app.models.user import User
from app.services import people_service
from tests.conftest import make_user


async def demo_people() -> list[User]:
    async with AsyncSessionLocal() as db:
        return [u for u in await db.scalars(select(User).where(User.email.like("demo.%@example.invalid")))]


async def test_adds_the_example_tree_once():
    assert (await demo.add())["added"] == 18
    again = await demo.add()
    assert (
        again["added"] == 0 and again["already_there"] == 18 and again["attendance_rows"] == 0
    )  # safe to rerun
    people = await demo_people()
    placed = people_service.placed_ids(people)
    by_name = {u.name: u for u in people}
    assert len(placed) == 16 and {by_name["Ravi T"].id, by_name["Anjali P"].id}.isdisjoint(placed)
    top = by_name["Ramesh K"]
    assert people_service.is_top(top) and top.id in placed
    assert by_name["Imran S"].reporting_to == by_name["Lakshmi V"].id  # three levels down


async def test_example_people_cannot_log_in_or_get_work():
    await demo.add()
    for u in await demo_people():
        assert u.firebase_uid is None and u.password_hash is None, u.email  # no login
        assert u.is_available is False and u.categories == [] and u.notify_email is False, u.email
        assert u.email.endswith(".invalid")


async def test_the_window_shows_them_with_today_and_birthdays():
    await demo.add()
    async with AsyncSessionLocal() as db:
        viewer = await db.scalar(select(User).where(User.email == demo.email("ramesh")))
        a = await people_service.overview(db, viewer, now=datetime.now(timezone.utc))
    states = [p["state"] for p in a["people"]]
    assert states.count("leave") == 2 and states.count("present") >= 1
    assert all(p["birthday"] and len(p["birthday"]) == 5 for p in a["people"])  # MM-DD, never the year


async def test_remove_takes_them_all_out_and_frees_real_people():
    await demo.add()
    await make_user("real@kjsindia.com")
    async with AsyncSessionLocal() as db:
        real = await db.scalar(select(User).where(User.email == "real@kjsindia.com"))
        real.reporting_to = await db.scalar(select(User.id).where(User.email == demo.email("arjun")))
        await db.commit()
    result = await demo.remove()
    assert result == {"removed": 18, "switched_off": 0, "real_people_unlinked": 1}
    assert await demo_people() == []
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(User).where(User.email == "real@kjsindia.com"))).reporting_to is None
        assert await db.scalar(select(func.count()).select_from(Attendance)) == 0
    assert (await demo.remove())["removed"] == 0  # nothing left: nothing to do


async def test_remove_switches_them_off_when_something_real_points_at_them():
    await demo.add()
    async with AsyncSessionLocal() as db:
        arjun = await db.scalar(select(User).where(User.email == demo.email("arjun")))
        db.add(AuditLog(actor_id=arjun.id, actor_label="demo", action="x", entity_type="user", entity_id="1"))
        await db.commit()
    result = await demo.remove()
    assert result["removed"] == 17 and result["switched_off"] == 1  # only Arjun stays, switched off
    left = await demo_people()
    assert [(u.email, u.status) for u in left] == [(demo.email("arjun"), "disabled")]
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Attendance)) == 0  # attendance gone for all


def test_refused_on_production(monkeypatch, capsys):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert demo.main([]) == 2 and demo.main(["--remove"]) == 2
    assert "Refused" in capsys.readouterr().out


def test_refused_when_linked_to_a_monitoring_server(monkeypatch, capsys):
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://monitoring.test")
    assert demo.main([]) == 2
    assert "laptop-monitoring server" in capsys.readouterr().out


def test_only_our_own_addresses_count_as_example_people():
    assert demo.is_demo("demo.ravi@example.invalid")
    assert not demo.is_demo("demo.ravi@kjsindia.com") and not demo.is_demo("ravi@example.invalid")
