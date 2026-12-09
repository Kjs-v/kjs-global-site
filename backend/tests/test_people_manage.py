"""People, step 2: the Manage tab's changes (place / move, the "Can open Employees" tick, remove, restore).
Each route: the allowed and the forbidden user, the hierarchy rules, and all-or-nothing saves."""

from datetime import date

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.user import User, UserSession
from app.services import auth_service, role_service
from tests.conftest import HDR, login, uid_of

URL = "/api/v1/people"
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


async def actions(uid: int) -> list[str]:
    async with AsyncSessionLocal() as db:
        return list(
            await db.scalars(
                select(AuditLog.action).where(AuditLog.entity_id == str(uid)).order_by(AuditLog.id)
            )
        )


# ---------- Place and move ----------


async def test_the_admin_places_a_new_joiner(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(
        f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "  sales ", "manager_id": ids["sales"]}
    )
    assert r.status_code == 200, r.text
    assert r.json()["placed"] is True and r.json()["department"] == "Sales"
    u = await get(ids["ravi"])
    assert (u.branch, u.reporting_to) == ("Sales", ids["sales"])  # the list's spelling
    assert "people.placed" in await actions(ids["ravi"])


async def test_a_person_waits_until_both_are_set(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "Sales"})
    assert r.status_code == 200 and r.json()["placed"] is False  # no manager yet: still waiting
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json={"manager_id": ids["sales"]})
    assert r.status_code == 200 and r.json()["placed"] is True


@pytest.mark.parametrize(
    "body,code",
    [
        ({"department": "Marketing"}, "unknown_department"),
        ({"department": ""}, "unknown_department"),
        ({}, "nothing_to_change"),
    ],
)
async def test_a_department_must_be_on_the_list(client, body, code):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json=body)
    assert r.status_code == 422 and r.json()["code"] == code, r.text


async def test_a_reporting_loop_is_refused(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(
        f"{URL}/{ids['sales']}", headers=HDR, json={"manager_id": ids["divya"]}
    )  # Divya is under Arjun
    assert r.status_code == 422 and r.json()["code"] == "bad_manager", r.text
    r = await client.patch(
        f"{URL}/{ids['sales']}", headers=HDR, json={"manager_id": ids["sales"]}
    )  # themselves
    assert r.status_code == 422 and r.json()["code"] == "bad_manager"
    assert (await get(ids["sales"])).reporting_to == ids["top"]  # unchanged


async def test_the_manager_must_be_placed_and_active(client):
    ids = await team()
    gone = await emp("gone@kjsindia.com", "Staff", "Sales", ids["top"], status="disabled")
    await login(client, ADMIN)
    r = await client.patch(
        f"{URL}/{ids['divya']}", headers=HDR, json={"manager_id": ids["ravi"]}
    )  # Ravi is waiting
    assert r.status_code == 422 and r.json()["code"] == "manager_not_placed", r.text
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"manager_id": gone})
    assert r.status_code == 422 and r.json()["code"] == "bad_manager"


async def test_only_an_admin_can_be_the_top_of_the_tree(client):
    ids = await team()
    await login(client, TOP)
    r = await client.patch(f"{URL}/{ids['sales']}", headers=HDR, json={"manager_id": None})
    assert r.status_code == 422 and r.json()["code"] == "needs_manager", r.text
    r = await client.patch(f"{URL}/{ids['admin']}", headers=HDR, json={"manager_id": None})
    assert r.status_code == 200 and r.json()["top"] is True and r.json()["placed"] is True


async def test_nobody_changes_themselves(client):
    ids = await team()
    await login(client, POOJA)
    r = await client.patch(f"{URL}/{ids['pm']}", headers=HDR, json={"manager_id": ids["sales"]})
    assert r.status_code == 422 and r.json()["code"] == "self_change", r.text


async def test_an_employee_with_the_tick_places_people_below_them_only(client):
    ids = await team()
    await login(client, POOJA)  # Staff + people.view + people.manage
    r = await client.patch(
        f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "Sales", "manager_id": ids["sales"]}
    )
    assert r.status_code == 200, r.text
    r = await client.patch(f"{URL}/{ids['admin']}", headers=HDR, json={"department": "Sales"})  # above them
    assert r.status_code == 403 and r.json()["code"] == "not_below_you", r.text
    assert (await get(ids["admin"])).branch == "HR"


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("patch", "{id}", {"department": "Sales"}),
        ("put", "{id}/access", {"allowed": True}),
        ("post", "{id}/remove", None),
        ("post", "{id}/restore", None),
    ],
)
async def test_without_people_manage_every_route_is_refused(client, method, path, body):
    ids = await team()
    await emp("viewer@kjsindia.com", extras=["people.view", "staff.approve"])  # may look, may not change
    await login(client, "viewer@kjsindia.com")
    r = await client.request(method, f"{URL}/{path.format(id=ids['ravi'])}", headers=HDR, json=body)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "people.manage", r.text


