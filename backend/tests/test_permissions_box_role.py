"""The Permissions box (Employees > edit) shows what a person's role gives: role_permissions on the admin user rows.

Their extras (`permissions`) stay separate: saving extras never copies the role's ones in, and a role change still
clears the extras."""

from tests.conftest import HDR, login
from tests.helpers.roles import HR, STAFF, SUPER, person
from tests.test_roles import role_id

HR_PERMS = {"staff.approve", "attendance.manage", "calendar.edit", "tasks.assign", "audit.view"}


async def _row(client, uid: int) -> dict:
    r = await client.get("/api/v1/admin/users", headers=HDR)
    assert r.status_code == 200
    return next(u for u in r.json() if u["id"] == uid)


async def test_the_user_row_carries_the_roles_permissions_apart_from_the_extras(client):
    await person(SUPER, "Super admin")
    hr = await person(HR, "HR")
    await login(client, SUPER)
    row = await _row(client, hr)
    assert set(row["role_permissions"]) == HR_PERMS
    assert row["permissions"] == [], "no extras: the role's ones are not shown as extras"


async def test_saving_extras_never_saves_the_roles_permissions(client):
    await person(SUPER, "Super admin")
    hr = await person(HR, "HR")
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/users/{hr}/permissions", headers=HDR, json={"permissions": ["boards.manage"]}
    )
    assert r.status_code == 200
    assert r.json()["permissions"] == ["boards.manage"]
    assert set(r.json()["role_permissions"]) == HR_PERMS
    row = await _row(client, hr)
    assert row["permissions"] == ["boards.manage"], "only the extra was saved"
    me = (await login(client, HR)).json()
    assert set(me["permissions"]) == HR_PERMS | {"boards.manage"}, "access = role + extras"


async def test_a_role_change_clears_the_extras_and_shows_the_new_roles_permissions(client):
    await person(SUPER, "Super admin")
    hr = await person(HR, "HR", extras=["boards.manage"])
    await login(client, SUPER)
    r = await client.put(
        f"/api/v1/admin/roles/people/{hr}", headers=HDR, json={"role_id": await role_id("Staff")}
    )
    assert r.status_code == 200
    assert r.json()["permissions"] == [], "the extras went with the old role"
    assert r.json()["role_permissions"] == ["leads.view"]


async def test_staff_cannot_read_anyones_role_permissions(client):
    await person(SUPER, "Super admin")
    await person(HR, "HR")
    await person(STAFF, "Staff")
    await login(client, STAFF)
    assert (await client.get("/api/v1/admin/users", headers=HDR)).status_code == 403
