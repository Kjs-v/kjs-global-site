"""One assignee per ticket (or none) and a Members list (decided 17 Dec). Tries to break it on purpose."""

import asyncio
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal
from app.jobs.runner import run_job
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import reminder_service, ticket_service, ticket_sla_service, ticket_work_service
from tests.conftest import HDR, login, make_user
from tests.helpers.board_people import _body, _team
from tests.helpers.complaints import GOOD as REPORT
from tests.helpers.tickets_list import GOOD, T, raise_, uid
from tests.helpers.tickets_sla import age, kinds, settings


def daytime(monkeypatch):
    monkeypatch.setattr(ticket_sla_service, "in_job_hours", lambda: True)


async def people(client, tid: int) -> tuple[int | None, list[int]]:
    t = (await client.get(f"{T}/{tid}")).json()
    return (t["assignee"] or {}).get("id"), [p["id"] for p in t["members"]]


async def patch(client, tid: int, **body):
    return await client.patch(f"{T}/{tid}", json={"reason": "team change"} | body, headers=HDR)


async def team(client, *names: str) -> list[int]:
    for n in ("e", *names):
        await make_user(f"{n}@kjsindia.com")
    await login(client, "e@kjsindia.com")
    return [await uid(f"{n}@kjsindia.com") for n in names]


# ---------- The switch-over (migration 0072) ----------


async def test_the_update_makes_the_first_assigned_the_assignee(client):
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0072_ticket_assignee.py"
    spec = importlib.util.spec_from_file_location("m0072", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    a, b, c, gone = await team(client, "a", "b", "c", "gone")
    t1, t2, t3 = await raise_(client), await raise_(client), await raise_(client)
    t4, t5 = await raise_(client), await raise_(client)
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:  # as on the day of the update: several people, no assignee yet
        (await db.get(User, gone)).status = "disabled"
        for tid, rows in (
            (t1["id"], [(a, 5), (b, 60), (c, 30)]),  # b was first
            (t2["id"], [(c, 10), (a, 10)]),  # same moment: the lowest id wins
            (t4["id"], [(gone, 90), (c, 20), (a, 5)]),  # first one left: the first ACTIVE one (c) gets it
            (t5["id"], [(gone, 90)]),  # only someone who left: they stay the assignee (nobody else to pick)
        ):
            for user_id, ago in rows:
                db.add(
                    TicketAssignee(ticket_id=tid, user_id=user_id, assigned_at=now - timedelta(minutes=ago))
                )
        await db.commit()
        await db.execute(text(m.FIRST_ASSIGNED))
        await db.commit()
        got = {t.id: t.assignee_id for t in (await db.scalars(select(Ticket))).all()}
    assert got == {t1["id"]: b, t2["id"]: min(a, c), t3["id"]: None, t4["id"]: c, t5["id"]: gone}
    # t3: nobody on it, stays unassigned
    assert sorted((await people(client, t1["id"]))[1]) == sorted([a, b, c])  # every member kept


async def test_the_update_picks_the_step_head_on_a_board_ticket(client):
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0072_ticket_assignee.py"
    spec = importlib.util.spec_from_file_location("m0072", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ids = await _team()
    await login(client, "owner@kjsindia.com")
    body = _body(ids, member_ids=[ids["blend"], ids["extra"]], head_ids=[ids["extra"]])
    assert (await client.post("/api/v1/boards", json=body, headers=HDR)).status_code == 201
    async with AsyncSessionLocal() as db:  # as before the update: both saved at one moment, no assignee
        t = await db.scalar(select(Ticket).where(Ticket.source == "board", Ticket.title.contains("Weigh")))
        t.assignee_id = None
        for row in (await db.scalars(select(TicketAssignee).where(TicketAssignee.ticket_id == t.id))).all():
            row.assigned_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
        await db.commit()
        await db.execute(text(m.FIRST_ASSIGNED))
        await db.commit()
        await db.refresh(t)
    assert t.assignee_id == ids["extra"]  # the head, though blend has the lower id


# ---------- Assign, reassign, unassign ----------


async def test_reassigning_keeps_the_one_before_as_a_member(client):
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a)
    assert (await patch(client, t["id"], assignee_id=b)).status_code == 200
    assert await people(client, t["id"]) == (b, [a, b])
    assert "ticket.assigned" in await kinds("b@kjsindia.com")
    # Back to a: no second member row for a
    await patch(client, t["id"], assignee_id=a)
    assert await people(client, t["id"]) == (a, [a, b])


async def test_explicit_null_unassigns_and_leaving_it_out_changes_nothing(client):
    (a,) = await team(client, "a")
    t = await raise_(client, assignee_id=a)
    r = await patch(client, t["id"], severity="Low")  # no assignee_id sent
    assert r.status_code == 200 and r.json()["assignee"]["id"] == a
    r = await patch(client, t["id"], assignee_id=None)
    assert r.status_code == 200 and r.json()["assignee"] is None
    assert [p["id"] for p in r.json()["members"]] == [a]  # still linked
    assert (
        await patch(client, t["id"], assignee_id=None)
    ).status_code == 422  # already unassigned: nothing changed


async def test_removing_the_assignee_from_members_leaves_it_unassigned(client):
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a, member_ids=[b])
    r = await patch(client, t["id"], remove_members=[a])
    assert r.status_code == 200 and r.json()["assignee"] is None
    assert [p["id"] for p in r.json()["members"]] == [b]
    # Picking b as assignee and taking b off in the same save: b is the assignee (the pick wins)
    r = await patch(client, t["id"], assignee_id=b, remove_members=[b])
    assert r.json()["assignee"]["id"] == b and [p["id"] for p in r.json()["members"]] == [b]