async def test_the_switch_off_closes_the_routes(client, monkeypatch):
    from app.core.config import ini

    ids = await team()
    monkeypatch.setenv("KJS__MODULES__PEOPLE", "off")
    ini.reload_now()
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "Sales"})
    assert r.status_code == 404 and r.json()["code"] == "module_off", r.text


# ---------- The "Can open Employees" tick ----------


async def test_the_tick_gives_and_takes_people_view(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.put(f"{URL}/{ids['divya']}/access", headers=HDR, json={"allowed": True})
    assert r.status_code == 200 and r.json()["can_open"] is True, r.text
    assert "people.view" in (await get(ids["divya"])).permissions
    me = (await login(client, DIVYA)).json()
    assert "people.view" in me["permissions"] and "people.manage" not in me["permissions"]
    await login(client, ADMIN)
    r = await client.put(f"{URL}/{ids['divya']}/access", headers=HDR, json={"allowed": False})
    assert r.status_code == 200 and r.json()["can_open"] is False
    assert "user.permissions_changed" in await actions(ids["divya"])


async def test_the_tick_cannot_take_away_what_the_role_gives(client):
    ids = await team()
    await login(client, TOP)  # the Admin role gives people.view
    r = await client.put(f"{URL}/{ids['admin']}/access", headers=HDR, json={"allowed": False})
    assert r.status_code == 409 and r.json()["code"] == "from_role", r.text


async def test_you_cannot_give_the_tick_without_having_it(client):
    ids = await team()
    await emp("mgr@kjsindia.com", extras=["people.manage"])  # may manage, can't open the window themselves
    await login(client, "mgr@kjsindia.com")
    r = await client.put(f"{URL}/{ids['divya']}/access", headers=HDR, json={"allowed": True})
    assert r.status_code == 403 and r.json()["details"]["not_yours"] == ["people.view"], r.text


# ---------- Remove and restore ----------


async def test_remove_moves_their_people_up_and_switches_the_account_off(client):
    ids = await team()
    await login(client, DIVYA)  # Divya has a session that must end
    await login(client, ADMIN)
    r = await client.post(f"{URL}/{ids['sales']}/remove", headers=HDR)
    assert r.status_code == 200, r.text
    assert r.json()["moved"] == [ids["divya"]] and r.json()["status"] == "disabled"
    assert (await get(ids["divya"])).reporting_to == ids["top"]  # up to Arjun's own manager
    assert (await get(ids["sales"])).status == "disabled"
    assert "user.disabled" in await actions(ids["sales"])
    assert "people.manager_moved" in await actions(ids["divya"])  # in the moved person's own history
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(UserSession).where(UserSession.user_id == ids["sales"])) is None


async def test_remove_needs_staff_approve_too(client):
    ids = await team()
    await login(client, POOJA)  # people.manage only: switching an account off is staff.approve's
    r = await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "staff.approve", r.text
    assert (await get(ids["divya"])).status == "active"


async def test_remove_is_all_or_nothing(client, monkeypatch):
    ids = await team()

    async def fails(*a, **k):
        raise RuntimeError("switching the account off failed")

    monkeypatch.setattr(auth_service, "set_status", fails)
    await login(client, ADMIN)
    with pytest.raises(RuntimeError):
        await client.post(f"{URL}/{ids['sales']}/remove", headers=HDR)
    assert (await get(ids["divya"])).reporting_to == ids["sales"]  # nobody moved
    assert (await get(ids["sales"])).status == "active"


async def test_nobody_removes_someone_above_them(client):
    ids = await team()
    await emp("boss2@kjsindia.com", extras=["people.view", "people.manage", "staff.approve"])
    await login(client, "boss2@kjsindia.com")
    r = await client.post(f"{URL}/{ids['admin']}/remove", headers=HDR)
    assert r.status_code == 403 and r.json()["code"] == "not_below_you", r.text


async def test_restore_brings_them_back_and_their_people_stay_where_they_moved(client):
    ids = await team()
    await login(client, ADMIN)
    assert (await client.post(f"{URL}/{ids['sales']}/remove", headers=HDR)).status_code == 200
    r = await client.post(f"{URL}/{ids['sales']}/restore", headers=HDR)
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["placed"] is True, r.text
    assert (await get(ids["divya"])).reporting_to == ids["top"]


