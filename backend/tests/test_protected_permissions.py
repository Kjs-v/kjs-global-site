"""Protected permissions (plan F): the super admin's list; only the super admin or a trusted admin who has it gives
or removes one; having one never makes you senior; nobody else sees the list."""

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.permissions import ADMIN_BASE, protected
from app.models.audit import AuditLog
from app.models.role import Role
from app.models.user import User
from tests.conftest import HDR, login
from tests.helpers.roles import ADMIN, SUPER, person

TRUSTED, EMP = "trusted@kjsindia.com", "emp@kjsindia.com"
MAIN = sorted(ADMIN_BASE | {"permissions.give_protected", "jobs.manage"})  # "Main admin": no leads.assign


async def _setup():
    await person(SUPER, "Super admin")
    await person(ADMIN, "Admin")
    async with AsyncSessionLocal() as db:
        db.add(Role(name="Main admin", permissions=MAIN, is_locked=False, is_default=False))
        await db.commit()
    await person(TRUSTED, "Main admin")
    return await person(EMP, "Staff")


async def _extras(email):
    async with AsyncSessionLocal() as db:
        return (await db.scalar(select(User).where(User.email == email))).permissions


def _put(uid, perms):
    return f"/api/v1/admin/users/{uid}/permissions", {"permissions": perms}


async def test_the_list_is_the_super_admins_only(client):
    await _setup()
    for who in (ADMIN, TRUSTED):
        await login(client, who)
        assert (await client.get("/api/v1/admin/protected-permissions")).status_code == 403
        r = await client.put(
            "/api/v1/admin/protected-permissions/staff.approve", json={"protected": True}, headers=HDR
        )
        assert r.status_code == 403
    await login(client, SUPER)
    rows = {r["key"]: r for r in (await client.get("/api/v1/admin/protected-permissions")).json()}
    assert {k for k, r in rows.items() if r["protected"]} >= {"jobs.manage", "leads.assign", "leads.download"}
    assert rows["permissions.give_protected"]["fixed"] and rows["roles.manage"]["fixed"]


async def test_fixed_and_unknown_keys_are_refused(client):
    await _setup()
    await login(client, SUPER)
    url = "/api/v1/admin/protected-permissions"
    assert (
        await client.put(f"{url}/roles.manage", json={"protected": False}, headers=HDR)
    ).status_code == 422
    assert (
        await client.put(f"{url}/permissions.give_protected", json={"protected": False}, headers=HDR)
    ).status_code == 422
    assert (await client.put(f"{url}/no.such", json={"protected": True}, headers=HDR)).status_code == 422


async def test_protecting_a_key_takes_it_from_nobody_and_is_logged(client):
    emp = await _setup()
    await login(client, SUPER)
    url, body = _put(emp, ["catalog.edit"])
    assert (await client.put(url, json=body, headers=HDR)).status_code == 200
    r = await client.put(
        "/api/v1/admin/protected-permissions/catalog.edit", json={"protected": True}, headers=HDR
    )
    assert r.status_code == 200 and "catalog.edit" in protected()
    assert await _extras(EMP) == ["catalog.edit"]  # still has it
    async with AsyncSessionLocal() as db:
        log = (
            await db.scalars(select(AuditLog).where(AuditLog.action == "permissions.protected_changed"))
        ).one()
    assert log.entity_id == "catalog.edit" and log.after == {"protected": True}


async def test_a_trusted_admin_gives_what_they_have_a_plain_admin_cant(client):
    emp = await _setup()
    url, body = _put(emp, ["jobs.manage"])
    await login(client, ADMIN)
    r = await client.put(url, json=body, headers=HDR)
    assert r.status_code == 403 and r.json()["code"] == "protected"
    await login(client, TRUSTED)
    assert (await client.put(url, json=body, headers=HDR)).status_code == 200
    assert await _extras(EMP) == ["jobs.manage"]
    url, body = _put(emp, ["jobs.manage", "leads.assign"])  # the trusted admin doesn't have leads.assign
    r = await client.put(url, json=body, headers=HDR)
    assert r.status_code == 403


async def test_only_the_super_admin_gives_the_trust_itself(client):
    emp = await _setup()
    url, body = _put(emp, ["permissions.give_protected"])
    await login(client, TRUSTED)
    assert (await client.put(url, json=body, headers=HDR)).status_code == 403
    await login(client, SUPER)
    assert (await client.put(url, json=body, headers=HDR)).status_code == 200


async def test_removing_one_follows_the_same_rule(client):
    emp = await _setup()
    await login(client, SUPER)
    url, body = _put(emp, ["jobs.manage", "catalog.edit"])
    await client.put(url, json=body, headers=HDR)
    await login(client, ADMIN)  # can't change this person at all now (they hold one the admin can't give)
    url, body = _put(emp, ["catalog.edit"])
    r = await client.put(url, json=body, headers=HDR)
    assert r.status_code == 403 and r.json()["code"] == "protected_holder"
    assert sorted(await _extras(EMP)) == ["catalog.edit", "jobs.manage"]
    await login(client, TRUSTED)
    assert (await client.put(url, json=body, headers=HDR)).status_code == 200
    assert await _extras(EMP) == ["catalog.edit"]


