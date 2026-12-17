"""Tickets, step 3: change a ticket with a reason (Activity + audit), reopen rules, delete (super admin)."""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import T, raise_, uid
from tests.helpers.tickets_settings import body, boss, save


async def patch(client, tid, **body):
    return await client.patch(f"{T}/{tid}", json={"reason": "because"} | body, headers=HDR)


async def kinds(tid) -> list[str]:
    async with AsyncSessionLocal() as db:
        return [
            e.kind
            for e in (
                await db.scalars(
                    select(TicketEvent).where(TicketEvent.ticket_id == tid).order_by(TicketEvent.id)
                )
            ).all()
        ]


async def test_anyone_changes_fields_with_a_reason_and_each_shows_in_activity(client):
    await make_user("e@kjsindia.com")
    await make_user("f@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    await login(client, "f@kjsindia.com")  # not the raiser, not an assignee
    r = await patch(client, t["id"], status="In progress", severity="High", reason="  Started on it  ")
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["severity"]) == ("In progress", "High")
    assert await kinds(t["id"]) == ["created", "status", "severity"]
    ev = (await client.get(f"{T}/{t['id']}/events")).json()
    assert ev[1]["detail"] == {"from": "Open", "to": "In progress"} and ev[1]["reason"] == "Started on it"
    assert ev[1]["actor"]["id"] == await uid("f@kjsindia.com")
    async with AsyncSessionLocal() as db:
        audit = (await db.scalars(select(AuditLog).where(AuditLog.action == "ticket.update"))).all()
        assert (
            len(audit) == 1
            and audit[0].before["status"] == "Open"
            and audit[0].after["status"] == "In progress"
        )


async def test_reason_is_required_and_nothing_changed_is_refused(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await patch(client, t["id"], status="Open", reason=" ")).status_code == 422
    r = await patch(client, t["id"], status="Open")
    assert r.status_code == 422 and r.json()["code"] == "nothing_changed"
    assert (await patch(client, t["id"], status="Nope")).status_code == 422
    assert await kinds(t["id"]) == ["created"]


async def test_members_added_and_removed_in_one_change(client):
    for e in ("e@kjsindia.com", "a@kjsindia.com", "b@kjsindia.com"):
        await make_user(e)
    await login(client, "e@kjsindia.com")
    a, b = await uid("a@kjsindia.com"), await uid("b@kjsindia.com")
    t = await raise_(client, assignee_id=a)
    r = await patch(client, t["id"], add_members=[b, b], remove_members=[a])
    # Taking the assignee off the members leaves the ticket unassigned (decided 17 Dec)
    assert [p["id"] for p in r.json()["members"]] == [b] and r.json()["assignee"] is None
    evs = (await client.get(f"{T}/{t['id']}/events")).json()
    assert [e["kind"] for e in evs[-2:]] == ["assignee", "members"]
    assert evs[-2]["detail"] == {"from": a, "to": None} and evs[-2]["names"] == {str(a): "a"}
    assert evs[-1]["detail"] == {"added": [b], "removed": [a]}
    assert evs[-1]["names"] == {str(a): "a", str(b): "b"}
    # Removing everyone leaves nobody linked (allowed)
    assert (await patch(client, t["id"], remove_members=[b])).json()["members"] == []
    # Removing someone who isn't on it, or adding someone already on it: nothing changed
    assert (await patch(client, t["id"], remove_members=[a])).status_code == 422


async def test_project_change_clears_the_old_sub_project(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, sub_project="Network")
    r = await patch(client, t["id"], project="HR_DESK")
    assert r.json()["sub_project"] is None
    assert (await patch(client, t["id"], sub_project="Network")).status_code == 422  # not an HR_DESK sub
    assert (await patch(client, t["id"], sub_project="Payroll")).json()["sub_project"] == "Payroll"
    assert (await patch(client, t["id"], sub_project=None)).json()["sub_project"] is None