async def test_restore_when_their_manager_is_gone_puts_them_back_to_waiting(client):
    ids = await team()
    await login(client, ADMIN)
    assert (await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)).status_code == 200
    assert (await client.post(f"{URL}/{ids['sales']}/remove", headers=HDR)).status_code == 200
    r = await client.post(f"{URL}/{ids['divya']}/restore", headers=HDR)
    assert r.status_code == 200 and r.json()["manager_id"] is None and r.json()["placed"] is False, r.text
    assert "people.manager_cleared" in await actions(ids["divya"])


async def test_only_an_admin_restores(client):
    ids = await team()
    await emp("boss2@kjsindia.com", extras=["people.view", "people.manage", "staff.approve"])
    await login(client, ADMIN)
    assert (await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)).status_code == 200
    await login(client, "boss2@kjsindia.com")
    r = await client.post(f"{URL}/{ids['divya']}/restore", headers=HDR)
    assert r.status_code == 403, r.text  # turning an account back on is the admin's (as in Manage employees)
    assert (await get(ids["divya"])).status == "disabled"


async def test_a_removed_person_cannot_be_moved_until_restored(client):
    ids = await team()
    await login(client, ADMIN)
    assert (await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)).status_code == 200
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"department": "HR"})
    assert r.status_code == 409 and r.json()["code"] == "wrong_status", r.text
    r = await client.post(f"{URL}/{ids['hr']}/restore", headers=HDR)  # never removed
    assert r.status_code == 409 and r.json()["code"] == "wrong_status"


# ---------- Review of #210 ----------


async def _switch_off(uid: int):
    """As Manage employees does: the account off, the people under them NOT moved."""
    async with AsyncSessionLocal() as db:
        (await db.get(User, uid)).status = "disabled"
        await db.commit()


async def test_remove_refuses_when_a_report_is_not_yours_to_move(client):
    ids = await team()
    me = await emp(
        "boss2@kjsindia.com",
        "Staff",
        "Sales",
        ids["sales"],
        extras=["people.view", "people.manage", "staff.approve"],
    )  # reports to Arjun, who is below them
    await login(client, "boss2@kjsindia.com")
    r = await client.post(f"{URL}/{ids['sales']}/remove", headers=HDR)
    assert r.status_code == 403 and r.json()["code"] == "report_not_yours", r.text
    assert (await get(me)).reporting_to == ids["sales"] and (await get(ids["sales"])).status == "active"


async def test_remove_moves_people_to_the_nearest_active_manager(client):
    ids = await team()
    kid = await emp("kid@kjsindia.com", "Staff", "Sales", ids["divya"])  # top > Arjun > Divya > kid
    await _switch_off(ids["sales"])  # Arjun switched off in Manage employees: Divya still points at him
    await login(client, ADMIN)
    r = await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)
    assert r.status_code == 200, r.text
    assert (await get(kid)).reporting_to == ids["top"]  # past Arjun, to the first active person


async def test_someone_under_a_switched_off_manager_is_not_placed(client):
    ids = await team()
    await _switch_off(ids["sales"])
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"department": "Sales"})
    assert r.status_code == 200 and r.json()["placed"] is False, r.text  # waits to be placed
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json={"manager_id": ids["divya"]})
    assert r.status_code == 422 and r.json()["code"] == "manager_not_placed"


@pytest.mark.parametrize("allowed", [False, True])
async def test_the_tick_never_touches_what_the_role_gives(client, allowed):
    ids = await team()
    async with AsyncSessionLocal() as db:
        (await db.get(User, ids["admin"])).permissions = ["people.view"]  # an own tick on top of the role's
        await db.commit()
    await login(client, TOP)
    r = await client.put(f"{URL}/{ids['admin']}/access", headers=HDR, json={"allowed": allowed})
    assert r.status_code == 409 and r.json()["code"] == "from_role", r.text
    assert (await get(ids["admin"])).permissions == ["people.view"]  # unchanged


async def test_the_top_with_people_under_them_cannot_be_removed(client):
    ids = await team()
    await login(client, TOP)
    assert (
        await client.patch(f"{URL}/{ids['admin']}", headers=HDR, json={"manager_id": None})
    ).status_code == 200
    assert (
        await client.patch(f"{URL}/{ids['hr']}", headers=HDR, json={"manager_id": ids["admin"]})
    ).status_code == 200
    r = await client.post(f"{URL}/{ids['admin']}/remove", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "top_has_people", r.text
    assert (await get(ids["hr"])).reporting_to == ids["admin"] and (
        await get(ids["admin"])
    ).status == "active"
