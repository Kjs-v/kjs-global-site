"""app/clean_test_data.py: every record and every employee goes (once, ever), admins and the website stay."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app import clean_test_data as clean
from app.core import firebase
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.file import StoredFile
from app.models.lead import Lead, LeadNote
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service as att
from tests.conftest import HDR, id_token, login, make_user, uid_of

QUIET = {"out": lambda *_: None}


async def _count(table: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(text(f"SELECT count(*) FROM {table}"))


async def _user(email: str) -> User | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User).where(User.email == email))


async def _lead(**fields) -> None:
    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                source="enquiry_form",
                name="Buyer",
                consent=True,
                consent_at=datetime.now(timezone.utc),
                status="new",
                **fields,
            )
        )
        await db.commit()


async def _setup(client) -> None:
    await make_user("admin@kjsindia.com", role="admin")
    for e in ("logged@kjsindia.com", "quiet@kjsindia.com", "boss@kjsindia.com"):
        await make_user(e)
    await login(client, "logged@kjsindia.com")  # writes an activity-log line that names them
    async with AsyncSessionLocal() as db:
        ids = {u.email: u for u in (await db.scalars(select(User))).all()}
        quiet, boss, admin = ids["quiet@kjsindia.com"], ids["boss@kjsindia.com"], ids["admin@kjsindia.com"]
        quiet.reporting_to = boss.id
        admin.reporting_to = boss.id  # an admin may report to someone who goes
        lead = Lead(
            source="enquiry_form",
            name="Buyer",
            consent=True,
            consent_at=datetime.now(timezone.utc),
            status="new",
            assigned_to=quiet.id,
        )
        db.add(lead)
        await db.flush()
        db.add(LeadNote(lead_id=lead.id, user_id=quiet.id, kind="note", text="x"))
        db.add(Notification(user_id=admin.id, kind="x", title="t"))
        for owner_type, owner_id in (
            ("lead", str(lead.id)),
            ("leave", "1"),  # a medical note
            ("user", str(quiet.id)),
            ("user", str(admin.id)),
            ("product", "p"),
        ):
            db.add(
                StoredFile(
                    key=f"{owner_type}/{owner_id}",
                    name="f.png",
                    content_type="image/png",
                    size=1,
                    sha256="0" * 64,
                    owner_type=owner_type,
                    owner_id=owner_id,
                )
            )
        await db.commit()
        await att.check_in(db, await db.merge(quiet))


async def _apply(**over) -> dict:
    c = (await clean.run(**QUIET))["counts"]
    args = {"site": c["site"], "employees": c["employees"], "records": c["records"]} | over
    return await clean.run(apply=True, **args, **QUIET)


async def _nothing_changed(fake_firebase) -> None:
    assert await _count("leads") == 1 and await _count("attendance") == 1 and await _count("users") == 4
    assert fake_firebase.deleted == []
    assert (await _user("quiet@kjsindia.com")).status == "active"


async def test_check_only_changes_nothing(client, fake_firebase):
    await _setup(client)
    r = await clean.run(**QUIET)
    assert r["counts"]["employees"] == 3 and r["counts"]["tables"]["leads"] == 1 and not r["done"]
    assert r["counts"]["files"] == 3  # the lead's, the leave's, the employee's; not the admin's or product's
    await _nothing_changed(fake_firebase)


@pytest.mark.parametrize(
    "over",
    [
        {"site": "https://other.example"},
        {"site": ""},
        {"employees": 2},
        {"employees": None},
        {"records": 0},
        {"records": None},
    ],
)
async def test_a_wrong_site_or_count_stops_it(client, fake_firebase, over):
    await _setup(client)
    assert (await _apply(**over))["failed"] == ["mismatch"]
    await _nothing_changed(fake_firebase)


async def test_someone_real_after_the_check_stops_it(client, fake_firebase):
    """Any table counts, not only leads: here a notification arrives between the check and the run."""
    await _setup(client)
    c = (await clean.run(**QUIET))["counts"]
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.role == "admin"))
        db.add(Notification(user_id=admin.id, kind="x", title="new"))
        await db.commit()
    r = await clean.run(apply=True, site=c["site"], employees=c["employees"], records=c["records"], **QUIET)
    assert r["failed"] == ["mismatch"]
    await _nothing_changed(fake_firebase)


async def test_without_an_active_admin_nothing_happens(client, fake_firebase):
    await make_user("e@kjsindia.com")
    assert (await _apply())["failed"] == ["no admin"]
    assert await _count("users") == 1 and fake_firebase.deleted == []


@pytest.mark.parametrize("broken", ["off", "down"])
async def test_without_firebase_nothing_happens(client, fake_firebase, monkeypatch, broken):
    await _setup(client)

    async def down(email):
        raise AppError(503, "firebase_down", "Google is down")

    if broken == "off":
        monkeypatch.setattr(firebase, "enabled", lambda: False)
    else:
        monkeypatch.setattr(firebase, "uid_by_email", down)
    assert (await _apply())["failed"] == ["firebase"]
    await _nothing_changed(fake_firebase)


async def test_apply_removes_records_and_employees_and_keeps_the_rest(client, fake_firebase):
    await _setup(client)
    audit_before, categories = await _count("audit_log"), await _count("categories")
    r = await _apply()
    assert r["done"] and r["failed"] == []
    assert (await clean.run(**QUIET))["counts"]["records"] == 0
    assert await _count("categories") == categories and await _count("audit_log") > audit_before
    assert set(fake_firebase.deleted) == {uid_of(f"{n}@kjsindia.com") for n in ("logged", "quiet", "boss")}
    admin = await _user("admin@kjsindia.com")
    assert admin.status == "active" and admin.reporting_to is None
    async with AsyncSessionLocal() as db:
        left = (await db.scalars(select(User).where(User.role != "admin"))).all()
        files = {
            (f.owner_type, f.deleted_at is not None) for f in (await db.scalars(select(StoredFile))).all()
        }
    assert [u.name for u in left] == [
        "Removed user"
    ] * 2  # logged in / checked in: the activity log names them
    assert all(u.email.endswith("@invalid") and u.phone is None and u.firebase_uid is None for u in left)
    assert (
        ("lead", True) in files
        and ("leave", True) in files
        and ("product", False) in files
        and ("user", False) in files
        and ("user", True) in files
    )


async def test_the_admin_still_works_and_the_same_email_signs_up_again(client, fake_firebase):
    await _setup(client)
    await _apply()
    await login(client, "admin@kjsindia.com")
    body = {"id_token": id_token("logged@kjsindia.com"), "name": "Real Person", "phone": "+91 98765 43210"}
    assert (await client.post("/api/v1/auth/signup", json=body, headers=HDR)).status_code == 201
    assert (await _user("logged@kjsindia.com")).status == "pending"


async def test_records_go_once_ever_and_new_people_are_safe(client, fake_firebase):
    """A second --apply after go-live must not delete real data."""
    await _setup(client)
    await _apply()
    await _lead()
    await make_user("real@kjsindia.com")
    r = await _apply()
    assert r["again"] and r["done"]
    assert await _count("leads") == 1
    real = await _user("real@kjsindia.com")
    assert real.status == "active" and uid_of("real@kjsindia.com") not in fake_firebase.deleted


async def test_a_failed_person_is_finished_by_a_second_run_without_touching_new_data(
    client, fake_firebase, monkeypatch
):
    await _setup(client)

    async def down(uid):
        raise AppError(503, "firebase_down", "Google is down")

    with monkeypatch.context() as m:
        m.setattr(firebase, "delete_user", down)
        r = await _apply()
    assert len(r["failed"]) == 3 and not r["done"]
    assert (await _user("quiet@kjsindia.com")).status == "disabled"  # can't add records meanwhile
    assert await _count("user_sessions") == 0
    await _lead()  # a real enquiry
    await make_user("real@kjsindia.com")
    assert (await _apply())["done"]
    assert await _user("quiet@kjsindia.com") is None
    assert await _count("leads") == 1 and (await _user("real@kjsindia.com")).status == "active"


async def test_records_are_all_or_nothing(client, fake_firebase, monkeypatch):
    await _setup(client)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(clean.audit_service, "record", boom)
    with pytest.raises(RuntimeError):
        await _apply()
    await _nothing_changed(fake_firebase)


async def test_nobody_can_write_while_it_counts_and_deletes(client, fake_firebase, monkeypatch):
    await _setup(client)
    seen = []
    real = clean.counts

    async def counting(db):
        async with AsyncSessionLocal() as other:  # another connection tries to add a row
            await other.execute(text("SET LOCAL lock_timeout = '200ms'"))
            try:
                await other.execute(text("UPDATE leads SET name = name"))
                seen.append("written")
            except Exception:
                seen.append("blocked")
            await other.rollback()
        return await real(db)

    c = (await clean.run(**QUIET))["counts"]
    monkeypatch.setattr(clean, "counts", counting)
    await clean.run(apply=True, site=c["site"], employees=c["employees"], records=c["records"], **QUIET)
    assert seen == ["written", "blocked"]  # the first look is free, the one that decides is locked


async def test_every_table_that_names_a_person_is_decided():
    """A new table with a link to users must be added to EMPTIED or to this list of kept ones."""
    kept = {
        "audit_log",
        "files",
        "users",
        "user_sessions",
        "activity_lines",
        "brand_partners",
        "hero_slides",
        "hero_stats",
        "site_texts",
        "job_titles",
        "site_sections",
        "client_packs",  # website builder content: kept, like the partner logos and hero
        "roles",
        "protected_permissions",  # the protected list: kept; names only who added a key (SET NULL)
        "config_overrides",  # job settings changed in the portal: kept; names only who set it (SET NULL)
        "ticket_settings",  # the super admin's ticket settings: kept (names only who last saved them, SET NULL)
        "screen_settings",  # what the office TV shows: kept (names only who last saved it, SET NULL)
        "bot_settings",  # KJS Bot's instructions and limits: kept (names only who last saved them, SET NULL)
        "screen_devices",  # connected office TVs: kept (names only who connected or switched one off, SET NULL)
        "screen_people",  # who shows on the office TV: kept (a person's row goes with them, CASCADE)
        "screen_events",  # the office TV's pop-ups: kept a week, then deleted (names a person, SET NULL)
        "leave_policies",  # HR's leave rules: kept; names only who made one (SET NULL)
        "leave_settings",  # the day balances start: kept; names only who set it (SET NULL)
        "job_settings",  # Background jobs on/off: kept; names only who last switched it (SET NULL)
    }  # the roles (Part 3) stay: they only name who made or last changed them (SET NULL)
    async with AsyncSessionLocal() as db:
        refs = set(
            (
                await db.scalars(
                    text(
                        "SELECT DISTINCT conrelid::regclass::text FROM pg_constraint "
                        "WHERE contype = 'f' AND confrelid = 'users'::regclass"
                    )
                )
            ).all()
        )
    assert refs - kept - set(clean.EMPTIED) == set()
    assert settings.PUBLIC_BASE_URL


async def test_the_test_go_live_date_goes_so_hr_can_pick_the_real_one(client, fake_firebase):
    from datetime import date

    from app.models.leave_ledger import LeaveSettings

    await _setup(client)
    async with AsyncSessionLocal() as db:
        await db.merge(LeaveSettings(id=1, go_live=date(2026, 1, 1), last_run={"day": "2026-01-02"}))
        await db.commit()
    assert (await _apply())["done"]
    async with AsyncSessionLocal() as db:
        row = await db.get(LeaveSettings, 1)
        assert row.go_live is None and row.last_run is None
