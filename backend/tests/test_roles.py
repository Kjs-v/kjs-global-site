"""Real roles (Part 3, uiRestructUpdate.md 7): the roles, who may change whom (the 7 rules), and the migration."""

import pytest
from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal, engine
from app.core.permissions import ADMIN_BASE, PERMISSIONS, effective_permissions
from app.models.user import User
from app.services import role_service
from tests.conftest import HDR, login, uid_of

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


async def role_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (await role_service.by_name(db, name)).id


async def everyone():
    ids = {}
    for email, role in [
        (SUPER, "Super admin"),
        (ADMIN, "Admin"),
        (ADMIN2, "Admin"),
        (HR, "HR"),
        (MANAGER, "Manager"),
        (STAFF, "Staff"),
    ]:
        ids[email] = await person(email, role)
    return ids


# ---------- Who has what ----------


async def test_each_role_has_its_permissions_and_me_names_the_role(client):
    await everyone()
    expect = {
        SUPER: set(PERMISSIONS),
        ADMIN: set(ADMIN_BASE),
        HR: {"staff.approve", "attendance.manage", "calendar.edit", "tasks.assign", "audit.view"},
        MANAGER: {
            "leads.view",
            "leads.view_all",
            "boards.manage",
            "assign.manage",
            "tasks.assign",
            "monitoring.view",
            "monitoring.approve",
        },
        STAFF: {"leads.view"},
    }
    names = {SUPER: "Super admin", ADMIN: "Admin", HR: "HR", MANAGER: "Manager", STAFF: "Staff"}
    for email, perms in expect.items():
        me = (await login(client, email)).json()
        assert set(me["permissions"]) == perms, email
        assert me["role_name"] == names[email]
        assert me["role"] == ("admin" if email in (SUPER, ADMIN) else "employee"), (
            "users.role follows the role"
        )


async def test_an_admin_role_gets_the_same_answers_as_an_old_admin(client):
    """Every current admin gets the same answers as before: the Admin role == the old admin rule."""
    await person(ADMIN, "Admin")
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == ADMIN))
    assert effective_permissions(u) == effective_permissions("admin", [])
    await login(client, ADMIN)
    for path in [
        "/api/v1/admin/users",
        "/api/v1/admin/stats",
        "/api/v1/admin/approvals",
        "/api/v1/admin/roles",
    ]:
        assert (await client.get(path)).status_code == 200, path


@pytest.mark.parametrize(
    "email,path",
    [
        (HR, "/api/v1/monitoring/live"),  # HR can't open monitoring
        (STAFF, "/api/v1/admin/users"),  # staff sees no admin route, even by typing the address
        (STAFF, "/api/v1/admin/roles"),
        (MANAGER, "/api/v1/admin/users"),  # a manager doesn't manage staff
    ],
)
async def test_a_role_without_the_permission_is_refused(client, email, path):
    await everyone()
    await login(client, email)
    assert (await client.get(path)).status_code == 403


