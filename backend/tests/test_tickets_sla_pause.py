"""Tickets: On hold pauses the resolution SLA, and leaving Open counts as the response (Report a problem, 14 Dec 2026)."""

from datetime import datetime, timedelta, timezone

from app.core.database import AsyncSessionLocal
from app.jobs.runner import run_job
from app.models.ticket import Ticket
from app.services import ticket_sla_service
from tests.conftest import HDR, signed_in
from tests.helpers.tickets_list import T, raise_, uid
from tests.helpers.tickets_settings import body, boss, save
from tests.helpers.tickets_sla import age


def daytime(monkeypatch):
    monkeypatch.setattr(ticket_sla_service, "in_job_hours", lambda: True)


async def move(client, tid: int, status: str) -> None:
    r = await client.patch(f"{T}/{tid}", json={"reason": "x", "status": status}, headers=HDR)
    assert r.status_code == 200, r.text


async def paused_hours_ago(tid: int, hours: float) -> None:
    """As if the ticket went on hold `hours` ago."""
    async with AsyncSessionLocal() as db:
        t = await db.get(Ticket, tid)
        t.sla_paused_at = datetime.now(timezone.utc) - timedelta(hours=hours)
        await db.commit()


async def due_in(client, tid: int) -> float:
    """Hours until the resolution deadline the list shows (negative: late)."""
    got = (await client.get(f"{T}/{tid}")).json()
    return (datetime.fromisoformat(got["resolution_due"]) - datetime.now(timezone.utc)).total_seconds() / 3600


# ---------- Allowed: what the fix must do ----------


async def test_leaving_open_counts_as_responded_even_by_the_raiser(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    assert t["first_response_at"] is None
    await move(client, t["id"], "On hold")
    assert (await client.get(f"{T}/{t['id']}")).json()["first_response_at"] is not None


async def test_on_hold_is_sent_with_the_ticket_and_the_real_response_time_is_kept(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    assert t["on_hold"] is False
    await age(t["id"], 60 * 24 * 3)  # its response is already late
    for status, held in (("On hold", True), ("Waiting for reply", True), ("In progress", False)):
        await move(client, t["id"], status)
        got = (await client.get(f"{T}/{t['id']}")).json()
        assert got["on_hold"] is held
        assert got["first_response_at"] > got["response_due"]  # only the screens say met: still late here
        assert (await client.get(T)).json()["items"][0]["on_hold"] is held


async def test_on_hold_stops_the_clock_and_gives_the_time_back(client, monkeypatch):
    daytime(monkeypatch)
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_id=await uid("e@kjsindia.com"))  # 4 h
    await move(client, t["id"], "On hold")
    # As if raised 8 h ago and put on hold after 3 h (1 h left): without the pause it would be 4 h late
    await age(t["id"], 60 * 8)
    await paused_hours_ago(t["id"], 5)
    assert 0.9 < await due_in(client, t["id"]) < 1.1  # still 1 h left, frozen
    assert (await client.get(T)).json()["counts"]["breached"] == 0
    assert (await run_job("ticket_watch"))["escalated"] == 0
    await move(client, t["id"], "In progress")  # back: the 5 h are given back for good
    assert 0.9 < await due_in(client, t["id"]) < 1.1
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).sla_paused_at is None
    await move(client, t["id"], "On hold")  # a severity change later works the clock out again: still given
    await client.patch(f"{T}/{t['id']}", json={"reason": "x", "severity": "High"}, headers=HDR)
    assert await due_in(client, t["id"]) > 5  # High 9 h, with the 5 h back: about 6 h left


async def test_on_hold_to_waiting_for_reply_is_one_pause(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await move(client, t["id"], "On hold")
    await paused_hours_ago(t["id"], 2)
    await move(client, t["id"], "Waiting for reply")  # also pauses: the pause goes on from the same moment
    async with AsyncSessionLocal() as db:
        since = (await db.get(Ticket, t["id"])).sla_paused_at
    assert since is not None and datetime.now(timezone.utc) - since > timedelta(hours=1.9)


# ---------- Forbidden: what the fix must not do ----------


async def test_a_ticket_already_late_stays_late_on_hold(client, monkeypatch):
    daytime(monkeypatch)
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_id=await uid("e@kjsindia.com"))
    await age(t["id"], 60 * 5)  # 1 h late
    await move(client, t["id"], "On hold")
    assert await due_in(client, t["id"]) < 0
    assert (await client.get(T)).json()["counts"]["breached"] == 1
    assert (await run_job("ticket_watch"))["escalated"] == 1


