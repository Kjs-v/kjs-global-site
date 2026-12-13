"""Tickets, edge round 3 (steps 5 and 6): links, chat, sub-tickets, the P1 alert and the watch job, pushed to break."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.jobs.runner import run_job
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import ticket_sla_service
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_list import GOOD, T, raise_, uid
from tests.helpers.tickets_sla import age, kinds, settings


async def staff(client, email="e@kjsindia.com", **kw):
    await make_user(email, **kw)
    await login(client, email)


def daytime(monkeypatch, day=True):
    monkeypatch.setattr(ticket_sla_service, "in_job_hours", lambda: day)


async def soft_delete(tid: int) -> None:
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, tid)).deleted_at = datetime.now(timezone.utc)
        await db.commit()


# ---------- Links and the link chat ----------


async def test_links_to_or_from_a_deleted_or_missing_ticket(client):
    await staff(client)
    a, b = await raise_(client), await raise_(client)
    await soft_delete(b["id"])
    r = await client.post(
        f"{T}/{a['id']}/links", json={"ticket": str(b["number"]), "kind": "relates"}, headers=HDR
    )
    assert r.status_code == 404, r.text
    r = await client.post(
        f"{T}/{b['id']}/links", json={"ticket": str(a["number"]), "kind": "relates"}, headers=HDR
    )
    assert r.status_code == 404, r.text
    for path in ("links", "link-messages", "children"):
        assert (await client.get(f"{T}/{b['id']}/{path}")).status_code == 404, path
        assert (await client.get(f"{T}/999999/{path}")).status_code == 404, path
        assert (await client.get(f"{T}/99999999999/{path}")).status_code == 422, path
        assert (await client.get(f"{T}/-1/{path}")).status_code == 422, path
    assert (await client.delete(f"{T}/{a['id']}/links/{a['id']}", headers=HDR)).status_code in (404, 422)


async def test_link_chat_rejects_junk(client):
    await staff(client)
    a = await raise_(client)
    url = f"{T}/{a['id']}/link-messages"
    for body in ("", "   ", "\n\t", "\x00", "x" * 20001):
        r = await client.post(url, json={"body": body}, headers=HDR)
        assert r.status_code == 422, (repr(body[:10]), r.status_code)
    assert (await client.post(url, json={"body": "x" * 5001}, headers=HDR)).status_code == 422  # body_max
    assert (await client.post(url, json={"body": 5}, headers=HDR)).status_code == 422
    assert (await client.post(url, json={}, headers=HDR)).status_code == 422
    assert (await client.post(url, json={"body": "  fine  "}, headers=HDR)).status_code == 201
    assert (await client.post(url, json={"body": "a\x00b"}, headers=HDR)).status_code == 201  # NUL stripped
    assert [m["body"] for m in (await client.get(url)).json()] == ["fine", "ab"]


async def test_links_odd_refs_and_a_cycle_do_not_break(client):
    await staff(client)
    a, b, c = await raise_(client), await raise_(client), await raise_(client)
    for bad in ("KJS-KJS-1", "-1", "0", "+1", " ", "\x00", "１", "KJS -1", "1e3", "0x1"):
        r = await client.post(f"{T}/{a['id']}/links", json={"ticket": bad, "kind": "blocks"}, headers=HDR)
        assert r.status_code in (404, 422), (bad, r.status_code, r.text)
    for x, y in ((a, b), (b, c), (c, a)):  # a blocks b blocks c blocks a: allowed, nothing loops
        r = await client.post(
            f"{T}/{x['id']}/links", json={"ticket": str(y["number"]), "kind": "blocks"}, headers=HDR
        )
        assert r.status_code == 201, r.text
    assert len((await client.get(f"{T}/{a['id']}/links")).json()) == 2


async def test_sub_ticket_parent_refusals(client):
    await staff(client)
    p = await raise_(client)
    gone = await raise_(client)
    await soft_delete(gone["id"])
    base = dict(GOOD)
    for parent in (gone["id"], 999999):
        r = await client.post(T, json=base | {"parent_id": parent}, headers=HDR)
        assert r.status_code in (404, 422), (parent, r.status_code, r.text)
    for parent in (-1, 0, 2**40, "x", True):
        assert (await client.post(T, json=base | {"parent_id": parent}, headers=HDR)).status_code == 422, (
            parent
        )
    child = (await client.post(T, json=base | {"parent_id": p["id"]}, headers=HDR)).json()
    assert [k["id"] for k in (await client.get(f"{T}/{p['id']}/children")).json()] == [child["id"]]
    await soft_delete(child["id"])
    assert (await client.get(f"{T}/{p['id']}/children")).json() == []


# ---------- P1 alert and the watch job ----------


async def test_junk_in_the_settings_never_breaks_the_job_or_the_alert(client, monkeypatch):
    daytime(monkeypatch)
    await staff(client)
    await make_user("boss@kjsindia.com", role="admin")
    await settings(
        {
            "p1_alert_user_ids": ["1", None, -5, 10**12, [1], {"a": 1}, 1.5, False],
            "auto_assign": {"enabled": "yes", "after_minutes": -3},
        }
    )
    t = await raise_(client, severity="Critical")
    assert "ticket.p1" in await kinds("boss@kjsindia.com")  # admins still told
    await age(t["id"], 60)
    out = await run_job("ticket_watch")
    assert out is not None and out["auto_assigned"] == 0  # "yes" is not True: off
    for minutes in (0, True, 10**9, 2.5, None):
        await settings({"auto_assign": {"enabled": True, "after_minutes": minutes}})
        out = await run_job("ticket_watch")
        assert out is not None, minutes


async def test_no_p1_severity_and_nobody_available(client, monkeypatch):
    await staff(client)
    async with AsyncSessionLocal() as db:
        from app.services import ticket_settings_service

        data = await ticket_settings_service.get_settings(db)
    sev = [{**s, "p1": False} for s in data["severities"]]
    await settings({"severities": sev})
    daytime(monkeypatch, day=False)
    t = await raise_(client, severity="Critical")  # Critical is no longer P1: no alert, nothing at night
    await age(t["id"], 60)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0
    daytime(monkeypatch)
    async with AsyncSessionLocal() as db:
        for u in (await db.scalars(select(User))).all():
            u.status = "disabled"
        await db.commit()
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0  # nobody to give it to: no crash


async def test_a_deleted_ticket_is_never_assigned_or_escalated(client, monkeypatch):
    daytime(monkeypatch)
    await staff(client)
    await make_user("helper@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await age(t["id"], 60 * 24)
    await soft_delete(t["id"])
    assert await run_job("ticket_watch") == {"auto_assigned": 0, "escalated": 0}


async def test_two_job_runs_at_once_give_a_ticket_out_once(client, monkeypatch):
    daytime(monkeypatch)
    await staff(client)
    await make_user("a@kjsindia.com")
    await make_user("b@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await age(t["id"], 60 * 24)
    outs = await asyncio.gather(run_job("ticket_watch"), run_job("ticket_watch"))
    done = [o for o in outs if o]
    assert sum(o["auto_assigned"] for o in done) == 1, outs
    assert sum(o["escalated"] for o in done) == 1, outs
    async with AsyncSessionLocal() as db:
        assert (
            len((await db.scalars(select(TicketAssignee).where(TicketAssignee.ticket_id == t["id"]))).all())
            == 1
        )


async def test_a_take_and_the_job_at_once(client, monkeypatch):
    daytime(monkeypatch)
    await staff(client)
    await make_user("other@kjsindia.com")
    t = await raise_(client)
    await age(t["id"], 60)
    r, out = await asyncio.gather(
        client.post(f"{T}/{t['id']}/take", json={"reason": "I know this one"}, headers=HDR),
        run_job("ticket_watch"),
    )
    assert r.status_code in (200, 409), r.text
    async with AsyncSessionLocal() as db:
        people = (
            await db.scalars(select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == t["id"]))
        ).all()
    assert 1 <= len(people) <= 2 and out is not None
    if r.status_code == 200 and out["auto_assigned"] == 0:
        assert people == [await uid("e@kjsindia.com")]


async def test_reopen_far_in_the_past_and_a_huge_age_do_not_overflow(client, monkeypatch):
    daytime(monkeypatch)
    await staff(client)
    t = await raise_(client, severity="Low", assignee_ids=[await uid("e@kjsindia.com")])
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).created_at = datetime(1901, 1, 1, tzinfo=timezone.utc)
        await db.commit()
    assert (await run_job("ticket_watch"))["escalated"] == 1
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert got["escalated"] is True and got["resolution_due"].startswith("1901")
    assert (await client.get(T, params={"sort": "resolution_due"})).status_code == 200
    _ = timedelta