async def test_a_manager_cannot_approve_staff(client):
    ids = await everyone()
    newbie = await person("new@kjsindia.com", "Staff", status="pending")
    await login(client, MANAGER)
    r = await client.post(f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": []})
    assert r.status_code == 403
    assert ids  # (everyone exists)


# ---------- Who may change whom (rules 2, 3, 4, 5) ----------


async def test_an_admin_cannot_change_another_admin_the_super_admin_or_themselves(client):
    ids = await everyone()
    await login(client, ADMIN)
    for target, code in [(ADMIN2, 403), (SUPER, 403), (ADMIN, 422)]:
        r = await client.post(
            f"/api/v1/admin/users/{ids[target]}/status", headers=HDR, json={"status": "disabled"}
        )
        assert r.status_code == code, (target, r.text)
        r = await client.put(
            f"/api/v1/admin/roles/people/{ids[target]}", headers=HDR, json={"role_id": await role_id("Staff")}
        )
        assert r.status_code == code, (target, r.text)
    # but staff below them: yes
    r = await client.post(
        f"/api/v1/admin/users/{ids[STAFF]}/status", headers=HDR, json={"status": "disabled"}
    )
    assert r.status_code == 200


async def test_nobody_gives_a_permission_they_dont_have(client):
    ids = await everyone()
    newbie = await person("new@kjsindia.com", "Staff", status="pending")
    await login(client, HR)  # HR approves sign-ups, but has no catalog.edit
    r = await client.post(
        f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": ["catalog.edit"]}
    )
    assert r.status_code == 403 and r.json()["details"]["not_yours"] == ["catalog.edit"]
    r = await client.post(
        f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": ["calendar.edit"]}
    )
    assert r.status_code == 200, "within HR's own access: fine (the default role isn't counted)"
    await login(client, ADMIN)
    r = await client.put(
        f"/api/v1/admin/users/{ids[STAFF]}/permissions", headers=HDR, json={"permissions": ["roles.manage"]}
    )
    assert r.status_code == 403, "an admin can't hand out roles.manage"
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[STAFF]}",
        headers=HDR,
        json={"role_id": await role_id("Super admin")},
    )
    assert r.status_code == 403, "nor the Super admin role"
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[STAFF]}", headers=HDR, json={"role_id": await role_id("Manager")}
    )
    assert r.status_code == 200 and r.json()["role_id"] == await role_id("Manager")


async def test_hr_cannot_change_a_manager_whose_access_is_not_below_theirs(client):
    ids = await everyone()
    await login(client, HR)  # HR and Manager have different permissions: neither is below the other
    r = await client.post(
        f"/api/v1/admin/users/{ids[MANAGER]}/status", headers=HDR, json={"status": "disabled"}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_below_you"


async def test_the_super_admin_changes_anyone_but_themselves(client):
    ids = await everyone()
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[ADMIN]}", headers=HDR, json={"role_id": await role_id("HR")}
    )
    assert r.status_code == 200
    me = (await login(client, ADMIN)).json()
    assert me["role_name"] == "HR" and me["role"] == "employee", "takes effect at once"
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[SUPER]}", headers=HDR, json={"role_id": await role_id("Admin")}
    )
    assert r.status_code == 422, "not themselves"


async def test_there_is_always_one_super_admin():
    await everyone()
    async with AsyncSessionLocal() as db:
        only = await db.scalar(select(User).where(User.email == SUPER))
        with pytest.raises(Exception) as e:
            await role_service.check_not_last_super_admin(db, only)
        assert getattr(e.value, "code", "") == "last_super_admin"
    # a second super admin: the first may now be demoted (by the second)
    await person("tech2@kjsindia.com", "Super admin")
    async with AsyncSessionLocal() as db:
        only = await db.scalar(select(User).where(User.email == SUPER))
        await role_service.check_not_last_super_admin(db, only)  # no error


# ---------- Roles themselves (rules 1, 6, 7) ----------


async def test_only_the_super_admin_manages_roles(client):
    await everyone()
    await login(client, ADMIN)
    assert (
        await client.post("/api/v1/admin/roles", headers=HDR, json={"name": "Packer", "permissions": []})
    ).status_code == 403
    await login(client, SUPER)
    r = await client.post(
        "/api/v1/admin/roles", headers=HDR, json={"name": "  Packer  ", "permissions": ["leads.view"]}
    )
    assert r.status_code == 201 and r.json()["name"] == "Packer"
    assert (
        await client.post("/api/v1/admin/roles", headers=HDR, json={"name": "packer", "permissions": []})
    ).status_code == 409
    r = await client.post(
        "/api/v1/admin/roles", headers=HDR, json={"name": "Boss", "permissions": ["roles.manage"]}
    )
    assert r.status_code == 422, "roles.manage belongs to the Super admin role only"
    r = await client.post("/api/v1/admin/roles", headers=HDR, json={"name": "X", "permissions": []})
    assert r.status_code == 422, "a name needs 2+ characters"
    async with AsyncSessionLocal() as db:
        actions = (await db.scalars(text("SELECT action FROM audit_log WHERE entity_type = 'role'"))).all()
    assert "role.created" in actions


