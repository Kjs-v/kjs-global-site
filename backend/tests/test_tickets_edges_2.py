"""Tickets, edge cases after steps 3 and 4: on purpose we try to break changes, reopen, delete, comments,
mentions, files and bells (races, odd bodies, deleted tickets, limits)."""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.notification import Notification
from app.models.ticket import TicketComment, TicketEvent
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import T, raise_, uid

PNG = ("screen.png", b"\x89PNG\r\n\x1a\n..IEND\xaeB`\x82", "image/png")


async def patch(client, tid, **body):
    return await client.patch(f"{T}/{tid}", json={"reason": "because"} | body, headers=HDR)


async def staff(client, email="e@kjsindia.com"):
    await signed_in(client, email)


# ---------- Changes ----------


async def test_fields_the_client_may_not_set_are_ignored(client):
    await staff(client)
    t = await raise_(client)
    r = await patch(client, t["id"], severity="High", created_by=999, deleted_at="2020-01-01", number=1, id=5)
    assert r.status_code == 200
    got = r.json()
    assert got["created_by"]["id"] == await uid("e@kjsindia.com") and got["number"] == t["number"]
    assert got["id"] == t["id"]


async def test_sending_the_same_values_is_nothing_changed(client):
    await staff(client)
    t = await raise_(client)
    same = {k: t[k] for k in ("title", "description", "status", "severity", "kind", "project", "escalated")}
    r = await patch(client, t["id"], **same)
    assert r.status_code == 422 and r.json()["code"] == "nothing_changed"


async def test_add_and_remove_the_same_person_in_one_change_adds_them(client):
    await staff(client)
    await make_user("a@kjsindia.com")
    a = await uid("a@kjsindia.com")
    t = await raise_(client)
    r = await patch(client, t["id"], add_members=[a], remove_members=[a])
    assert [p["id"] for p in r.json()["members"]] == [a]


async def test_sub_project_on_a_project_without_subs_and_odd_types(client):
    await staff(client)
    t = await raise_(client, project="KOKO")
    assert (await patch(client, t["id"], sub_project="Leads")).status_code == 422
    for bad in (
        {"escalated": "maybe"},
        {"add_members": "1"},
        {"assignee_id": "x"},
        {"assignee_id": [1]},
        {"status": 5},
        {"reason": None},
    ):
        r = await client.patch(f"{T}/{t['id']}", json={"reason": "x"} | bad, headers=HDR)
        assert r.status_code == 422, bad
    r = await client.patch(f"{T}/{t['id']}", json={"reason": "\x00\x00", "severity": "High"}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "reason_needed"


async def test_ten_people_change_one_ticket_at_once(client):
    await staff(client)
    t = await raise_(client)
    severities = ["High", "Low", "Medium", "Critical"] * 3
    rs = await asyncio.gather(*(patch(client, t["id"], severity=s) for s in severities[:10]))
    assert all(r.status_code in (200, 422) for r in rs), [r.text for r in rs]
    final = (await client.get(f"{T}/{t['id']}")).json()["severity"]
    async with AsyncSessionLocal() as db:
        evs = (
            await db.scalars(
                select(TicketEvent).where(TicketEvent.ticket_id == t["id"], TicketEvent.kind == "severity")
            )
        ).all()
    # Every saved change chains from the one before (from = the previous to): no lost update
    chain = sorted(evs, key=lambda e: e.id)
    assert all(a.detail["to"] == b.detail["from"] for a, b in zip(chain, chain[1:]))
    assert chain[-1].detail["to"] == final


async def test_reopen_race_raiser_and_stranger(client):
    await make_user("raiser@kjsindia.com")
    await make_user("x@kjsindia.com")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client)
    await patch(client, t["id"], status="Closed")
    await login(client, "x@kjsindia.com")
    assert (await patch(client, t["id"], status="Open")).status_code == 403
    assert (await patch(client, t["id"], status="Resolved")).status_code == 200  # done to done is fine
    assert (await client.post(f"{T}/{t['id']}/take", json={"reason": "x"}, headers=HDR)).status_code == 409