async def test_done_sets_done_at_and_reopen_is_for_the_raiser_or_an_admin(client):
    await make_user("raiser@kjsindia.com")
    await make_user("other@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client)
    await login(client, "other@kjsindia.com")
    r = await patch(client, t["id"], status="Resolved")
    assert r.json()["done_at"] is not None
    assert (await patch(client, t["id"], status="Closed")).json()[
        "done_at"
    ] is not None  # done to done: allowed
    r = await patch(client, t["id"], status="Open")
    assert r.status_code == 403 and r.json()["code"] == "reopen_not_allowed"
    await login(client, "raiser@kjsindia.com")
    r = await patch(client, t["id"], status="Open", reason="Still broken")
    assert r.status_code == 200 and r.json()["done_at"] is None
    await patch(client, t["id"], status="Closed")
    await login(client, "admin@kjsindia.com")
    assert (await patch(client, t["id"], status="In progress")).status_code == 200


async def test_title_and_description_follow_the_word_limits(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await patch(client, t["id"], title="Too short")).status_code == 422
    assert (await patch(client, t["id"], description="only three words")).status_code == 422
    assert (await patch(client, t["id"], title="Printer on floor three jammed")).status_code == 200
    assert (await patch(client, t["id"], title=None)).status_code == 422  # null = leave it: nothing changed


async def test_escalated_flag(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await patch(client, t["id"], escalated=True)).json()["escalated"] is True
    assert (await client.get(T, params={"escalated": True})).json()["total"] == 1


async def test_two_changes_at_once_are_both_applied(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    r1, r2 = await asyncio.gather(patch(client, t["id"], severity="High"), patch(client, t["id"], kind="Bug"))
    assert r1.status_code == r2.status_code == 200
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert (got["severity"], got["kind"]) == ("High", "Bug")


async def test_only_the_super_admin_deletes_and_the_row_stays(client):
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        r = await client.request("DELETE", f"{T}/{t['id']}", json={"reason": "dup"}, headers=HDR)
        assert r.status_code == 403, who
    await login(client, "tech@kjsindia.com")
    assert (
        await client.request("DELETE", f"{T}/{t['id']}", json={"reason": ""}, headers=HDR)
    ).status_code == 422
    r = await client.request("DELETE", f"{T}/{t['id']}", json={"reason": "Duplicate of KJS-1"}, headers=HDR)
    assert r.status_code == 204
    assert (await client.get(f"{T}/{t['id']}")).status_code == 404
    assert (await patch(client, t["id"], status="Open")).status_code == 404
    assert (await client.get(f"{T}/{t['id']}/events")).status_code == 404
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).deleted_at is not None
        assert (
            await db.scalars(select(AuditLog).where(AuditLog.action == "ticket.delete"))
        ).first() is not None


async def test_create_and_take_leave_audit_rows(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    await client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        acts = sorted(
            a.action
            for a in (await db.scalars(select(AuditLog).where(AuditLog.entity_type == "ticket"))).all()
        )
    assert acts == ["ticket.create", "ticket.take"]


async def test_logged_out_cannot_change(client):
    assert (
        await client.patch(f"{T}/1", json={"reason": "x", "status": "Open"}, headers=HDR)
    ).status_code == 401
    assert (await client.get(f"{T}/1/events")).status_code == 401


async def test_a_disabled_person_cannot_be_added(client):
    await make_user("e@kjsindia.com")
    await make_user("gone@kjsindia.com", status="disabled")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    r = await patch(client, t["id"], add_members=[await uid("gone@kjsindia.com")])
    assert r.status_code == 422
    r = await patch(client, t["id"], assignee_id=await uid("gone@kjsindia.com"))
    assert r.status_code == 422
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(TicketAssignee))).all() == []


async def test_take_and_a_change_adding_the_same_person_at_once_never_fail(client):
    await signed_in(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    for _ in range(3):
        t = await raise_(client)
        rs = await asyncio.gather(
            client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR),
            patch(client, t["id"], assignee_id=me),
        )
        assert all(r.status_code in (200, 422) for r in rs), [
            r.text for r in rs
        ]  # 422: already the assignee through the other
        got = (await client.get(f"{T}/{t['id']}")).json()
        assert got["assignee"]["id"] == me and [p["id"] for p in got["members"]] == [me]


async def test_only_leaving_open_or_someone_elses_comment_is_a_response(client):
    """Assigning (Assign to me, or adding people) and changing severity, type or project is not a reply."""
    await make_user("raiser@kjsindia.com")
    await make_user("helper@kjsindia.com")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client)
    assert (await patch(client, t["id"], severity="High")).json()["first_response_at"] is None  # the raiser
    await login(client, "helper@kjsindia.com")
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "on it"}, headers=HDR)
    assert r.status_code == 200 and r.json()["first_response_at"] is None  # Assign to me
    assert (await patch(client, t["id"], severity="Low")).json()["first_response_at"] is None
    assert (await patch(client, t["id"], add_members=[await uid("raiser@kjsindia.com")])).json()[
        "first_response_at"
    ] is None
    first = (await patch(client, t["id"], status="In progress")).json()["first_response_at"]
    assert first is not None  # left Open
    assert (await patch(client, t["id"], status="On hold")).json()["first_response_at"] == first  # kept


async def test_the_raiser_moving_their_own_ticket_off_open_is_a_response(client):
    """Someone who raised a ticket for themselves is the only one who updates it."""
    await signed_in(client, "self@kjsindia.com")
    t = await raise_(client)
    r = await client.post(f"{T}/{t['id']}/comments", json={"body": "more details"}, headers=HDR)
    assert r.status_code in (200, 201), r.text
    assert (await client.get(f"{T}/{t['id']}")).json()["first_response_at"] is None  # own comment: no
    assert (await patch(client, t["id"], status="In progress")).json()["first_response_at"] is not None


async def test_a_status_change_is_a_response_after_the_statuses_are_reordered(client):
    """Old tickets stay in Open when the super admin puts another status first: moving them still counts."""
    cur = await boss(client)
    t = await raise_(client)  # Open, the first status today
    order = sorted(cur["statuses"], key=lambda s: s["key"] != "In progress")  # In progress first, Open second
    assert (await save(client, body(cur, statuses=order))).status_code == 200
    got = await patch(client, t["id"], status="On hold")
    assert got.status_code == 200, got.text
    assert got.json()["first_response_at"] is not None