async def test_the_super_admin_role_is_locked(client):
    await everyone()
    await login(client, SUPER)
    sid = await role_id("Super admin")
    r = await client.patch(f"/api/v1/admin/roles/{sid}", headers=HDR, json={"version": 1, "permissions": []})
    assert r.status_code == 422 and r.json()["code"] == "locked"
    assert (await client.delete(f"/api/v1/admin/roles/{sid}", headers=HDR)).status_code == 422


async def test_editing_a_role_changes_its_people_at_once(client):
    ids = await everyone()
    await login(client, SUPER)
    mid = await role_id("Manager")
    r = await client.patch(
        f"/api/v1/admin/roles/{mid}",
        headers=HDR,
        json={"version": 1, "permissions": ["leads.view", "catalog.edit"]},
    )
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["people"] == 1
    me = (await login(client, MANAGER)).json()
    assert set(me["permissions"]) == {"leads.view", "catalog.edit"}
    assert ids


async def test_two_people_saving_one_role_the_second_is_refused(client):
    await everyone()
    await login(client, SUPER)
    hid = await role_id("HR")
    first = await client.patch(
        f"/api/v1/admin/roles/{hid}", headers=HDR, json={"version": 1, "name": "People team"}
    )
    second = await client.patch(
        f"/api/v1/admin/roles/{hid}", headers=HDR, json={"version": 1, "permissions": []}
    )
    assert first.status_code == 200 and second.status_code == 409 and second.json()["code"] == "stale"


async def test_a_role_in_use_is_deleted_only_with_where_its_people_go(client):
    ids = await everyone()
    await login(client, SUPER)
    mid, sid = await role_id("Manager"), await role_id("Staff")
    r = await client.delete(f"/api/v1/admin/roles/{mid}", headers=HDR)
    assert r.status_code == 409 and r.json()["details"]["people"] == 1
    assert (await client.delete(f"/api/v1/admin/roles/{mid}?move_to={mid}", headers=HDR)).status_code == 422
    assert (await client.delete(f"/api/v1/admin/roles/{mid}?move_to={sid}", headers=HDR)).status_code == 204
    me = (await login(client, MANAGER)).json()
    assert me["role_name"] == "Staff" and me["permissions"] == ["leads.view"]
    await login(client, SUPER)
    assert (await client.delete(f"/api/v1/admin/roles/{sid}", headers=HDR)).status_code == 422, (
        "the default role stays"
    )
    assert ids


async def test_one_default_role_and_new_sign_ups_get_it(client):
    await everyone()
    await login(client, SUPER)
    hid = await role_id("HR")
    r = await client.patch(f"/api/v1/admin/roles/{hid}", headers=HDR, json={"version": 1, "is_default": True})
    assert r.status_code == 200 and r.json()["is_default"] is True
    roles = (await client.get("/api/v1/admin/roles")).json()
    assert [x["name"] for x in roles if x["is_default"]] == ["HR"]
    sid = await role_id("Staff")
    r = await client.patch(
        f"/api/v1/admin/roles/{sid}", headers=HDR, json={"version": 1, "is_default": False}
    )
    assert r.status_code == 200, "not the default any more: nothing to change"
    r = await client.patch(
        f"/api/v1/admin/roles/{hid}", headers=HDR, json={"version": 2, "is_default": False}
    )
    assert r.status_code == 422, "one role must stay the default"


# ---------- The migration (0044) ----------


