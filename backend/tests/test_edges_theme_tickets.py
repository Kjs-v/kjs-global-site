"""Edge and breaking cases for the two changes of 13 Dec 2026: the portal theme (PR #83) and the ticket list with
no New status (PR #84). Each test tries to break something on purpose; the right answer is a clear refusal or an
unchanged database, never a server error (500) or a half-saved change."""

import asyncio

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.ticket import Ticket
from app.models.user import User
from tests.conftest import HDR, login, make_user

P = "/api/v1/auth/profile"
T = "/api/v1/tickets"
GOOD = {
    "title": "Printer on floor two jammed",
    "description": "It stops after every single page.",
    "severity": "Medium",
    "kind": "Incident",
    "project": "FACTORY_IT",
}


async def _user(email: str) -> User:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User).where(User.email == email))


# ---------- Theme ----------


async def test_many_switches_at_once_leave_one_clean_value(client):
    """20 saves at the same moment, light and dark mixed: no error, and the account ends on one of the two."""
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    rs = await asyncio.gather(
        *[client.patch(P, json={"theme": "dark" if i % 2 else "light"}, headers=HDR) for i in range(20)]
    )
    assert {r.status_code for r in rs} == {200}
    assert (await _user("e@kjsindia.com")).theme in ("light", "dark")


async def test_a_bad_field_beside_the_theme_saves_nothing(client):
    """Half a save is worse than none: a bad name next to theme=dark is refused whole."""
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.patch(P, json={"theme": "dark", "name": "x"}, headers=HDR)  # name needs 2 letters
    assert r.status_code == 422
    assert (await _user("e@kjsindia.com")).theme == "light"


async def test_the_theme_save_cant_change_my_role_or_permissions(client):
    """Extra fields in the body (a role, permissions, someone else's id) are ignored, never stored."""
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    before = await _user("e@kjsindia.com")
    body = {
        "theme": "dark",
        "role": "super_admin",
        "permissions": ["*"],
        "id": 1,
        "email": "boss@kjsindia.com",
    }
    r = await client.patch(P, json=body, headers=HDR)
    assert r.status_code in (200, 422)
    after = await _user("e@kjsindia.com")
    assert (after.role, after.permissions, after.email) == (before.role, before.permissions, before.email)


async def test_without_the_csrf_header_the_theme_is_not_changed(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.patch(P, json={"theme": "dark"})  # a form on another site can't add the header
    assert r.status_code in (400, 403)
    assert (await _user("e@kjsindia.com")).theme == "light"


@pytest.mark.parametrize("raw", ["", "theme=dark", "{", '{"theme": "dark"', "null", "[]", '"dark"'])
async def test_a_broken_body_is_refused_cleanly(client, raw):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.patch(P, content=raw, headers=HDR | {"content-type": "application/json"})
    assert r.status_code == 422, r.text  # never a 500
    assert (await _user("e@kjsindia.com")).theme == "light"


async def test_a_huge_theme_value_is_refused(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.patch(P, json={"theme": "dark" * 100_000}, headers=HDR)
    assert r.status_code in (413, 422)
    assert (await _user("e@kjsindia.com")).theme == "light"


# ---------- Tickets without New ----------


async def test_a_new_ticket_cant_be_forced_to_start_as_new(client):
    """The body can't pick the starting status: a status sent with a new ticket is ignored or refused."""
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.post(T, json=GOOD | {"status": "New"}, headers=HDR)
    assert r.status_code in (201, 422), r.text
    if r.status_code == 201:
        assert r.json()["status"] == "Open"


async def test_moving_a_ticket_to_new_is_refused(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = (await client.post(T, json=GOOD, headers=HDR)).json()
    r = await client.patch(f"{T}/{t['id']}", json={"status": "New", "reason": "back"}, headers=HDR)
    assert r.status_code == 422
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).status == "Open"


async def test_asking_the_list_for_new_is_fine_and_empty(client):
    """Old links and bookmarks may still say status=New: an empty list, not an error."""
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    await client.post(T, json=GOOD, headers=HDR)
    r = await client.get(f"{T}?status=New")
    assert r.status_code == 200 and r.json()["items"] == [] and r.json()["total"] == 0
    assert "New" not in (await client.get(T)).json()["counts"]["by_status"]


@pytest.mark.parametrize(
    "qs",
    [
        "status=" + "&status=".join(f"S{i}" for i in range(300)),  # hundreds of statuses
        "status=%00",  # a null byte
        "status=" + "x" * 5000,  # one very long status
        "status=%F0%9F%98%80&severity=%E0%B2%85",  # emoji and other scripts
        "date_from=2026-12-31&date_to=2026-01-01",  # from after to
        "q=%25%25%25_%5C",  # SQL LIKE wildcards
        "q=' OR 1=1 --",
        "assignee=0&assignee=0&assignee=0",  # the same filter three times
        "sort=title%3B DROP TABLE tickets",
    ],
)
async def test_odd_list_filters_never_break_the_list(client, qs):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    await client.post(T, json=GOOD, headers=HDR)
    r = await client.get(f"{T}?{qs}")
    assert r.status_code in (200, 422), r.text  # an answer or a clear refusal, never a 500
    async with AsyncSessionLocal() as db:  # and the tickets are all still there
        assert len((await db.scalars(select(Ticket))).all()) == 1


@pytest.mark.parametrize(
    "qs", ["page=0", "page=-1", "size=0", "size=100000", "page=abc", "date_from=2026-13-45"]
)
async def test_out_of_range_pages_and_dates_are_refused(client, qs):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    assert (await client.get(f"{T}?{qs}")).status_code == 422