async def test_inactive_or_missing_people_are_refused_and_nothing_is_half_saved(client):
    (a,) = await team(client, "a")
    await make_user("gone@kjsindia.com", status="disabled")
    await login(client, "e@kjsindia.com")
    gone = await uid("gone@kjsindia.com")
    t = await raise_(client, assignee_id=a)
    for body in ({"assignee_id": gone}, {"assignee_id": 99999999}, {"add_members": [gone]}):
        r = await patch(client, t["id"], **body, severity="Low")
        assert r.status_code == 422, body
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert got["assignee"]["id"] == a and got["severity"] == "Medium"  # the severity didn't change either
    for body in ({"assignee_id": gone}, {"member_ids": [gone]}):
        assert (await client.post(T, json=GOOD | body, headers=HDR)).status_code == 422


async def test_two_assign_to_me_at_once_leave_one_assignee(client):
    await team(client, "a", "b")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    await make_user("x@kjsindia.com")
    rs = await asyncio.gather(
        *(client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR) for _ in range(4))
    )
    assert all(r.status_code == 200 for r in rs), [r.text for r in rs]
    e = await uid("e@kjsindia.com")
    assert await people(client, t["id"]) == (e, [e])
    async with AsyncSessionLocal() as db:
        ev = (await db.scalars(select(TicketEvent).where(TicketEvent.kind == "assignee"))).all()
    assert len(ev) == 1  # the repeats changed nothing


async def test_take_tells_the_one_before_and_the_raiser(client):
    (a,) = await team(client, "a")
    t = await raise_(client, assignee_id=a)
    await make_user("helper@kjsindia.com")
    await login(client, "helper@kjsindia.com")
    r = await client.post(f"{T}/{t['id']}/take", json={"reason": "covering"}, headers=HDR)
    assert r.json()["assignee"]["id"] == await uid("helper@kjsindia.com")
    assert (await kinds("a@kjsindia.com"))[-1] == "ticket.updated"
    assert (await kinds("e@kjsindia.com"))[-1] == "ticket.updated"


# ---------- Who counts as "assigned": the assignee only ----------


async def test_mine_and_the_assignee_filter_count_the_assignee_not_members(client):
    (a,) = await team(client, "a")
    await raise_(client, assignee_id=a)  # a is the assignee
    e = await uid("e@kjsindia.com")
    await raise_(client, assignee_id=a, member_ids=[e])  # e only a member
    await raise_(client, member_ids=[e])  # e a member, nobody the assignee
    body = (await client.get(T)).json()
    assert body["counts"]["mine"] == 0 and body["counts"]["unassigned"] == 1
    assert (await client.get(T, params={"assignee": e})).json()["total"] == 0
    assert (await client.get(T, params={"assignee": a})).json()["total"] == 2
    assert (await client.get(T, params={"assignee": 0})).json()["total"] == 1
    await login(client, "a@kjsindia.com")
    assert (await client.get(T)).json()["counts"]["mine"] == 2


async def test_a_comment_tells_the_assignee_and_members_once_each(client):
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a, member_ids=[b, a])
    await make_user("other@kjsindia.com")
    await login(client, "other@kjsindia.com")
    r = await client.post(
        f"{T}/{t['id']}/comments", json={"body": "Printer fixed now", "mention_ids": []}, headers=HDR
    )
    assert r.status_code == 201, r.text
    for who in ("a", "b", "e"):  # e raised it
        assert (await kinds(f"{who}@kjsindia.com")).count("ticket.comment") == 1, who