def _migration():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0044_roles.py"
    spec = importlib.util.spec_from_file_location("m0044", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _run_fill(mod):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    def go(sync_conn):
        mod.op = Operations(MigrationContext.configure(sync_conn))
        mod.fill()

    async with engine.begin() as conn:
        await conn.run_sync(go)


async def _add(email: str, role: str = "employee"):
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                name=email,
                email=email,
                firebase_uid=uid_of(email),
                status="active",
                role=role,
                permissions=[],
            )
        )
        await db.commit()


async def test_the_migration_stops_without_the_super_admin_account_and_is_safe_to_run_again(monkeypatch):
    mod = _migration()
    monkeypatch.delenv("KJS_ROLES_ALLOW_NO_SUPER_ADMIN", raising=False)
    await _add("boss@kjsindia.com", role="admin")
    await _add("worker@kjsindia.com")
    with pytest.raises(RuntimeError, match="tech@kjsindia.com"):
        await _run_fill(mod)
    async with AsyncSessionLocal() as db:
        assert await db.scalar(text("SELECT count(*) FROM roles")) == 0, "stopped: nothing was changed"
    await _add("tech@kjsindia.com", role="admin")
    await _run_fill(mod)
    await _run_fill(mod)  # again: no change
    async with AsyncSessionLocal() as db:
        assert await db.scalar(text("SELECT count(*) FROM roles")) == 5
        got = dict(
            (
                await db.execute(text("SELECT u.email, r.name FROM users u JOIN roles r ON r.id = u.role_id"))
            ).all()
        )
        boss = await db.scalar(select(User).where(User.email == "boss@kjsindia.com"))
    assert got == {
        "tech@kjsindia.com": "Super admin",
        "boss@kjsindia.com": "Admin",
        "worker@kjsindia.com": "Staff",
    }
    # 0044's Admin list is frozen; permissions added since reach the Admin role in their own migration (0047: people)
    from tests.test_people_base import _migration as people_migration
    from tests.test_people_base import _run as run_step

    await run_step(people_migration(), "give_admin_role_keys")
    async with AsyncSessionLocal() as db:
        boss = await db.scalar(select(User).where(User.email == "boss@kjsindia.com"))
    assert effective_permissions(boss) == effective_permissions("admin", []), (
        "an old admin keeps exactly their access"
    )


# ---------- Review pass 1 ----------


async def test_hr_manages_staff_although_hr_has_no_leads_view(client):
    """leads.view (what every account starts with) doesn't count in 'below you' or 'give': HR (no leads.view) can still
    switch off a Staff member and give someone the Staff role."""
    ids = await everyone()
    newbie = await person("new@kjsindia.com", "Staff", status="pending")
    await login(client, HR)
    r = await client.put(
        f"/api/v1/admin/roles/people/{newbie}", headers=HDR, json={"role_id": await role_id("Staff")}
    )
    assert r.status_code == 200, r.text  # a sign-up's role: HR may (an active person's: admins only)
    r = await client.post(
        f"/api/v1/admin/users/{ids[STAFF]}/status", headers=HDR, json={"status": "disabled"}
    )
    assert r.status_code == 200, r.text


async def test_roles_manage_never_comes_as_a_personal_extra(client):
    ids = await everyone()
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/users/{ids[STAFF]}/permissions", headers=HDR, json={"permissions": ["roles.manage"]}
    )
    assert r.status_code == 403, "not even from the super admin: only the Super admin role gives it"


