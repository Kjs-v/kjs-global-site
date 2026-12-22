"""Leave types, policy versions, the go-live date, the `leave` switch and the migration's permissions."""

import importlib.util
from datetime import timedelta
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.core.clock import today_local
from app.core.config import ini
from app.core.database import AsyncSessionLocal, engine
from app.core.permissions import ADMIN_BASE
from app.models.role import Role
from app.models.user import User
from app.services.leave import policies
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.leave import HR_KEYS, live_since, type_id

L = "/api/v1/leave"
DAY = timedelta(days=1)


def _policy(**over) -> dict:
    return {
        "effective_from": (today_local() + 10 * DAY).isoformat(),
        "entitlement": "12",
        "cycle_start_month": 4,
        "credit_every": "monthly",
        "timing": "upfront",
        "unused": "carry",
        "carry_limit": "5.5",
        "carry_expires_months": 3,
    } | over


async def _hr(client):
    await signed_in(client, "hr@kjsindia.com", permissions=HR_KEYS)


async def _add(client, code="casual", **over):
    return await client.post(f"{L}/types/{await type_id(code)}/policies", json=_policy(**over), headers=HDR)


# ---------- Types ----------
async def test_the_four_types_are_there_and_no_number_of_days_is_made_up(client):
    await _hr(client)
    types = (await client.get(f"{L}/types")).json()
    assert [(t["code"], t["paid"]) for t in types] == [
        ("casual", True),
        ("sick", True),
        ("earned", True),
        ("unpaid", False),
    ]
    for t in types:
        assert (await client.get(f"{L}/types/{t['id']}/policies")).json() == []


async def test_add_edit_archive_a_type(client):
    await _hr(client)
    body = {"code": "comp_off", "name": "Comp off", "paid": True, "departments": ["Sales"]}
    r = await client.post(f"{L}/types", json=body, headers=HDR)
    assert r.status_code == 201 and r.json()["departments"] == ["Sales"]
    assert (await client.post(f"{L}/types", json=body, headers=HDR)).json()["code"] == "code_taken"
    one = f"{L}/types/{r.json()['id']}"
    r = await client.patch(one, json={"archived": True}, headers=HDR)
    assert r.json()["archived"] is True and r.json()["name"] == "Comp off"  # only what was sent changed
    for bad in ({"code": "new"}, {"name": None}, {"name": "x"}, {"min_service_months": -1}):
        assert (await client.patch(one, json=bad, headers=HDR)).status_code == 422, bad
    for code in ("Bad Code", "1x", "x", "a" * 31):
        assert (await client.post(f"{L}/types", json={**body, "code": code}, headers=HDR)).status_code == 422
    assert (await client.delete(one, headers=HDR)).status_code == 405  # never deleted