async def test_a_status_change_tells_the_assignee_and_members(client):
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a, member_ids=[b])
    await make_user("other@kjsindia.com")
    await login(client, "other@kjsindia.com")
    assert (await patch(client, t["id"], status="In progress")).status_code == 200
    for who in ("a", "b", "e"):
        assert (await kinds(f"{who}@kjsindia.com"))[-1] == "ticket.updated", who


# ---------- Tickets other work raises ----------


async def test_a_report_gives_members_and_no_assignee(client):
    a, b = await team(client, "a", "b")
    await settings(
        {"report": {"assignee_ids": [a, b], "kind": "Bug", "project": "EMP_PORTAL", "severity": "Medium"}}
    )
    r = await client.post("/api/v1/complaints", json=REPORT, headers=HDR)
    assert r.status_code == 201, r.text
    assert await people(client, r.json()["id"]) == (None, [a, b])
    assert "ticket.assigned" in await kinds("a@kjsindia.com")  # told they were added


async def test_a_board_ticket_gives_the_first_person_and_the_rest_as_members(client):
    a, b, c = await team(client, "a", "b", "c")
    async with AsyncSessionLocal() as db:
        me = await db.get(User, await uid("e@kjsindia.com"))
        out = await ticket_work_service.work_ticket(
            db,
            me,
            title="Cut the fabric",
            description="Step one",
            assignee_ids=[b, a, b, c],
            source="board",
            page_path=ticket_work_service.board_path("B-1", 7),
        )
        await db.commit()
    got, members = await people(client, out["id"])
    assert got == b and sorted(members) == sorted([a, b, c])  # raised at one moment: members by name
    # The board takes b off the step: the step's people keep the work, the head (c) gets it
    async with AsyncSessionLocal() as db:
        me = await db.get(User, await uid("e@kjsindia.com"))
        n = await ticket_work_service.work_people(
            db, me, ticket_work_service.board_path("B-1", 7), "moved", remove=[b], heads=[c]
        )
        await db.commit()
    assert n == 1 and await people(client, out["id"]) == (c, [a, c])
    assert "ticket.assigned" in await kinds("c@kjsindia.com")


async def test_a_board_step_keeps_its_work_when_the_assignee_goes_or_leaves(client):
    a, b, c, d = await team(client, "a", "b", "c", "d")
    path = ticket_work_service.board_path("B-2", 9)

    async def run(**kw):
        async with AsyncSessionLocal() as db:
            me = await db.get(User, await uid("e@kjsindia.com"))
            await ticket_work_service.work_people(db, me, path, "step people changed", **kw)
            await db.commit()

    async with AsyncSessionLocal() as db:
        me = await db.get(User, await uid("e@kjsindia.com"))
        out = await ticket_work_service.work_ticket(
            db,
            me,
            title="Stitch",
            description="Step two",
            assignee_ids=[a, b],
            source="board",
            page_path=path,
        )
        await db.commit()
    # No head given: the next person still on the step gets it, not Unassigned
    await run(remove=[a])
    assert (await people(client, out["id"]))[0] == b
    # The assignee left the company: adding someone hands it on (it would look unassigned and go to anyone)
    async with AsyncSessionLocal() as db:
        (await db.get(User, b)).status = "disabled"
        await db.commit()
    await run(add=[c, d], heads=[d])
    assert (await people(client, out["id"]))[0] == d
    # A head who isn't on the step (or left) is never picked; the next active head is
    await run(remove=[d], heads=[d, b, c])
    assert (await people(client, out["id"]))[0] == c  # d taken off, b left: c
    # Unassigned on purpose: taking someone else off the step doesn't hand it out again
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, out["id"])).assignee_id = None
        await db.commit()
    await run(remove=[b], heads=[c])
    assert (await people(client, out["id"]))[0] is None
    # Everyone gone: Unassigned
    await run(remove=[c, b])
    assert (await people(client, out["id"])) == (None, [])


async def test_a_board_step_starts_with_its_head_as_the_assignee(client):
    ids = await _team()
    await login(client, "owner@kjsindia.com")
    # extra is the head: added after blend, and not the lowest id
    body = _body(ids, member_ids=[ids["blend"], ids["extra"]], head_ids=[ids["extra"]])
    assert (await client.post("/api/v1/boards", json=body, headers=HDR)).status_code == 201
    async with AsyncSessionLocal() as db:
        t = await db.scalar(select(Ticket).where(Ticket.source == "board", Ticket.title.contains("Weigh")))
    got, members = await people(client, t.id)
    assert got == ids["extra"] and sorted(members) == sorted([ids["blend"], ids["extra"]])