async def test_an_approver_cannot_approve_someone_into_a_role_above_them(client):
    await everyone()
    await login(client, SUPER)
    aid = await role_id("Admin")
    assert (
        await client.patch(f"/api/v1/admin/roles/{aid}", headers=HDR, json={"version": 1, "is_default": True})
    ).status_code == 200
    newbie = await person(
        "new@kjsindia.com", "Admin", status="pending"
    )  # signed up while Admin was the default
    await login(client, HR)
    r = await client.post(f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": []})
    assert r.status_code == 403, "the role itself is checked at approval too"


async def test_a_role_without_leads_view_takes_it_away(client):
    """An approved person's extras don't quietly keep leads.view after their role drops it."""
    newbie = await person("new@kjsindia.com", "Staff", status="pending")
    await everyone()
    await login(client, ADMIN)
    assert (
        await client.post(f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": []})
    ).status_code == 200
    await login(client, SUPER)
    sid = await role_id("Staff")
    assert (
        await client.patch(
            f"/api/v1/admin/roles/{sid}", headers=HDR, json={"version": 1, "permissions": ["calendar.edit"]}
        )
    ).status_code == 200
    me = (await login(client, "new@kjsindia.com")).json()
    assert me["permissions"] == ["calendar.edit"]


async def test_the_migration_needs_an_active_super_admin_account(monkeypatch):
    mod = _migration()
    monkeypatch.delenv("KJS_ROLES_ALLOW_NO_SUPER_ADMIN", raising=False)
    await _add("boss@kjsindia.com", role="admin")
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                name="t",
                email="tech@kjsindia.com",
                firebase_uid=uid_of("tech@kjsindia.com"),
                status="disabled",
                role="admin",
                permissions=[],
            )
        )
        await db.commit()
    with pytest.raises(RuntimeError, match="active"):
        await _run_fill(mod)


async def test_the_migration_drops_the_copied_leads_view_from_extras(monkeypatch):
    mod = _migration()
    await _add("tech@kjsindia.com", role="admin")
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                name="w",
                email="w@kjsindia.com",
                firebase_uid=uid_of("w@kjsindia.com"),
                status="active",
                role="employee",
                permissions=["leads.view", "calendar.edit"],
            )
        )
        await db.commit()
    await _run_fill(mod)
    async with AsyncSessionLocal() as db:
        w = await db.scalar(select(User).where(User.email == "w@kjsindia.com"))
    assert w.permissions == ["calendar.edit"], "leads.view now comes from the Staff role"
    assert effective_permissions(w) == {"leads.view", "calendar.edit"}, "same access as before"


# ---------- Review pass 2 ----------


async def test_the_form_admin_choice_never_makes_a_half_admin_when_the_admin_role_is_renamed(client):
    ids = await everyone()
    await login(client, SUPER)
    aid = await role_id("Admin")
    assert (
        await client.patch(
            f"/api/v1/admin/roles/{aid}", headers=HDR, json={"version": 1, "name": "Administrator"}
        )
    ).status_code == 200
    r = await client.patch(f"/api/v1/admin/users/{ids[STAFF]}", headers=HDR, json={"role": "admin"})
    assert r.status_code == 409 and r.json()["code"] == "use_role_picker", r.text
    me = (await login(client, STAFF)).json()
    assert me["role"] == "employee" and me["role_name"] == "Staff", "nothing changed"


async def test_a_waiting_sign_up_with_a_role_above_you_is_not_yours_to_reject(client):
    await everyone()
    await login(client, SUPER)
    aid = await role_id("Admin")
    assert (
        await client.patch(f"/api/v1/admin/roles/{aid}", headers=HDR, json={"version": 1, "is_default": True})
    ).status_code == 200
    newbie = await person("new@kjsindia.com", "Admin", status="pending")
    await login(client, HR)
    r = await client.post(
        f"/api/v1/admin/users/{newbie}/reject", headers=HDR, json={"reason": "Not a member of our team"}
    )
    assert r.status_code == 403


async def test_hr_approves_with_the_usual_leads_view_tick(client):
    await everyone()
    newbie = await person("new@kjsindia.com", "Staff", status="pending")
    await login(client, HR)
    r = await client.post(
        f"/api/v1/admin/users/{newbie}/approve", headers=HDR, json={"permissions": ["leads.view"]}
    )
    assert r.status_code == 200, r.text


# ---------- Review pass 3 ----------


