"""People, step 1 (the Employees window on the attendance page): its settings (people.ini), its switch (modules.ini),
its 2 permissions, the date-of-birth column, and migration 0047 (the Admin role gets the 2 keys)."""

import importlib.util
import logging
import os
import time
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import ini, ini_models
from app.core.database import AsyncSessionLocal, engine
from app.core.modules import AREAS
from app.core.permissions import ADMIN_BASE, PERMISSIONS, effective_permissions
from app.models.role import Role
from app.models.user import User
from app.services import role_service
from tests.conftest import HDR, login, make_user, uid_of

KEYS = {"people.view", "people.manage"}


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    """The ini files from an empty folder (defaults), for tests that write their own."""
    for a in AREAS:  # these tests read the file itself, not conftest's "all on"
        monkeypatch.delenv(f"KJS__MODULES__{a.upper()}", raising=False)
    monkeypatch.setattr(ini, "CONFIG_DIR", tmp_path)
    ini.reload_now()
    yield tmp_path
    monkeypatch.undo()
    ini.reload_now()


def write(path, text):
    path.write_text(text, encoding="utf-8")
    t = time.time() + 1  # the modified-time must change even on fast file systems
    os.utime(path, (t, t))


# ---------- people.ini ----------


def test_defaults(config_dir):
    p = ini.cfg().people
    assert p.departments == ["HR", "Sales", "Operations", "Accounts", "IT"]
    assert (p.birthday_days, p.name_max) == (30, 40)


def test_the_repo_file_gives_the_defaults(monkeypatch):
    for key in [k for k in os.environ if k.startswith(ini.ENV_PREFIX)]:
        monkeypatch.delenv(key)
    monkeypatch.setattr(ini, "CONFIG_DIR", Path(__file__).resolve().parents[2] / "config")
    assert ini.reload_now().people == ini_models.PeopleIni()
    monkeypatch.undo()
    ini.reload_now()


def test_departments_are_trimmed(config_dir):
    write(config_dir / "people.ini", "[people]\ndepartments = Sales ,  Quality   Control,IT, \n")
    assert ini.reload_now().people.departments == [
        "Sales",
        "Quality Control",
        "IT",
    ]  # inner spaces squeezed too


@pytest.mark.parametrize(
    "text",
    [
        "departments = Sales, sales",  # the same name twice (letter case doesn't count)
        "departments = Quality Control, Quality  Control",  # the same name twice (an extra space doesn't count)
        "departments = ,",  # none at all
        "departments = " + "x" * 41,  # longer than name_max (40)
        "birthday_days = 6",  # below 7
        "birthday_days = 91",  # above 90
        "name_max = 81",  # longer than users.branch holds
        "birthday_soon_days = 0",  # below 1
        "birthday_soon_days = 31",  # above 30
    ],
)
def test_a_bad_value_is_refused_and_the_last_good_values_stay(config_dir, caplog, text):
    write(config_dir / "people.ini", "[people]\nbirthday_days = 45\n")
    assert ini.reload_now().people.birthday_days == 45
    write(config_dir / "people.ini", f"[people]\n{text}\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        p = ini.reload_now().people
    assert p.birthday_days == 45 and p.departments == ini_models.PeopleIni().departments  # the last good file
    assert "people" in ini.REFUSED


def test_a_longer_name_max_allows_a_longer_name(config_dir):
    write(config_dir / "people.ini", "[people]\nname_max = 50\ndepartments = " + "x" * 45 + "\n")
    assert ini.reload_now().people.departments == ["x" * 45]


# ---------- The switch (modules.ini) ----------


def test_off_when_the_line_is_missing(config_dir):
    assert ini.cfg().modules.people == "off"


def test_people_needs_attendance(config_dir, caplog):
    write(config_dir / "modules.ini", "[modules]\nbatches = off\npeople = on\nattendance = admin\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        c = ini.reload_now().modules
    assert (c.people, c.attendance) == ("off", "on")  # refused: defaults kept
    assert any("people = on needs attendance" in getattr(r, "reason", "") for r in caplog.records)
    write(config_dir / "modules.ini", "[modules]\nbatches = off\npeople = admin\nattendance = admin\n")
    assert ini.reload_now().modules.people == "admin"  # same level is fine


async def test_me_lists_the_area(client):
    await make_user("e@kjsindia.com")
    me = (await login(client, "e@kjsindia.com")).json()
    assert me["modules"]["people"] is True  # conftest switches every area on


# ---------- The 2 permissions ----------


def test_the_keys_exist_and_admins_have_them():
    assert KEYS <= set(PERMISSIONS)
    assert KEYS <= ADMIN_BASE  # the Admin role and old admin accounts (no role yet)
    assert KEYS <= effective_permissions("admin")
    assert not KEYS & effective_permissions("employee")  # staff only when ticked


async def test_the_ticks_are_offered_on_the_permissions_box(client):
    await make_user("admin@kjsindia.com", role="admin")
    await login(client, "admin@kjsindia.com")
    r = await client.get("/api/v1/admin/permissions")
    assert r.status_code == 200, r.text
    assert KEYS <= {p["key"] for p in r.json()}


async def test_an_admin_can_tick_them_for_an_employee(client):
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        uid = await db.scalar(select(User.id).where(User.email == "e@kjsindia.com"))
    await login(client, "admin@kjsindia.com")
    r = await client.put(
        f"/api/v1/admin/users/{uid}/permissions",
        headers=HDR,
        json={"permissions": ["people.view", "people.manage"]},
    )
    assert r.status_code == 200, r.text
    me = (await login(client, "e@kjsindia.com")).json()
    assert KEYS <= set(me["permissions"])


async def test_the_starting_admin_role_has_them_and_staff_does_not():
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        await db.commit()
        admin, staff = await role_service.by_name(db, "Admin"), await role_service.by_name(db, "Staff")
    assert KEYS <= set(admin.permissions)
    assert not KEYS & set(staff.permissions)


# ---------- users.date_of_birth ----------


async def test_date_of_birth_is_stored_and_empty_by_default():
    await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "e@kjsindia.com"))
        assert u.date_of_birth is None
        u.date_of_birth = date(1996, 2, 29)
        await db.commit()
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(User.date_of_birth).where(User.email == "e@kjsindia.com")) == date(
            1996, 2, 29
        )


