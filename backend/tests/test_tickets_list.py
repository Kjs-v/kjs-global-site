"""Tickets, step 2: raise a ticket, the list (filters, search, sort, pages, tiles) and Take it."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_list import GOOD, T, raise_, uid

# ---------- Raise ----------


async def test_any_staff_member_raises_a_ticket_without_assignees(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, sub_project="Network")
    assert t["label"] == f"KJS-{t['number']}" and t["status"] == "Open" and t["assignee"] is None
    assert t["members"] == []
    assert t["created_by"]["id"] == await uid("e@kjsindia.com")
    assert t["response_due"] and t["resolution_due"]  # Medium: 4 h / 27 h
    async with AsyncSessionLocal() as db:
        ev = (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))).all()
        assert [e.kind for e in ev] == ["created"]


async def test_raise_with_one_assignee_and_members(client):
    for e in ("e@kjsindia.com", "a@kjsindia.com", "b@kjsindia.com"):
        await make_user(e)
    await login(client, "e@kjsindia.com")
    a, b = await uid("a@kjsindia.com"), await uid("b@kjsindia.com")
    t = await raise_(
        client, assignee_id=a, member_ids=[b, a, b]
    )  # a repeat counts once; the assignee is a member
    assert t["assignee"]["id"] == a
    assert [p["id"] for p in t["members"]] == [a, b]


async def test_raise_refuses_bad_values(client):
    await make_user("e@kjsindia.com")
    await make_user("gone@kjsindia.com", status="disabled")
    await login(client, "e@kjsindia.com")
    cases = [
        ({"title": "Too short"}, 422),
        ({"description": "Only four words here"}, 422),
        ({"severity": "Urgent"}, 422),
        ({"kind": "Story"}, 422),
        ({"project": "MARS"}, 422),
        ({"sub_project": "Payroll"}, 422),  # a sub project of another project
        ({"assignee_id": 999999}, 422),
        ({"assignee_id": await uid("gone@kjsindia.com")}, 422),  # not active
        ({"member_ids": [await uid("gone@kjsindia.com")]}, 422),  # not active
        ({"assignee_id": [1]}, 422),  # one person, not a list
    ]
    for change, code in cases:
        r = await client.post(T, json=GOOD | change, headers=HDR)
        assert r.status_code == code, (change, r.text)
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Ticket))).all() == []  # nothing half saved


async def test_word_limits_come_from_the_ini(client, monkeypatch):
    await signed_in(client, "e@kjsindia.com")
    monkeypatch.setenv("KJS__TICKETS__MIN_TITLE_WORDS", "1")
    ini.reload_now()
    await raise_(client, title="Printer")


# ---------- List ----------


async def test_everyone_sees_every_ticket_and_the_tiles(client):
    await make_user("e@kjsindia.com")
    await make_user("f@kjsindia.com")
    await login(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    await raise_(client)
    await raise_(client, assignee_id=me)
    await login(client, "f@kjsindia.com")
    r = await client.get(T)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert body["counts"]["open"] == 2 and body["counts"]["unassigned"] == 1 and body["counts"]["mine"] == 0
    assert body["counts"]["by_status"] == {"Open": 2}


async def test_filters_search_and_unassigned(client):
    await signed_in(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        (await db.get(User, me)).name = "Ravi Kumar"
        await db.commit()
    a = await raise_(client, severity="Critical", assignee_id=me)
    b = await raise_(client, title="Payroll export shows wrong month", project="HR_DESK")
    got = lambda r: [t["id"] for t in r.json()["items"]]  # noqa: E731
    assert got(await client.get(T, params={"severity": "Critical"})) == [a["id"]]
    assert got(await client.get(T, params={"project": ["HR_DESK", "KOKO"]})) == [b["id"]]
    assert got(await client.get(T, params={"assignee": 0})) == [b["id"]]
    assert sorted(got(await client.get(T, params={"assignee": [0, me]}))) == sorted([a["id"], b["id"]])
    assert got(await client.get(T, params={"q": "payroll"})) == [b["id"]]
    assert got(await client.get(T, params={"q": "ravi"})) == [a["id"]]  # assignee name
    assert got(await client.get(T, params={"q": a["label"].lower()})) == [a["id"]]  # number with prefix
    assert got(await client.get(T, params={"q": "100%_\\"})) == []  # wildcards are plain text


async def test_sort_by_severity_uses_the_list_order_and_pages(client):
    await signed_in(client, "e@kjsindia.com")
    for s in ("Low", "Critical", "Medium", "High"):
        await raise_(client, severity=s)
    r = await client.get(T, params={"sort": "severity", "desc": False, "size": 3})
    assert [t["severity"] for t in r.json()["items"]] == ["Critical", "High", "Medium"]
    r = await client.get(T, params={"sort": "severity", "desc": False, "size": 3, "page": 2})
    assert [t["severity"] for t in r.json()["items"]] == ["Low"] and r.json()["total"] == 4
    assert (await client.get(T, params={"sort": "nonsense"})).status_code == 422


async def test_closed_tickets_come_last_whatever_the_sort(client):
    await signed_in(client, "e@kjsindia.com")
    a = await raise_(client, title="Closed order ticket A", severity="Low")
    b = await raise_(client, title="Closed order ticket B", severity="Medium")
    c = await raise_(client, title="Closed order ticket C", severity="Critical")
    r = await client.patch(f"{T}/{c['id']}", json={"reason": "fixed", "status": "Closed"}, headers=HDR)
    assert r.status_code == 200, r.text

    async def order(**params) -> list[int]:
        return [t["id"] for t in (await client.get(T, params=params)).json()["items"]]

    assert await order() == [b["id"], a["id"], c["id"]]  # newest first, but the closed one at the bottom
    assert await order(sort="created", desc=False) == [a["id"], b["id"], c["id"]]
    assert await order(sort="severity", desc=False) == [b["id"], a["id"], c["id"]]  # Critical, but closed
    # Only closed tickets (a filter): the usual order among them
    d = await raise_(client, title="Closed order ticket D")
    await client.patch(f"{T}/{d['id']}", json={"reason": "fixed", "status": "Resolved"}, headers=HDR)
    assert await order(status=["Closed", "Resolved"]) == [d["id"], c["id"]]


async def test_response_sla_sort_puts_answered_tickets_after_the_ones_still_waiting(client):
    await signed_in(client, "e@kjsindia.com")
    old = await raise_(client, title="Answered long ago ticket", severity="Medium")  # due first
    new = await raise_(client, title="Still waiting reply ticket", severity="Medium")
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, old["id"])).first_response_at = datetime.now(timezone.utc)
        await db.commit()

    async def order(**params) -> list[int]:
        return [t["id"] for t in (await client.get(T, params=params)).json()["items"]]

    # Soonest due first, but the answered one (its clock stopped) goes after the one still waiting, both ways
    assert await order(sort="response_due", desc=False) == [new["id"], old["id"]]
    assert await order(sort="response_due", desc=True) == [new["id"], old["id"]]
    # Other sorts don't care about the reply: the resolution clock still runs for both
    assert await order(sort="resolution_due", desc=False) == [old["id"], new["id"]]
    # Closed still goes after everything, answered or not
    await client.patch(f"{T}/{new['id']}", json={"reason": "fixed", "status": "Closed"}, headers=HDR)
    assert await order(sort="response_due", desc=False) == [old["id"], new["id"]]


async def test_breached_tile_and_date_filter(client):
    await signed_in(client, "e@kjsindia.com")
    old = await raise_(client, severity="Critical")  # resolve in 4 h
    async with AsyncSessionLocal() as db:
        t = await db.get(Ticket, old["id"])
        t.created_at = datetime.now(timezone.utc) - timedelta(days=3)
        await db.commit()
    await raise_(client)
    body = (await client.get(T)).json()
    assert body["counts"]["breached"] == 1
    today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    r = await client.get(T, params={"date_from": today, "date_to": today})
    assert old["id"] not in [t["id"] for t in r.json()["items"]] and r.json()["total"] == 1


async def test_deleted_tickets_are_not_listed_or_opened(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await client.get(T)).json()["total"] == 0
    assert (await client.get(f"{T}/{t['id']}")).status_code == 404
    assert (await client.get(f"{T}/99999999999")).status_code == 422  # beyond the column, not a 500


async def test_page_size_is_capped_by_the_ini(client, monkeypatch):
    await signed_in(client, "e@kjsindia.com")
    monkeypatch.setenv("KJS__TICKETS__PAGE_SIZE_MAX", "10")
    ini.reload_now()
    assert (await client.get(T, params={"size": 400})).json()["size"] == 10


# ---------- Take it ----------


async def test_take_makes_me_the_assignee_and_keeps_the_one_before_as_a_member(client):
    await make_user("e@kjsindia.com")
    await make_user("f@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, assignee_id=await uid("e@kjsindia.com"))
    await login(client, "f@kjsindia.com")
    assert (await client.post(f"{T}/{t['id']}/take", json={"reason": "  "}, headers=HDR)).status_code == 422
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "I know this printer"}, headers=HDR)
    assert r.status_code == 200, r.text
    f = await uid("f@kjsindia.com")
    assert r.json()["assignee"]["id"] == f and len(r.json()["members"]) == 2
    again = await client.post(f"{T}/{t['id']}/take", json={"reason": "again"}, headers=HDR)
    assert again.json()["assignee"]["id"] == f and len(again.json()["members"]) == 2  # no second row
    async with AsyncSessionLocal() as db:
        ev = (
            await db.scalars(
                select(TicketEvent).where(TicketEvent.ticket_id == t["id"], TicketEvent.kind == "assignee")
            )
        ).all()
        assert len(ev) == 1 and ev[0].reason == "I know this printer"
        assert len((await db.scalars(select(TicketAssignee))).all()) == 2


async def test_take_a_missing_ticket_is_404(client):
    await signed_in(client, "e@kjsindia.com")
    r = await client.post(f"{T}/424242/take", json={"reason": "mine"}, headers=HDR)
    assert r.status_code == 404


async def test_logged_out_and_area_off(client, monkeypatch):
    assert (await client.get(T)).status_code == 401
    assert (await client.post(T, json=GOOD, headers=HDR)).status_code in (401, 403)
    await signed_in(client, "e@kjsindia.com")
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    r = await client.get(T)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- Review fixes (PR #47) ----------


async def test_odd_input_is_a_422_or_empty_never_a_500(client):
    await signed_in(client, "e@kjsindia.com")
    await raise_(client)
    assert (await client.get(T, params={"date_to": "9999-12-31"})).status_code == 422
    assert (await client.get(T, params={"date_from": "0001-01-01"})).status_code == 422
    assert (await client.get(T, params={"assignee": 99999999999})).status_code == 422
    r = await client.post(T, json=GOOD | {"assignee_id": 99999999999}, headers=HDR)
    assert r.status_code == 422
    for q in ("²", "KJS-²", "KJS-", "٣"):
        r = await client.get(T, params={"q": q})
        assert r.status_code == 200 and r.json()["total"] == 0, (q, r.text)


async def test_a_done_ticket_cannot_be_taken(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).status = "Closed"
        await db.commit()
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "late click"}, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "ticket_done"
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(TicketAssignee))).all() == []


async def test_no_severities_means_nothing_is_past_sla(client):
    from app.models.ticket import TicketSettings
    from app.services import ticket_settings_service

    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).created_at = datetime.now(timezone.utc) - timedelta(days=30)
        await ticket_settings_service.get_row(db)
        (await db.get(TicketSettings, 1)).data = {"severities": []}
        await db.commit()
    body = (await client.get(T)).json()
    assert body["counts"]["open"] == 1 and body["counts"]["breached"] == 0