async def test_the_super_admin_role_always_has_every_permission_even_new_ones(monkeypatch):
    """A permission added to the code later reaches the Super admin role (it means "everything"); and a new permission
    doesn't turn Admin and Super admin people into "employee" in users.role."""
    from app.core import permissions as P

    await everyone()
    monkeypatch.setitem(P.PERMISSIONS, "reports.view", "A new permission")
    async with AsyncSessionLocal() as db:
        await role_service.sync_locked_role(db)
        await db.commit()
        tech = await db.scalar(select(User).where(User.email == SUPER))
        admin = await db.scalar(select(User).where(User.email == ADMIN))
    assert "reports.view" in effective_permissions(tech)
    assert tech.role == "admin" and admin.role == "admin", (
        "users.role doesn't flip when a permission is added"
    )


async def test_tech_becomes_super_admin_at_login_when_nobody_is(client):
    """A new install whose first admin isn't tech@, or tech@ made as Staff: tech@ logging in gets Super admin when
    there is no active super admin; never when there already is one."""
    await person(ADMIN, "Admin")
    await person(SUPER, "Staff")  # tech@ made the ordinary way
    me = (await login(client, SUPER)).json()
    assert me["role_name"] == "Super admin" and "roles.manage" in me["permissions"]
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        other = User(
            name="t2",
            email="other@kjsindia.com",
            firebase_uid=uid_of("other@kjsindia.com"),
            status="active",
            permissions=[],
        )
        role_service.apply_role(other, await role_service.by_name(db, "Staff"))
        db.add(other)
        await db.commit()
    me = (await login(client, "other@kjsindia.com")).json()
    assert me["role_name"] == "Staff", "only tech@, and only when nobody is super admin"


async def test_creating_an_account_refused_by_the_role_leaves_no_firebase_login(client, monkeypatch):
    from app.core import firebase

    made = []

    async def fake_create(email, password, name):
        made.append(email)
        return "uid-" + email

    monkeypatch.setattr(firebase, "create_user", fake_create)
    await everyone()
    await login(client, SUPER)
    aid = await role_id("Admin")
    assert (
        await client.patch(
            f"/api/v1/admin/roles/{aid}", headers=HDR, json={"version": 1, "name": "Administrator"}
        )
    ).status_code == 200
    r = await client.post(
        "/api/v1/admin/users",
        headers=HDR,
        json={
            "name": "New Person",
            "email": "newp@kjsindia.com",
            "phone": "9876543210",
            "employee_code": "E900",
            "branch": "Sales",
            "role": "admin",
        },
    )
    assert r.status_code == 409 and r.json()["code"] == "no_admin_role", r.text
    assert made == [], "refused before any Firebase login was made"


async def test_the_migration_rollback_keeps_each_persons_access():
    """downgrade(): the role's permissions go back into each person's own list (the old rule then gives the same
    access), so a rollback after people got HR or Manager doesn't take their access away."""
    mod = _migration()
    hr = await person(HR, "HR")
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    def merge(sync_conn):
        mod.op = Operations(MigrationContext.configure(sync_conn))
        mod.give_back_role_permissions()

    async with engine.begin() as conn:
        await conn.run_sync(merge)
    async with AsyncSessionLocal() as db:
        u = await db.get(User, hr)
    assert set(effective_permissions("employee", u.permissions)) == {
        "leads.view",
        "staff.approve",
        "attendance.manage",
        "calendar.edit",
        "tasks.assign",
        "audit.view",
    }


# ---------- Decision 18: giving a role equal to your own needs roles.give_equal ----------