async def test_a_trusted_admin_is_not_senior_to_other_admins(client):
    await _setup()
    async with AsyncSessionLocal() as db:
        admin_id = await db.scalar(select(User.id).where(User.email == ADMIN))
    await login(client, TRUSTED)
    r = await client.post(f"/api/v1/admin/users/{admin_id}/status", json={"status": "disabled"}, headers=HDR)
    assert r.status_code == 403


async def test_the_staff_screen_learns_only_can_or_cant(client):
    await _setup()
    await login(client, ADMIN)
    rows = {r["key"]: r for r in (await client.get("/api/v1/admin/permissions")).json()}
    assert rows["jobs.manage"]["can_give"] is False and rows["catalog.edit"]["can_give"] is True
    assert "protected" not in rows["jobs.manage"]  # the list itself stays hidden
    await login(client, TRUSTED)
    rows = {r["key"]: r for r in (await client.get("/api/v1/admin/permissions")).json()}
    assert rows["jobs.manage"]["can_give"] is True and rows["leads.assign"]["can_give"] is False


@pytest.mark.parametrize(
    "key", ["leads.assign", "leads.download", "permissions.give_protected", "jobs.manage"]
)
def test_admins_dont_get_the_new_keys_by_themselves(key):
    assert key not in ADMIN_BASE


async def test_everyones_baseline_key_cant_be_protected(client):
    await _setup()
    await login(client, SUPER)
    r = await client.put(
        "/api/v1/admin/protected-permissions/leads.view", json={"protected": True}, headers=HDR
    )
    assert r.status_code == 422 and r.json()["code"] == "baseline"


async def test_a_change_uses_the_list_as_saved_now_not_a_stale_copy(client):
    from app.core.permissions import set_protected
    from app.models.protected_permission import ProtectedPermission

    emp = await _setup()
    async with AsyncSessionLocal() as db:
        db.add(ProtectedPermission(key="catalog.edit"))  # saved by another process a moment ago
        await db.commit()
    set_protected(["jobs.manage"])  # this process hasn't refreshed yet
    await login(client, ADMIN)
    url, body = _put(emp, ["catalog.edit"])
    assert (await client.put(url, json=body, headers=HDR)).status_code == 403


async def test_a_refusal_never_lists_the_protected_keys(client):
    await _setup()
    async with AsyncSessionLocal() as db:
        super_id = await db.scalar(select(User.id).where(User.email == SUPER))
    await login(client, ADMIN)
    r = await client.post(f"/api/v1/admin/users/{super_id}/status", json={"status": "disabled"}, headers=HDR)
    assert r.status_code == 403 and "jobs.manage" not in r.text and "leads.assign" not in r.text


async def test_the_role_list_says_which_roles_the_asker_may_give(client):
    await _setup()
    await login(client, ADMIN)
    roles = {r["name"]: r for r in (await client.get("/api/v1/admin/roles")).json()}
    assert roles["Staff"]["can_give"] is True
    assert roles["Main admin"]["can_give"] is False and roles["Super admin"]["can_give"] is False
    await login(client, TRUSTED)
    roles = {r["name"]: r for r in (await client.get("/api/v1/admin/roles")).json()}
    assert roles["Main admin"]["can_give"] is False  # holds give_protected: the super admin only gives that


async def test_an_older_read_of_the_list_never_replaces_a_newer_one():
    from app.core.permissions import protected
    from app.services import protected_service

    async with AsyncSessionLocal() as db:
        db.add(
            __import__("app.models.protected_permission", fromlist=["x"]).ProtectedPermission(
                key="catalog.edit"
            )
        )
        await db.commit()
    protected_service._started += 1  # an old read started before...
    old = protected_service._started
    await protected_service.load()  # ...a newer one, which is applied
    assert "catalog.edit" in protected()
    assert old < protected_service._applied


async def test_the_super_admin_may_give_every_role_even_super_admin(client):
    await _setup()
    await login(client, SUPER)
    roles = (await client.get("/api/v1/admin/roles")).json()
    assert all(r["can_give"] for r in roles)  # incl. Super admin: rule 5 needs a second one before a demotion


def test_jobs_manage_never_makes_someone_senior_even_off_the_list():
    from app.core.errors import AppError
    from app.core.permissions import set_protected
    from app.services import role_service

    set_protected([])  # the super admin took everything off the list
    holder = User(id=951, email="h@kjsindia.com", name="h", role="admin", status="active", permissions=[])
    other = User(id=952, email="o@kjsindia.com", name="o", role="admin", status="active", permissions=[])
    holder.role_id, holder.role_permissions = 2, sorted(ADMIN_BASE | {"jobs.manage"})
    other.role_id, other.role_permissions = 3, sorted(ADMIN_BASE)
    with pytest.raises(AppError):
        role_service.check_can_change(holder, other)
