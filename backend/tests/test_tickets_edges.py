"""Tickets, edge cases after steps 1 and 2: on purpose we try to break the list, raising and Take it
(races, odd input, broken settings, removed list values, disabled people)."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.ticket import Ticket, TicketAssignee, TicketEvent, TicketSettings
from app.models.user import User
from app.services import ticket_settings_service
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_list import GOOD, T, raise_, uid


async def settings_data(data: dict) -> None:
    async with AsyncSessionLocal() as db:
        await ticket_settings_service.get_row(db)
        (await db.get(TicketSettings, 1)).data = data
        await db.commit()


async def staff(client, email="e@kjsindia.com"):
    await signed_in(client, email)


# ---------- Races ----------


async def test_two_takes_at_once_add_one_row_and_one_event(client):
    await staff(client)
    t = await raise_(client)
    take = lambda: client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR)  # noqa: E731
    rs = await asyncio.gather(*(take() for _ in range(5)))
    assert all(r.status_code == 200 for r in rs), [r.text for r in rs]
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(TicketAssignee))).all()) == 1
        ev = await db.scalars(select(TicketEvent).where(TicketEvent.kind == "assignee"))
        assert len(ev.all()) == 1
        assert (await db.scalar(select(Ticket.assignee_id))) is not None  # one assignee


async def test_tickets_raised_at_once_get_different_numbers(client):
    await staff(client)
    rs = await asyncio.gather(*(client.post(T, json=GOOD, headers=HDR) for _ in range(6)))
    assert all(r.status_code == 201 for r in rs)
    numbers = [r.json()["number"] for r in rs]
    assert len(set(numbers)) == 6


# ---------- Odd input ----------


async def test_text_is_kept_as_typed_and_never_run(client):
    await staff(client)
    title = "<script>alert(1)</script> 🚀 émoji  title"
    t = await raise_(client, title=title, description="'; DROP TABLE tickets; -- and more words")
    assert t["title"] == "<script>alert(1)</script> 🚀 émoji title"  # spaces tidied, nothing else changed
    for q in ("' OR 1=1 --", "%", "_", "\\", "KJS-0", "KJS-00000000001", "0" * 40):
        r = await client.get(T, params={"q": q})
        assert r.status_code == 200, (q, r.text)
    assert (await client.get(T, params={"q": "x" * 201})).status_code == 422
    assert (await client.get(T)).json()["total"] == 1  # the table is still there


async def test_limits_on_length_and_paging(client):
    await staff(client)
    cases = [
        {"title": "word " * 50},  # over 200 characters
        {"description": "word " * 1500},  # over body_max (5000)
        {"title": "   "},
        {"severity": ""},
        {"member_ids": list(range(1, 60))},  # more than 50
        {"member_ids": [0]},
        {"member_ids": [-1]},
        {"assignee_id": 0},
        {"assignee_id": -1},
        {"assignee_id": "1x"},
    ]
    for change in cases:
        r = await client.post(T, json=GOOD | change, headers=HDR)
        assert r.status_code == 422, (str(change)[:60], r.text)
    await raise_(client)
    for params in ({"page": 0}, {"size": 0}, {"page": -3}, {"desc": "maybe"}, {"escalated": "perhaps"}):
        assert (await client.get(T, params=params)).status_code == 422, params
    far = (await client.get(T, params={"page": 999})).json()
    assert far["items"] == [] and far["total"] == 1


async def test_bodies_that_are_not_what_we_expect(client):
    await staff(client)
    t = await raise_(client)
    for body in ("not json", "[]", "null"):
        r = await client.post(T, content=body, headers=HDR | {"content-type": "application/json"})
        assert r.status_code == 422, body
    assert (await client.post(f"{T}/{t['id']}/take", json={}, headers=HDR)).status_code == 422
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "x" * 501}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "reason_too_long"
    assert (await client.post(f"{T}/abc/take", json={"reason": "x"}, headers=HDR)).status_code == 422
    assert (await client.post(f"{T}/0/take", json={"reason": "x"}, headers=HDR)).status_code == 422


async def test_take_without_the_csrf_header_is_refused(client):
    await staff(client)
    t = await raise_(client)
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "no header"})
    assert r.status_code in (401, 403)
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(TicketAssignee))).all() == []


# ---------- The super admin's lists change under existing tickets ----------


async def test_values_removed_from_the_lists_keep_old_tickets_working(client):
    await staff(client)
    old = await raise_(client, severity="Low", project="KOKO", kind="Change")
    await settings_data(
        {
            "severities": [{"key": "High", "respond_hours": 1, "resolve_hours": 2}],
            "types": [{"key": "Bug"}],
            "projects": [{"key": "WEB", "subs": []}],
            "statuses": [{"key": "Fresh"}, {"key": "Shut", "done": True}],
        }
    )
    for sort in ("status", "severity", "kind", "project", "response_due", "resolution_due"):
        r = await client.get(T, params={"sort": sort})
        assert r.status_code == 200, (sort, r.text)
        row = r.json()["items"][0]
        assert row["id"] == old["id"] and row["response_due"] is None  # Low is gone: no SLA
    assert (await client.get(f"{T}/{old['id']}")).status_code == 200
    # New tickets only take the new values, and start in the new first status
    assert (await client.post(T, json=GOOD, headers=HDR)).status_code == 422
    new = await raise_(client, severity="High", kind="Bug", project="WEB")
    assert new["status"] == "Fresh"


async def test_no_statuses_refuses_new_tickets_cleanly(client):
    await staff(client)
    await settings_data({"statuses": []})
    r = await client.post(T, json=GOOD, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "no_statuses"
    assert (await client.get(T)).status_code == 200


async def test_broken_settings_row_does_not_break_the_list(client):
    """A hand-edited or half-saved settings row: odd hours, missing keys, wrong types."""
    await staff(client)
    t = await raise_(client)
    await settings_data(
        {
            "severities": [
                {"key": "Medium", "respond_hours": "abc", "resolve_hours": None},
                {"key": "High"},
                "not a dict",
            ],
            "prefix": None,
        }
    )
    r = await client.get(T, params={"sort": "resolution_due"})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["id"] == t["id"]
    assert (await client.get("/api/v1/tickets/settings")).status_code == 200


# ---------- People ----------


async def test_a_disabled_assignee_still_shows_and_others_can_take(client):
    await staff(client)
    await make_user("gone@kjsindia.com")
    gone = await uid("gone@kjsindia.com")
    t = await raise_(client, assignee_id=gone)
    async with AsyncSessionLocal() as db:
        (await db.get(User, gone)).status = "disabled"
        await db.commit()
    r = await client.get(f"{T}/{t['id']}")
    assert r.json()["assignee"]["id"] == gone
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "covering"}, headers=HDR)
    assert len(r.json()["members"]) == 2 and r.json()["assignee"]["id"] != gone
    assert (await client.get(T, params={"assignee": gone})).json()["total"] == 0  # no longer the assignee


async def test_a_deleted_raiser_leaves_the_ticket_readable(client):
    await staff(client)
    await signed_in(client, "leaver@kjsindia.com")
    t = await raise_(client)
    async with AsyncSessionLocal() as db:  # what ON DELETE SET NULL leaves (people are disabled, not deleted)
        (await db.get(Ticket, t["id"])).created_by = None
        await db.commit()
    await login(client, "e@kjsindia.com")
    r = await client.get(f"{T}/{t['id']}")
    assert r.status_code == 200 and r.json()["created_by"] is None


async def test_taking_a_deleted_ticket_is_404(client):
    await staff(client)
    t = await raise_(client)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "x"}, headers=HDR)
    assert r.status_code == 404


async def test_odd_subs_and_flags_in_the_settings_row(client):
    await staff(client)
    await settings_data(
        {
            "projects": [
                {"key": "WEB", "subs": None},
                {"key": "APP", "subs": "Forms"},
                {"key": "HR", "subs": [1, "Pay"]},
            ],
            "statuses": [{"key": "Open", "done": "false"}, {"key": "Shut", "done": True}],
        }
    )
    s = (await client.get("/api/v1/tickets/settings")).json()
    assert [p["subs"] for p in s["projects"]] == [[], [], ["Pay"]]
    assert [x["done"] for x in s["statuses"]] == [False, True]
    r = await client.post(T, json=GOOD | {"project": "WEB", "sub_project": "x"}, headers=HDR)
    assert r.status_code == 422  # not a 500
    t = await raise_(client, project="HR", sub_project="Pay")
    assert t["status"] == "Open"
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR)
    assert r.status_code == 200  # "false" as text did not make Open a done status


async def test_nul_characters_and_over_long_list_keys_never_give_a_500(client):
    await staff(client)
    for params in ({"q": "\x00"}, {"q": "KJS-\x001"}, {"status": "New\x00"}, {"project": "\x00"}):
        r = await client.get(T, params=params)
        assert r.status_code == 200, (params, r.text)
    t = await raise_(
        client, title="Printer\x00 on floor two", description="It stops\x00 after every single page."
    )
    assert "\x00" not in t["title"]
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "mine\x00"}, headers=HDR)
    assert r.status_code == 200
    long = "P" * 61
    await settings_data({"projects": [{"key": long}, {"key": "OK", "subs": [long, "Fine"]}]})
    s = (await client.get("/api/v1/tickets/settings")).json()
    assert [p["key"] for p in s["projects"]] == ["OK"] and s["projects"][0]["subs"] == ["Fine"]
    assert (await client.post(T, json=GOOD | {"project": long}, headers=HDR)).status_code == 422