async def test_equal_roles_need_the_give_equal_tick(client):
    ids = await everyone()
    hr2 = await person("hr2@kjsindia.com", "HR", extras=["roles.give_equal"])
    newbie = await person(
        "new@kjsindia.com", "Staff", status="pending"
    )  # the tick is for approvals (decision 18)
    await login(client, HR)  # HR without the tick: only roles below their own
    r = await client.put(
        f"/api/v1/admin/roles/people/{newbie}", headers=HDR, json={"role_id": await role_id("HR")}
    )
    assert r.status_code == 403 and r.json()["code"] == "equal_role", r.text
    await login(client, "hr2@kjsindia.com")  # HR with the tick: may give HR
    r = await client.put(
        f"/api/v1/admin/roles/people/{newbie}", headers=HDR, json={"role_id": await role_id("HR")}
    )
    assert r.status_code == 200, r.text
    assert hr2 and ids


async def test_the_admin_role_has_the_tick_so_admins_still_make_admins(client):
    ids = await everyone()
    await login(client, ADMIN)
    me = (await client.get("/api/v1/auth/me")).json()
    assert "roles.give_equal" in me["permissions"]
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[STAFF]}", headers=HDR, json={"role_id": await role_id("Admin")}
    )
    assert r.status_code == 200, r.text


async def test_the_tick_is_offered_on_the_approval_form(client):
    await everyone()
    await login(client, ADMIN)
    perms = (await client.get("/api/v1/admin/permissions")).json()
    keys = {p["key"] for p in perms} if isinstance(perms, list) else set(perms)
    assert "roles.give_equal" in keys


# ---------- Review of decision 18's addition ----------


async def test_hr_cannot_change_an_active_persons_role(client):
    """Changing an existing account is an admin's job (as on every other route); HR approves sign-ups only."""
    ids = await everyone()
    await login(client, SUPER)  # a role well within HR's own access
    helper = (
        await client.post(
            "/api/v1/admin/roles", headers=HDR, json={"name": "Helper", "permissions": ["calendar.edit"]}
        )
    ).json()
    await login(client, HR)
    r = await client.put(
        f"/api/v1/admin/roles/people/{ids[STAFF]}", headers=HDR, json={"role_id": helper["id"]}
    )
    assert r.status_code == 403 and r.json()["code"] == "admins_only", r.text


async def test_unticking_an_admin_core_permission_on_the_admin_role_is_refused(client):
    await everyone()
    await login(client, SUPER)
    aid = await role_id("Admin")
    roles = {r["id"]: r for r in (await client.get("/api/v1/admin/roles")).json()}
    perms = [p for p in roles[aid]["permissions"] if p != "insights.view"]
    r = await client.patch(
        f"/api/v1/admin/roles/{aid}", headers=HDR, json={"version": 1, "permissions": perms}
    )
    assert r.status_code == 422 and r.json()["code"] == "would_drop_admins", r.text


async def test_a_new_role_clears_the_persons_extra_ticks(client):
    ids = await everyone()
    demoted = await person("hrx@kjsindia.com", "HR", extras=["leads.view_all"])
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/roles/people/{demoted}", headers=HDR, json={"role_id": await role_id("Staff")}
    )
    assert r.status_code == 200
    me = (await login(client, "hrx@kjsindia.com")).json()
    assert me["permissions"] == ["leads.view"], "the old role's extras don't come along"
    assert ids


async def test_tech_is_not_made_super_admin_again_once_someone_has_been(client):
    """First setup only: a super admin who was switched off (someone has held the role) isn't replaced by tech@
    quietly at login."""
    await person("boss@kjsindia.com", "Super admin", status="disabled")
    await person(SUPER, "Staff")
    me = (await login(client, SUPER)).json()
    assert me["role_name"] == "Staff"


async def test_an_admin_cannot_change_a_super_admins_photo(client):
    ids = await everyone()
    await login(client, ADMIN)
    from tests.conftest import real_png

    r = await client.post(
        "/api/v1/files",
        headers=HDR,
        data={"owner_type": "user", "owner_id": str(ids[SUPER])},
        files={"file": ("me.png", real_png(), "image/png")},
    )
    assert r.status_code == 403
