"""Tickets, step 1 (foundation): the tables, the settings row and its starting values, the tickets area switch,
the super admin's tickets.manage permission and config/tickets.ini."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.permissions import ADMIN_BASE, PERMISSIONS, effective_permissions
from app.models.ticket import Ticket, TicketLink, TicketSettings
from app.models.user import User
from app.services import role_service, ticket_settings_service
from tests.conftest import HDR, login, make_user, uid_of


async def person(email: str, role: str) -> None:
    """A staff account with one of the starting roles."""
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        u = User(
            name=email.split("@")[0], email=email, firebase_uid=uid_of(email), status="active", permissions=[]
        )
        role_service.apply_role(u, await role_service.by_name(db, role))
        db.add(u)
        await db.commit()


def _ticket(**change) -> Ticket:
    return Ticket(
        **{
            "title": "Printer on floor two is jammed",
            "description": "It stops after every page.",
            "status": "New",
            "severity": "Medium",
            "kind": "Incident",
            "project": "FACTORY_IT",
        }
        | change
    )


# ---------- Settings ----------


async def test_must_be_logged_in(client):
    assert (await client.get("/api/v1/tickets/settings")).status_code == 401


async def test_any_staff_member_reads_the_starting_settings(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.get("/api/v1/tickets/settings")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["prefix"] == "KJS-" and s["version"] == 1 and s["terms"] == {}
    assert s["statuses"][0]["key"] == "New"  # a new ticket starts here
    assert {x["key"] for x in s["statuses"] if x["done"]} == {"Resolved", "Closed"}
    assert [x["key"] for x in s["severities"] if x["p1"]] == ["Critical"]
    assert s["auto_assign"] == {"enabled": True, "after_minutes": 30}


async def test_the_settings_row_is_made_once_and_kept(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    for _ in range(3):
        assert (await client.get("/api/v1/tickets/settings")).status_code == 200
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(TicketSettings)) == 1


async def test_a_saved_row_missing_a_newer_key_gets_the_starting_value():
    async with AsyncSessionLocal() as db:
        db.add(TicketSettings(id=1, data={"prefix": "TK-", "auto_assign": {"after_minutes": 45}}, version=3))
        await db.commit()
        s = await ticket_settings_service.get_settings(db)
    assert s["prefix"] == "TK-" and s["version"] == 3
    assert s["auto_assign"] == {"enabled": True, "after_minutes": 45}  # the missing half filled in
    assert s["types"][0]["key"] == "Incident"  # a whole missing list filled in


async def test_the_starting_values_are_never_changed_by_a_caller():
    async with AsyncSessionLocal() as db:
        s = await ticket_settings_service.get_settings(db)
        s["statuses"].clear()
        s2 = await ticket_settings_service.get_settings(db)
    assert len(s2["statuses"]) == 7 and ticket_settings_service.STARTING["statuses"]


async def test_area_off_hides_tickets(client, monkeypatch):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    r = await client.get("/api/v1/tickets/settings")
    assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- Permission ----------


def test_only_the_super_admin_has_tickets_manage():
    assert "tickets.manage" in PERMISSIONS
    assert "tickets.manage" not in ADMIN_BASE
    assert "tickets.manage" not in effective_permissions("admin")  # an admin from before roles


async def test_the_admin_role_lacks_it_and_the_super_admin_role_has_it():
    await person("tech@kjsindia.com", "Super admin")
    await person("admin@kjsindia.com", "Admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        adm = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        assert "tickets.manage" in effective_permissions(sup)
        assert "tickets.manage" not in effective_permissions(adm)
        assert adm.role == "admin"  # adding the key didn't turn Admin people into "employee"


# ---------- Tables ----------


async def test_ticket_numbers_count_up_and_a_link_to_itself_is_refused():
    async with AsyncSessionLocal() as db:
        a, b = _ticket(), _ticket(title="Wi-Fi drops in packing hall")
        db.add_all([a, b])
        await db.commit()
        assert b.number == a.number + 1
        db.add(TicketLink(ticket_id=a.id, other_id=a.id, kind="relates"))
        with pytest.raises(IntegrityError):
            await db.commit()


# ---------- config/tickets.ini ----------


def test_tickets_ini_values_and_a_bad_value_is_refused(monkeypatch):
    c = ini.reload_now().tickets
    assert c.min_title_words == 3 and c.reason_max == 500
    monkeypatch.setenv("KJS__TICKETS__REASON_MAX", "10")  # below the allowed 50
    assert ini.reload_now().tickets.reason_max == 500  # refused: the last good value stays
    monkeypatch.delenv("KJS__TICKETS__REASON_MAX")
    ini.reload_now()


async def test_staff_see_the_area_in_who_am_i(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    me = (await client.get("/api/v1/auth/me", headers=HDR)).json()
    assert me["modules"]["tickets"] is True


def test_switching_tickets_off_does_not_hide_the_old_tasks_page():
    from app.core.modules import area_of_link

    assert (
        area_of_link("/employee/tasks") is None
    )  # joins the tickets area only when it becomes the ticket list
    assert area_of_link("/admin/ticket-settings") == "tickets"


async def test_tickets_manage_is_never_an_extra_and_follows_rule_3_in_a_role():
    from app.core.errors import AppError

    await person("tech@kjsindia.com", "Super admin")
    await person("admin@kjsindia.com", "Admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        adm = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        for actor in (sup, adm):  # never a personal extra, whoever gives it
            with pytest.raises(AppError):
                role_service.check_can_give(actor, ["tickets.manage"], extras=True)
        with pytest.raises(AppError):  # an admin lacks it, so gives no role holding it (rule 3)
            role_service.check_can_give(adm, ["tickets.manage"], role=True)
        role_service.check_can_give(sup, ["tickets.manage"], role=True)  # the super admin may
        # Someone given it in a role may approve people of that role: no extra refusal
        adm.role_permissions = sorted(set(adm.role_permissions) | {"tickets.manage"})
        role_service.check_can_give(adm, ["tickets.manage", "leads.view"], role=True)