async def test_a_ticket_not_on_hold_still_goes_late(client, monkeypatch):
    daytime(monkeypatch)
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_id=await uid("e@kjsindia.com"))
    await move(client, t["id"], "In progress")
    await age(t["id"], 60 * 5)
    assert (await run_job("ticket_watch"))["escalated"] == 1


async def test_closing_a_ticket_on_hold_ends_the_pause(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await move(client, t["id"], "On hold")
    await move(client, t["id"], "Closed")
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).sla_paused_at is None


async def test_settings_pause_rules(client):
    cur = await boss(client)
    assert {s["key"]: s["pause"] for s in cur["statuses"]}["On hold"] is True
    first = [{**s, "pause": True} if i == 0 else s for i, s in enumerate(cur["statuses"])]
    assert (await save(client, body(cur, statuses=first))).status_code == 422  # Open can't pause
    t = await raise_(client)
    await move(client, t["id"], "On hold")
    off = [{**s, "pause": False} if s["key"] == "On hold" else s for s in cur["statuses"]]
    r = await save(client, body(cur, statuses=off))  # tickets are on hold: can't change it now
    assert r.status_code == 409 and r.json()["details"] == {"paused": ["On hold"]}, r.text
    both = [{**s, "pause": True} if s["key"] == "Closed" else s for s in cur["statuses"]]
    r = await save(client, body(cur, statuses=both))  # finished wins: the pause tick is dropped
    assert r.status_code == 200, r.text
    assert {s["key"]: s["pause"] for s in r.json()["statuses"]}["Closed"] is False


def test_clock_gives_paused_time_back():
    from app.services.ticket_sla_service import clock

    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    h = {"Critical": 4, "High": 9}
    at = lambda m: t0 + timedelta(minutes=m)  # noqa: E731
    done = ["Closed"]
    on = ("status", {"from": "Open", "to": "On hold"}, at(60))
    off = ("status", {"from": "On hold", "to": "Open", "paused_since": at(60).isoformat()}, at(360))
    # 5 h on hold: due 5 h later
    assert clock(t0, "Open", "Critical", [on, off], h, done)[0] == at(240 + 300)
    # No paused_since (an old row, or a pause that began late): no time back
    plain = ("status", {"from": "On hold", "to": "Open"}, at(360))
    assert clock(t0, "Open", "Critical", [on, plain], h, done)[0] == at(240)
    # Raised to Critical during the pause: its 4 h count from the end of the pause
    raise_ = ("severity", {"from": "High", "to": "Critical"}, at(120))
    assert clock(t0, "Open", "High", [on, raise_, off], h, done)[0] == at(360 + 240)
    # A broken value is ignored
    bad = ("status", {"from": "On hold", "to": "Open", "paused_since": "soon"}, at(360))
    assert clock(t0, "Open", "Critical", [on, bad], h, done)[0] == at(240)


# ---------- Found in review ----------


async def test_a_severity_raised_on_hold_counts_from_then_and_does_not_jump(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Medium")  # 27 h
    await move(client, t["id"], "On hold")
    await age(t["id"], 60 * 17)  # put on hold after 7 h (20 h left), on hold for 10 h
    await paused_hours_ago(t["id"], 10)
    assert 19.9 < await due_in(client, t["id"]) < 20.1
    await client.patch(f"{T}/{t['id']}", json={"reason": "x", "severity": "High"}, headers=HDR)
    assert 8.9 < await due_in(client, t["id"]) < 9.1  # High's 9 h from now: stricter, no more time
    await move(client, t["id"], "In progress")
    assert 8.9 < await due_in(client, t["id"]) < 9.1  # the same once the hold ends: no jump


async def test_a_late_ticket_on_hold_pauses_once_a_lower_severity_makes_it_on_time(client):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await age(t["id"], 60 * 5)  # 1 h late
    await move(client, t["id"], "On hold")
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).sla_paused_at is None  # late: no pause
    await client.patch(f"{T}/{t['id']}", json={"reason": "x", "severity": "Low"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        assert (await db.get(Ticket, t["id"])).sla_paused_at is not None  # on time now: paused


async def test_closed_by_the_system_from_on_hold_gets_the_hold_time_back(client):
    from app.services import ticket_work_service

    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await move(client, t["id"], "On hold")
    await age(t["id"], 60 * 51)  # put on hold after 3 h (1 h left), on hold for 2 days
    await paused_hours_ago(t["id"], 48)
    async with AsyncSessionLocal() as db:
        assert await ticket_work_service.close_work(db, None, t["id"], "batch done")
        await db.commit()
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert datetime.fromisoformat(got["resolution_due"]) > datetime.fromisoformat(
        got["done_at"]
    )  # met in time