async def test_report_tickets_remind_and_escalate_to_their_members(client, monkeypatch):
    daytime(monkeypatch)
    a, b, gone = await team(client, "a", "b", "gone")
    async with AsyncSessionLocal() as db:
        (await db.get(User, gone)).status = "disabled"
        await db.commit()
    await settings(
        {
            "report": {
                "assignee_ids": [a, b, gone],
                "kind": "Bug",
                "project": "EMP_PORTAL",
                "severity": "Critical",
            }
        }
    )
    r = await client.post("/api/v1/complaints", json=REPORT, headers=HDR)
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    await age(tid, 3 * 60 + 20)  # Critical resolves in 4 h: 40 minutes left
    async with AsyncSessionLocal() as db:
        assert (await reminder_service.ticket_due_reminders(db))["told"] == 2  # a and b; not the one who left
    for who in ("a", "b"):
        assert "ticket.due_soon" in await kinds(f"{who}@kjsindia.com")
    await age(tid, 5 * 60)  # late now
    # Auto-assign off, or it would give the ticket an assignee first (a known item, not this change)
    await settings({"auto_assign": {"enabled": False, "after_minutes": 30}})
    assert (await run_job("ticket_watch"))["escalated"] == 1
    for who in ("a", "b"):
        assert "ticket.escalated" in await kinds(f"{who}@kjsindia.com"), who
    # An assignee again: only they are reminded, the members are not
    async with AsyncSessionLocal() as db:
        t = await db.get(Ticket, tid)
        assert await ticket_service.on_it(db, t) == [a, b]
        t.assignee_id = b
        await db.commit()
        assert await ticket_service.on_it(db, t) == [b]


# ---------- Auto-assign ----------


async def test_auto_assign_skips_a_ticket_with_an_active_assignee(client, monkeypatch):
    daytime(monkeypatch)
    (a,) = await team(client, "a")
    t = await raise_(client, assignee_id=a)
    await age(t["id"], 120)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0
    # Only members, no assignee (like Report a problem): the members' job, not handed out (decided 17 Dec)
    t2 = await raise_(client, member_ids=[a])
    await age(t2["id"], 120)
    async with AsyncSessionLocal() as db:
        for e in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t2["id"]))).all():
            e.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0
    assert (await people(client, t2["id"]))[0] is None
    # Its members all left: nobody is on it any more, so it is given out
    async with AsyncSessionLocal() as db:
        (await db.get(User, a)).status = "disabled"
        await db.commit()
    # 2: t2, and t too (its assignee a left, so it is waiting for someone as well)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 2
    got, _ = await people(client, t2["id"])
    assert got not in (None, a)


async def test_auto_assign_hands_out_a_ticket_whose_assignee_left_even_with_members(client, monkeypatch):
    daytime(monkeypatch)
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a)
    await patch(client, t["id"], assignee_id=b)  # a stays a member
    async with AsyncSessionLocal() as db:
        (await db.get(User, b)).status = "disabled"
        for ev in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))).all():
            ev.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        (await db.get(Ticket, t["id"])).created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
    # Not a members-only ticket (it has an assignee, who left): waiting for someone, so it is handed out
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1
    assert (await people(client, t["id"]))[0] not in (None, b)


async def test_auto_assign_never_gives_it_back_to_someone_who_unassigned_themselves(client, monkeypatch):
    daytime(monkeypatch)
    (b,) = await team(client, "b")
    e = await uid("e@kjsindia.com")
    t = await raise_(client, assignee_id=e)  # e raised it and had it: e has the fewest open, but stepped back
    await patch(client, t["id"], assignee_id=None)
    # Off the members too (a member left on it would make it the members' job): now it is waiting for someone
    await patch(client, t["id"], remove_members=[e])
    async with AsyncSessionLocal() as db:
        for ev in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))).all():
            ev.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        (await db.get(Ticket, t["id"])).created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1
    assert (await people(client, t["id"]))[0] == b


async def test_the_activity_tab_names_the_people(client):
    a, b = await team(client, "a", "b")
    t = await raise_(client, assignee_id=a)
    await patch(client, t["id"], assignee_id=b, add_members=[a])
    evs = (await client.get(f"{T}/{t['id']}/events")).json()
    ev = next(x for x in evs if x["kind"] == "assignee")
    assert ev["detail"] == {"from": a, "to": b} and ev["names"] == {str(a): "a", str(b): "b"}