async def test_delete_twice_and_everything_after_delete(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    t = await raise_(client)
    url = f"{T}/{t['id']}"
    assert (await client.request("DELETE", url, json={"reason": "dup"}, headers=HDR)).status_code == 204
    assert (await client.request("DELETE", url, json={"reason": "dup"}, headers=HDR)).status_code == 404
    assert (await client.post(f"{url}/comments", json={"body": "hi"}, headers=HDR)).status_code == 404
    assert (await client.get(f"{url}/comments")).status_code == 404
    r = await client.post(
        "/api/v1/files",
        data={"owner_type": "ticket", "owner_id": str(t["id"])},
        files={"file": PNG},
        headers=HDR,
    )
    assert r.status_code == 403
    assert (await client.request("DELETE", url, headers=HDR)).status_code == 422  # no reason body


# ---------- Comments and mentions ----------


async def test_many_comments_at_once_all_saved(client):
    await staff(client)
    t = await raise_(client)
    rs = await asyncio.gather(
        *(client.post(f"{T}/{t['id']}/comments", json={"body": f"c{i}"}, headers=HDR) for i in range(8))
    )
    assert all(r.status_code == 201 for r in rs)
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(TicketComment))).all()) == 8


async def test_comment_limits_exactly(client):
    await staff(client)
    t = await raise_(client)
    url = f"{T}/{t['id']}/comments"
    assert (await client.post(url, json={"body": "x" * 5000}, headers=HDR)).status_code == 201
    assert (await client.post(url, json={"body": "x" * 5001}, headers=HDR)).status_code == 422
    r = await client.post(url, json={"body": "hi", "mention_ids": list(range(1, 52))}, headers=HDR)
    assert r.status_code == 422  # more than 50 mentions
    r = await client.post(url, json={"body": "hi", "mention_ids": [999999, 2**31]}, headers=HDR)
    assert r.status_code == 422  # beyond the column
    r = await client.post(url, json={"body": "hi", "mention_ids": [999999]}, headers=HDR)
    assert r.status_code == 201  # an id nobody has: no one to tell
    c = (await client.post(url, json={"body": "first"}, headers=HDR)).json()
    assert (await client.patch(f"{url}/{c['id']}", json={"body": "  "}, headers=HDR)).status_code == 422


async def test_mentioning_yourself_or_the_same_person_twice(client):
    await staff(client)
    await make_user("a@kjsindia.com")
    me, a = await uid("e@kjsindia.com"), await uid("a@kjsindia.com")
    t = await raise_(client)
    r = await client.post(
        f"{T}/{t['id']}/comments", json={"body": "@me @a", "mention_ids": [me, a, a]}, headers=HDR
    )
    assert r.status_code == 201
    async with AsyncSessionLocal() as db:
        mine = (await db.scalars(select(Notification).where(Notification.user_id == me))).all()
        theirs = (await db.scalars(select(Notification).where(Notification.user_id == a))).all()
    assert mine == [] and [n.kind for n in theirs] == ["ticket.mention"]


async def test_a_very_long_title_still_makes_a_bell(client):
    await staff(client)
    await make_user("a@kjsindia.com")
    t = await raise_(client, title=("word " * 39).strip(), assignee_id=await uid("a@kjsindia.com"))
    assert t["id"]
    async with AsyncSessionLocal() as db:
        n = (await db.scalars(select(Notification))).one()
        assert len(n.title) <= 200


# ---------- Files ----------


async def test_file_owner_id_spellings_point_to_the_same_ticket(client):
    await staff(client)
    t = await raise_(client)
    for oid in (f"00{t['id']}", f" {t['id']} "):
        r = await client.post(
            "/api/v1/files", data={"owner_type": "ticket", "owner_id": oid}, files={"file": PNG}, headers=HDR
        )
        assert r.status_code == 201, (oid, r.text)
    got = (
        await client.get("/api/v1/files", params={"owner_type": "ticket", "owner_id": str(t["id"])})
    ).json()
    assert len(got) == 2
    for oid in ("-1", "1e3", "١", "9" * 20):
        r = await client.post(
            "/api/v1/files", data={"owner_type": "ticket", "owner_id": oid}, files={"file": PNG}, headers=HDR
        )
        assert r.status_code in (403, 422), oid
