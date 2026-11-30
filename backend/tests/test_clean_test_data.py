"""app/clean_test_data.py: every record and every employee goes, admins and the website stay."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app import clean_test_data as clean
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
        lead = Lead(source="enquiry_form", name="Buyer", consent=True, consent_at=datetime.now(timezone.utc),
                    status="new", assigned_to=quiet.id)
        db.add(lead)
        await db.flush()
        db.add(LeadNote(lead_id=lead.id, user_id=quiet.id, kind="note", text="x"))
        db.add(Notification(user_id=admin.id, kind="x", title="t"))
        for owner_type, owner_id in (("lead", str(lead.id)), ("user", str(quiet.id)), ("user", str(admin.id)), ("product", "p")):
            db.add(StoredFile(key=f"{owner_type}/{owner_id}", name="f.png", content_type="image/png", size=1, sha256="0" * 64,
                              owner_type=owner_type, owner_id=owner_id))
        await db.commit()
        await att.check_in(db, await db.merge(quiet))


async def _apply(**over) -> dict:
    c = (await clean.run(**QUIET))["counts"]
    args = {"db_name": c["db"], "employees": c["employees"], "leads": c["leads"]} | over
    return await clean.run(apply=True, **args, **QUIET)


async def test_check_only_changes_nothing(client, fake_firebase):
    await _setup(client)
    r = await clean.run(**QUIET)
    assert (r["counts"]["employees"], r["counts"]["leads"], r["done"]) == (3, 1, False)
    assert r["counts"]["files"] == 2  # the lead's and the employee's; never the admin's or the product's
    assert await _count("leads") == 1 and await _count("users") == 4 and fake_firebase.deleted == []


@pytest.mark.parametrize("over", [{"db_name": "other"}, {"db_name": ""}, {"employees": 2}, {"employees": None}, {"leads": 0}])
async def test_a_wrong_name_or_count_stops_it(client, fake_firebase, over):
    await _setup(client)
    r = await _apply(**over)
    assert r["failed"] == ["mismatch"]
    assert await _count("leads") == 1 and await _count("users") == 4 and fake_firebase.deleted == []


async def test_without_an_active_admin_nothing_happens(client, fake_firebase):
    await make_user("e@kjsindia.com")
    assert (await _apply())["failed"] == ["no admin"]
    assert await _count("users") == 1 and fake_firebase.deleted == []


async def test_apply_removes_records_and_employees_and_keeps_the_rest(client, fake_firebase):
    await _setup(client)
    audit_before, categories = await _count("audit_log"), await _count("categories")
    r = await _apply()
    assert r["done"] and r["failed"] == []
    for t in (await clean.run(**QUIET))["counts"]["tables"]:
        assert await _count(t) == 0, t
    assert await _count("categories") == categories and await _count("audit_log") > audit_before
    assert set(fake_firebase.deleted) == {uid_of(f"{n}@kjsindia.com") for n in ("logged", "quiet", "boss")}
    admin = await _user("admin@kjsindia.com")
    assert admin.status == "active" and admin.reporting_to is None
    async with AsyncSessionLocal() as db:
        left = (await db.scalars(select(User).where(User.role != "admin"))).all()
        files = {(f.owner_type, f.deleted_at is not None) for f in (await db.scalars(select(StoredFile))).all()}
    assert [u.name for u in left] == ["Removed user"] * 2  # logged in / checked in: the activity log names them
    assert r["counts"]["in_log"] == 2
    assert left[0].email.endswith("@invalid") and left[0].phone is None and left[0].firebase_uid is None
    assert ("lead", True) in files and ("product", False) in files and ("user", False) in files and ("user", True) in files


async def test_the_admin_still_works_and_the_same_email_signs_up_again(client, fake_firebase):
    await _setup(client)
    await _apply()
    await login(client, "admin@kjsindia.com")
    body = {"id_token": id_token("logged@kjsindia.com"), "name": "Real Person", "phone": "+91 98765 43210"}
    assert (await client.post("/api/v1/auth/signup", json=body, headers=HDR)).status_code == 201
    assert (await _user("logged@kjsindia.com")).status == "pending"


async def test_running_it_again_is_safe(client, fake_firebase):
    await _setup(client)
    await _apply()
    r = await _apply()
    assert r["done"] and await _count("users") == 3  # the admin and the rows the activity log needs


async def test_a_firebase_failure_is_reported_and_a_second_run_finishes(client, fake_firebase, monkeypatch):
    await _setup(client)
    from app.core import firebase

    async def down(uid):
        raise AppError(503, "firebase_down", "Google is down")
    with monkeypatch.context() as m:
        m.setattr(firebase, "delete_user", down)
        r = await _apply()
    assert len(r["failed"]) == 3 and not r["done"]
    assert (await _user("quiet@kjsindia.com")).status == "active"  # left as they were
    assert (await _apply())["done"]


async def test_records_are_all_or_nothing(client, fake_firebase, monkeypatch):
    await _setup(client)

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(clean.audit_service, "record", boom)
    with pytest.raises(RuntimeError):
        await _apply()
    assert await _count("leads") == 1 and await _count("attendance") == 1 and fake_firebase.deleted == []


async def test_every_table_that_names_a_person_is_decided():
    """A new table with a link to users must be added to EMPTIED or to this list of kept ones."""
    kept = {"audit_log", "files", "users", "user_sessions", "activity_lines", "brand_partners", "hero_slides", "hero_stats",
            "site_texts", "job_titles", "harvest_sources"}
    async with AsyncSessionLocal() as db:
        refs = set((await db.scalars(text("SELECT DISTINCT conrelid::regclass::text FROM pg_constraint "
                                          "WHERE contype = 'f' AND confrelid = 'users'::regclass"))).all())
    assert refs - kept - set(clean.EMPTIED) == set()