async def test_paid_cannot_flip_once_there_is_a_policy(client):
    await _hr(client)
    assert (await _add(client)).status_code == 201
    r = await client.patch(f"{L}/types/{await type_id()}", json={"paid": False}, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "type_in_use"
    r = await client.patch(f"{L}/types/{await type_id('sick')}", json={"paid": False}, headers=HDR)
    assert r.status_code == 200


# ---------- Policies ----------
async def test_the_newest_version_whose_day_has_come_applies(client):
    await _hr(client)
    today = today_local()
    for days, n in ((-40, "10"), (-5, "12"), (30, "15")):
        r = await _add(client, effective_from=(today + days * DAY).isoformat(), entitlement=n)
        assert r.status_code == 201, r.text
    async with AsyncSessionLocal() as db:
        t = await type_id()
        got = [await policies.policy_on(db, t, today + d * DAY) for d in (-50, -40, -6, 0, 30)]
    assert [p and int(p.entitlement) for p in got] == [None, 10, 10, 12, 15]


async def test_once_live_the_past_cannot_be_changed(client):
    await _hr(client)
    today = today_local()
    old = (await _add(client, effective_from=(today - 5 * DAY).isoformat())).json()["id"]
    await live_since(3)
    r = await _add(client, effective_from=(today - DAY).isoformat())
    assert r.status_code == 422 and r.json()["code"] == "past_policy"
    r = await client.delete(f"{L}/policies/{old}", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "policy_used"
    new = await _add(client)  # from a later day: fine, and it can still be taken back
    assert (await _add(client)).json()["code"] == "same_day"
    assert (await client.delete(f"{L}/policies/{new.json()['id']}", headers=HDR)).status_code == 204


@pytest.mark.parametrize(
    "bad",
    [
        {"entitlement": "-1"},
        {"entitlement": "1.234"},
        {"cycle_start_month": 13},
        {"credit_every": "weekly"},
        {"credit_every": "custom"},
        {"credit_every": "custom", "credit_months": [1, 1]},
        {"credit_every": "custom", "credit_months": [0, 13]},
        {"credit_months": [1]},
        {"unused": "expire"},  # with a carry limit
        {"carry_expires_months": 0},
        {"surprise": 1},
    ],
)
async def test_policies_that_make_no_sense(client, bad):
    await _hr(client)
    assert (await _add(client, **bad)).status_code == 422


async def test_unpaid_leave_needs_no_policy(client):
    await _hr(client)
    assert (await _add(client, "unpaid")).json()["code"] == "no_balance"


# ---------- Go-live ----------
async def test_go_live_is_ahead_and_fixed_once_it_comes(client):
    await _hr(client)
    today = today_local()

    async def put(day):
        return await client.put(f"{L}/settings", json={"go_live": day.isoformat()}, headers=HDR)

    assert (await client.get(f"{L}/settings")).json() == {"go_live": None, "live": False}
    assert (await put(today)).json()["code"] == "bad_go_live"
    assert (await put(today + 9 * DAY)).status_code == 200
    assert (await put(today + 5 * DAY)).status_code == 200  # may move until it comes
    await live_since(1)
    assert (await put(today + 9 * DAY)).json()["code"] == "already_live"


# ---------- Who ----------
@pytest.mark.parametrize(
    "perms", [["leave.approve_hr"], ["leave.adjust"], ["attendance.manage"], ["leads.view"]]
)
async def test_only_leave_manage_sets_things_up(client, perms):
    await signed_in(client, "x@kjsindia.com", permissions=perms)
    t = await type_id()
    for method, path, body in (
        ("PUT", "/settings", {"go_live": "2099-01-01"}),
        ("POST", "/types", {"code": "zz", "name": "Zz", "paid": True}),
        ("PATCH", f"/types/{t}", {"name": "Mine"}),
        ("POST", f"/types/{t}/policies", _policy()),
        ("DELETE", "/policies/1", None),
    ):
        r = await client.request(method, L + path, json=body, headers=HDR)
        assert r.status_code == 403, path


async def test_the_switch(client, monkeypatch):
    def level(v):
        monkeypatch.setenv("KJS__MODULES__LEAVE", v)
        ini.reload_now()

    await make_user("amy@kjsindia.com")
    await make_user("hr@kjsindia.com", permissions=HR_KEYS)
    try:
        for lv, amy, hr in (("off", 404, 404), ("admin", 404, 200), ("on", 200, 200)):
            level(lv)
            await login(client, "amy@kjsindia.com")
            assert (await client.get(f"{L}/balance")).status_code == amy, lv
            # With balances off or hidden, asking for leave works as before
            day = today_local() + 30 * DAY
            while day.weekday() == 6:
                day += DAY
            body = {
                "leave_type": "casual",
                "start_date": day.isoformat(),
                "end_date": day.isoformat(),
                "reason": "Family",
            }
            r = await client.post("/api/v1/attendance/leaves", json=body, headers=HDR)
            assert r.status_code in (201, 409), r.text  # 409: asked for already in the round before
            await login(client, "hr@kjsindia.com")
            assert (await client.get(f"{L}/types")).status_code == hr, lv
    finally:
        monkeypatch.undo()
        ini.reload_now()


# ---------- The migration ----------
def _run(name: str):
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0074_leave_ledger.py"
    spec = importlib.util.spec_from_file_location("m0074", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def go(conn):
        mod.op = Operations(MigrationContext.configure(conn))
        getattr(mod, name)()

    return go


async def test_the_migration_gives_the_keys_to_hr_and_admins_once():
    assert set(HR_KEYS) <= ADMIN_BASE  # an admin with no role has them too
    async with AsyncSessionLocal() as db:
        roles = {
            n: Role(name=n, permissions=["audit.view"], is_locked=n == "Super admin")
            for n in ("HR", "Admin", "Super admin", "Manager")
        }
        db.add_all(roles.values())
        await db.commit()
        ids = {n: r.id for n, r in roles.items()}
    for i, n in enumerate(ids):
        await make_user(f"p{i}@kjsindia.com")
        async with AsyncSessionLocal() as db:
            u = await db.scalar(select(User).where(User.email == f"p{i}@kjsindia.com"))
            u.role_id, u.role_permissions = ids[n], ["audit.view"]
            await db.commit()

    async def state():
        async with AsyncSessionLocal() as db:
            r = {x.name: x.permissions for x in await db.scalars(select(Role))}
            p = {x.role_id: x.role_permissions for x in await db.scalars(select(User))}
            return {n: (r[n], p[i]) for n, i in ids.items()}

    async with engine.begin() as conn:
        await conn.run_sync(_run("give_permissions"))
        await conn.run_sync(_run("give_permissions"))
    after = await state()
    full = ["audit.view", *HR_KEYS]
    assert after.pop("Manager") == (["audit.view"], ["audit.view"])
    assert all(v == (full, full) for v in after.values())
    async with engine.begin() as conn:
        await conn.run_sync(_run("take_permissions"))
    assert all(v == (["audit.view"], ["audit.view"]) for v in (await state()).values())