async def test_the_user_form_sets_and_clears_the_date_of_birth(client):
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "e@kjsindia.com"))
        u.name, u.phone, u.employee_code, u.branch = (
            "Emp One",
            "+919876543210",
            "E-1",
            "HR",
        )  # a complete form
        await db.commit()
        uid = u.id
    await login(client, "admin@kjsindia.com")
    r = await client.patch(f"/api/v1/admin/users/{uid}", headers=HDR, json={"date_of_birth": "1996-02-29"})
    assert r.status_code == 200, r.text
    assert r.json()["date_of_birth"] == "1996-02-29"
    for bad in ("1899-12-31", "2999-01-01", "not-a-date"):  # never before 1900, never in the future
        r = await client.patch(f"/api/v1/admin/users/{uid}", headers=HDR, json={"date_of_birth": bad})
        assert r.status_code == 422, bad
    r = await client.patch(f"/api/v1/admin/users/{uid}", headers=HDR, json={"date_of_birth": None})
    assert r.status_code == 200 and r.json()["date_of_birth"] is None


# ---------- Migration 0047: the Admin role in a live database gets the keys ----------


def _migration():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0047_people.py"
    spec = importlib.util.spec_from_file_location("m0047", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _run(mod, step: str):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    def go(sync_conn):
        mod.op = Operations(MigrationContext.configure(sync_conn))
        getattr(mod, step)()

    async with engine.begin() as conn:
        await conn.run_sync(go)


async def _admin_role_as_before_0047() -> tuple[int, int]:
    """The live database today: an Admin role (and its person) without the 2 keys. Returns (role id, user id)."""
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        role = await role_service.by_name(db, "Admin")
        role.permissions = sorted(set(role.permissions) - KEYS)
        u = User(
            name="admin",
            email="admin@kjsindia.com",
            firebase_uid=uid_of("admin@kjsindia.com"),
            status="active",
            permissions=[],
        )
        role_service.apply_role(u, role)
        db.add(u)
        await db.commit()
        return role.id, u.id


async def _state(role_id: int, user_id: int):
    async with AsyncSessionLocal() as db:
        role, u = await db.get(Role, role_id), await db.get(User, user_id)
        return set(role.permissions), role.version, u


async def test_the_migration_gives_the_admin_role_and_its_people_the_keys_once():
    mod = _migration()
    role_id, user_id = await _admin_role_as_before_0047()
    perms, version, u = await _state(role_id, user_id)
    assert not KEYS & perms and not KEYS & set(u.role_permissions)

    await _run(mod, "give_admin_role_keys")
    perms, version2, u = await _state(role_id, user_id)
    assert KEYS <= perms and version2 > version
    assert u.role_permissions == sorted(perms)  # the person's copy, sorted as apply_role makes it
    assert KEYS <= effective_permissions(u)

    await _run(mod, "give_admin_role_keys")  # safe to run again: nothing changes
    perms3, version3, _ = await _state(role_id, user_id)
    assert (perms3, version3) == (perms, version2)


async def test_the_migration_leaves_other_roles_alone():
    mod = _migration()
    await _admin_role_as_before_0047()
    async with AsyncSessionLocal() as db:
        before = {
            r.name: (sorted(r.permissions), r.version)
            for r in (await db.scalars(select(Role))).all()
            if r.name != "Admin"
        }
    await _run(mod, "give_admin_role_keys")
    async with AsyncSessionLocal() as db:
        after = {
            r.name: (sorted(r.permissions), r.version)
            for r in (await db.scalars(select(Role))).all()
            if r.name != "Admin"
        }
    assert after == before


async def test_the_rollback_takes_the_keys_from_roles_and_people():
    mod = _migration()
    role_id, user_id = await _admin_role_as_before_0047()
    await _run(mod, "give_admin_role_keys")
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        u.permissions = ["people.view", "tasks.assign"]  # an own extra tick too
        await db.commit()
    await _run(mod, "take_keys_back")
    perms, _, u = await _state(role_id, user_id)
    assert not KEYS & perms and not KEYS & set(u.role_permissions)
    assert u.permissions == ["tasks.assign"]  # the other tick stays
