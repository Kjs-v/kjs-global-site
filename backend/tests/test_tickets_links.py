"""Tickets, step 5: links on both sides, the link chat, sub-tickets."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.ticket import Ticket, TicketLink
from tests.conftest import HDR, signed_in
from tests.helpers.tickets_list import T, raise_


async def link(client, a, ref, kind="blocks"):
    return await client.post(f"{T}/{a['id']}/links", json={"ticket": ref, "kind": kind}, headers=HDR)


async def test_a_link_shows_on_both_sides_the_right_way_round(client):
    await signed_in(client, "e@kjsindia.com")
    a, b = await raise_(client), await raise_(client)
    r = await link(client, a, b["label"])
    assert r.status_code == 201, r.text
    assert [(x["other_id"], x["kind"]) for x in r.json()] == [(b["id"], "blocks")]
    back = (await client.get(f"{T}/{b['id']}/links")).json()
    assert [(x["other_id"], x["kind"], x["label"]) for x in back] == [(a["id"], "blocked_by", a["label"])]
    kinds = lambda tid: [e["kind"] for e in tid]  # noqa: E731
    assert kinds((await client.get(f"{T}/{a['id']}/events")).json())[-1] == "link"
    assert kinds((await client.get(f"{T}/{b['id']}/events")).json())[-1] == "link"


async def test_link_by_number_any_spelling_and_refusals(client):
    await signed_in(client, "e@kjsindia.com")
    a, b = await raise_(client), await raise_(client)
    assert (await link(client, a, f" kjs-{b['number']} ", "relates")).status_code == 201
    assert (await link(client, a, str(b["number"]))).status_code == 409  # already linked
    assert (await link(client, b, str(a["number"]))).status_code == 409  # either way round
    assert (await link(client, a, str(a["number"]))).status_code == 422  # itself
    assert (await link(client, a, "99999")).status_code == 404
    for bad in ("abc", "KJS-", "1.5", "²", "1" * 12):
        assert (await link(client, a, bad)).status_code == 422, bad
    assert (
        await client.post(f"{T}/{a['id']}/links", json={"ticket": "1", "kind": "owns"}, headers=HDR)
    ).status_code == 422


async def test_unlink_removes_both_sides(client):
    await signed_in(client, "e@kjsindia.com")
    a, b = await raise_(client), await raise_(client)
    await link(client, a, str(b["number"]))
    r = await client.delete(f"{T}/{b['id']}/links/{a['id']}", headers=HDR)  # from the other side
    assert r.status_code == 200 and r.json() == []
    assert (await client.get(f"{T}/{a['id']}/links")).json() == []
    assert (await client.delete(f"{T}/{a['id']}/links/{b['id']}", headers=HDR)).status_code == 404
    assert (await link(client, a, str(b["number"]), "relates")).status_code == 201  # may link again


async def test_two_people_link_the_same_pair_at_once(client):
    await signed_in(client, "e@kjsindia.com")
    a, b = await raise_(client), await raise_(client)
    rs = await asyncio.gather(link(client, a, str(b["number"])), link(client, b, str(a["number"]), "relates"))
    assert sorted(r.status_code for r in rs) == [201, 409], [r.text for r in rs]
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(TicketLink))).all()) == 2  # one link, two sides


async def test_a_deleted_ticket_drops_out_of_links(client):
    await signed_in(client, "e@kjsindia.com")
    a, b = await raise_(client), await raise_(client)
    await link(client, a, str(b["number"]))
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, b["id"])).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await client.get(f"{T}/{a['id']}/links")).json() == []
    assert (await link(client, a, str(b["number"]), "relates")).status_code == 404


async def test_link_chat(client):
    await signed_in(client, "e@kjsindia.com")
    a = await raise_(client)
    url = f"{T}/{a['id']}/link-messages"
    assert (await client.post(url, json={"body": "  "}, headers=HDR)).status_code == 422
    assert (await client.post(url, json={"body": "x" * 5001}, headers=HDR)).status_code == 422
    r = await client.post(url, json={"body": "Waiting on the network ticket"}, headers=HDR)
    assert r.status_code == 201 and r.json()["author"]["name"] == "e"
    assert [m["body"] for m in (await client.get(url)).json()] == ["Waiting on the network ticket"]
    assert (await client.get(f"{T}/424242/link-messages")).status_code == 404


async def test_sub_tickets(client):
    await signed_in(client, "e@kjsindia.com")
    parent = await raise_(client)
    r = await client.post(
        T,
        json={
            "title": "Order a new printer roller",
            "description": "The old one is worn out completely.",
            "severity": "Low",
            "kind": "Task",
            "project": "FACTORY_IT",
            "parent_id": parent["id"],
        },
        headers=HDR,
    )
    assert r.status_code == 201, r.text
    child = r.json()
    assert child["parent_id"] == parent["id"]
    kids = (await client.get(f"{T}/{parent['id']}/children")).json()
    assert [k["id"] for k in kids] == [child["id"]]
    ev = (await client.get(f"{T}/{parent['id']}/events")).json()[-1]
    assert ev["kind"] == "sub_ticket" and ev["detail"]["child"] == child["id"]
    assert (await client.get(f"{T}/{child['id']}/children")).json() == []
    # the parent can still be closed while a sub-ticket is open
    r = await client.patch(f"{T}/{parent['id']}", json={"reason": "done", "status": "Closed"}, headers=HDR)
    assert r.status_code == 200
    bad = {
        "title": "Bad parent sub ticket",
        "description": "this parent does not exist.",
        "severity": "Low",
        "kind": "Task",
        "project": "KOKO",
    }
    assert (await client.post(T, json=bad | {"parent_id": 999999}, headers=HDR)).status_code == 404
    assert (await client.post(T, json=bad | {"parent_id": 0}, headers=HDR)).status_code == 422


async def test_logged_out(client):
    for path in ("links", "link-messages", "children"):
        assert (await client.get(f"{T}/1/{path}")).status_code == 401


async def test_a_deleted_parent_is_not_offered_on_its_sub_tickets(client):
    await signed_in(client, "e@kjsindia.com")
    parent = await raise_(client)
    child = (
        await client.post(
            T,
            json={
                "title": "Child of a parent ticket",
                "description": "This one stays after the parent goes.",
                "severity": "Low",
                "kind": "Task",
                "project": "KOKO",
                "parent_id": parent["id"],
            },
            headers=HDR,
        )
    ).json()
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, parent["id"])).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await client.get(f"{T}/{child['id']}")).json()["parent_id"] is None
