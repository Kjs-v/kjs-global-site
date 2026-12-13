"""Tickets, edge round 4 (step 7): the settings save and Report a problem, pushed to break. Nothing may be a 500."""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.complaint import Complaint
from app.models.ticket import Ticket
from tests.conftest import HDR, login, make_user
from tests.test_complaints import GOOD
from tests.test_tickets_list import T, raise_
from tests.test_tickets_settings import S, body, boss, save


async def test_huge_and_odd_settings_bodies_are_422_never_500(client):
    cur = await boss(client)
    bad = [
        {"terms": {f"w{i}": f"v{i}" for i in range(301)}},
        {"types": [{"key": f"t{i}"} for i in range(201)]},
        {"types": [{"key": "a\x00b"}]},
        {"types": [{"key": "x" * 201}]},
        {"projects": [{"key": "P", "subs": ["s"] * 201}]},
        {"projects": [{"key": "P", "subs": "Leads"}]},
        {"statuses": "New"},
        {"statuses": [None]},
        {"severities": [{"key": "S", "respond_hours": 1e9, "resolve_hours": 1, "p1": False}]},
        {"severities": [{"key": "S", "respond_hours": 0, "resolve_hours": 1, "p1": False}]},
        {"report": None},
        {"auto_assign": []},
        {"prefix": None},
        {"prefix": "K" * 41},
        {"terms": {"": "x"}},
        {"terms": {"x": "\x00"}},
    ]
    for change in bad:
        r = await save(client, body(cur, **change))
        assert r.status_code == 422, (str(change)[:80], r.status_code, r.text[:200])
    for raw in ("not json", "[]", "null", '{"version": 1}'):
        r = await client.put(S, content=raw, headers=HDR | {"content-type": "application/json"})
        assert r.status_code == 422, (raw, r.status_code)
    assert (await client.get(S)).json()["version"] == cur["version"]


async def test_unicode_names_and_renames_work(client):
    cur = await boss(client)
    r = await save(
        client,
        body(cur, types=cur["types"] + [{"key": "समस्या"}, {"key": "問題"}], terms={"Severity": "प्राथमिकता"}),
    )
    assert r.status_code == 200, r.text
    t = await raise_(client, kind="問題")
    assert t["kind"] == "問題"


async def test_saving_settings_while_tickets_change_never_deadlocks(client):
    cur = await boss(client)
    t = await raise_(client)

    async def change(i):
        return await client.patch(
            f"{T}/{t['id']}",
            json={"reason": f"r{i}", "status": "Open" if i % 2 else "In progress"},
            headers=HDR,
        )

    rs = await asyncio.gather(
        *[change(i) for i in range(4)],
        save(client, body(cur, prefix="RACE-")),
        *[raise_(client) for _ in range(2)],
        return_exceptions=True,
    )
    for r in rs:
        assert not isinstance(r, Exception), r
        assert r.get("id") if isinstance(r, dict) else r.status_code in (200, 409, 422), getattr(r, "text", r)


async def test_report_a_problem_odd_inputs(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    url = "/api/v1/complaints"
    for change in (
        {"title": "a\x00b c d"},
        {"kind": "BUG"},
        {"page_path": "/x" * 200},
        {"page_path": "https://evil.com/"},
        {"title": "x " * 150},
        {"description": None},
    ):
        r = await client.post(url, json=GOOD | change, headers=HDR)
        assert r.status_code in (201, 422), (change, r.status_code, r.text[:200])
    rs = await asyncio.gather(*[client.post(url, json=GOOD, headers=HDR) for _ in range(5)])
    assert [r.status_code for r in rs] == [201] * 5
    async with AsyncSessionLocal() as db:
        numbers = (await db.scalars(select(Ticket.number).where(Ticket.source == "report"))).all()
        assert len(numbers) == len(set(numbers)) >= 5
        assert (await db.scalars(select(Complaint))).all() == []
