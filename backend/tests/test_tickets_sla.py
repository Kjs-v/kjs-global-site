"""Tickets, step 6: P1 alert, auto-assign after N minutes (night: P1 only), escalation to managers."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.jobs.runner import run_job
from app.models.notification import Notification
from app.models.ticket import Ticket, TicketAssignee, TicketSettings
from app.models.user import User
from app.services import ticket_settings_service, ticket_sla_service
from tests.conftest import HDR, login, make_user
from tests.test_tickets_list import T, raise_, uid


async def kinds(email: str) -> list[str]:
    async with AsyncSessionLocal() as db:
        rows = await db.scalars(
            select(Notification.kind)
            .where(Notification.user_id == await uid(email))
            .order_by(Notification.id)
        )
        return list(rows.all())


async def age(tid: int, minutes: int) -> None:
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, tid)).created_at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        await db.commit()


async def settings(data: dict) -> None:
    async with AsyncSessionLocal() as db:
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, **data}
        await db.commit()


def daytime(monkeypatch, day=True):
    monkeypatch.setattr(ticket_sla_service, "in_job_hours", lambda: day)


# ---------- P1 alert ----------


async def test_p1_tells_every_admin_at_once_with_email(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    await raise_(client, severity="Critical")
    assert await kinds("boss@kjsindia.com") == ["ticket.p1"]
    async with AsyncSessionLocal() as db:
        n = (await db.scalars(select(Notification).where(Notification.kind == "ticket.p1"))).one()
        assert n.email_status == "pending" and n.title.startswith("P1 KJS-")
    await raise_(client, severity="High")  # not P1: no alert
    assert await kinds("boss@kjsindia.com") == ["ticket.p1"]


async def test_p1_goes_to_admins_plus_the_picked_people_and_when_raised_to_p1(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await make_user("oncall@kjsindia.com")
    await settings({"p1_alert_user_ids": [await uid("oncall@kjsindia.com"), True, "x"]})  # odd values ignored
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Medium")
    await client.patch(f"{T}/{t['id']}", json={"reason": "line down", "severity": "Critical"}, headers=HDR)
    assert await kinds("oncall@kjsindia.com") == ["ticket.p1"]
    assert await kinds("boss@kjsindia.com") == ["ticket.p1"]  # admins always, the picked people on top
    await client.patch(f"{T}/{t['id']}", json={"reason": "typo", "status": "Open"}, headers=HDR)
    assert await kinds("oncall@kjsindia.com") == ["ticket.p1"]  # still P1, nothing new


# ---------- Auto-assign ----------


async def test_auto_assign_after_the_minutes_to_the_least_busy(client, monkeypatch):
    daytime(monkeypatch)
    for e in ("busy@kjsindia.com", "free@kjsindia.com"):
        await make_user(e)
    await login(client, "busy@kjsindia.com")
    busy = await uid("busy@kjsindia.com")
    await raise_(client, assignee_ids=[busy])
    waiting = await raise_(client)
    fresh = await raise_(client)
    await age(waiting["id"], 31)
    await age(fresh["id"], 5)
    out = await run_job("ticket_watch")
    assert out["auto_assigned"] == 1, out
    got = (await client.get(f"{T}/{waiting['id']}")).json()
    assert [p["id"] for p in got["assignees"]] == [await uid("free@kjsindia.com")]
    ev = (await client.get(f"{T}/{waiting['id']}/events")).json()[-1]
    assert ev["actor"] is None and "30 minutes" in ev["reason"]
    assert (await client.get(f"{T}/{fresh['id']}")).json()["assignees"] == []
    assert "ticket.assigned" in await kinds("free@kjsindia.com")
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0  # done once


async def test_auto_assign_off_or_done_tickets_are_left_alone(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    await age(t["id"], 120)
    await settings({"auto_assign": {"enabled": False, "after_minutes": 30}})
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0
    await settings({"auto_assign": {"enabled": True, "after_minutes": 30}})
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).status = "Closed"
        await db.commit()
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0


async def test_at_night_only_p1_is_auto_assigned(client, monkeypatch):
    daytime(monkeypatch, day=False)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    low = await raise_(client, severity="Low")
    p1 = await raise_(client, severity="Critical")
    await age(low["id"], 60)
    await age(p1["id"], 60)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1
    assert (await client.get(f"{T}/{p1['id']}")).json()["assignees"] != []
    assert (await client.get(f"{T}/{low['id']}")).json()["assignees"] == []


async def test_removing_everyone_restarts_the_clock(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, assignee_ids=[await uid("e@kjsindia.com")])
    await age(t["id"], 120)
    await client.patch(
        f"{T}/{t['id']}",
        json={"reason": "not mine", "remove_assignees": [await uid("e@kjsindia.com")]},
        headers=HDR,
    )
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0  # unassigned only a moment ago


async def test_a_broken_minutes_value_uses_30(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await make_user("helper@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    await age(t["id"], 31)
    await settings({"auto_assign": {"enabled": True, "after_minutes": "soon"}})
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1


# ---------- Escalation ----------


async def test_late_tickets_escalate_once_to_the_managers(client, monkeypatch):
    daytime(monkeypatch)
    for e in ("boss@kjsindia.com", "worker@kjsindia.com", "raiser@kjsindia.com"):
        await make_user(e)
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("worker@kjsindia.com"))).reporting_to = await uid("boss@kjsindia.com")
        await db.commit()
    await login(client, "raiser@kjsindia.com")
    t = await raise_(
        client, severity="Critical", assignee_ids=[await uid("worker@kjsindia.com")]
    )  # resolve 4 h
    on_time = await raise_(client, severity="Low", assignee_ids=[await uid("worker@kjsindia.com")])
    await age(t["id"], 5 * 60)
    await age(on_time["id"], 5 * 60)  # Low resolves in 45 h
    assert (await run_job("ticket_watch"))["escalated"] == 1
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert got["escalated"] is True
    assert "ticket.escalated" in await kinds("boss@kjsindia.com")
    assert "ticket.escalated" in await kinds("worker@kjsindia.com")
    ev = (await client.get(f"{T}/{t['id']}/events")).json()[-1]
    assert ev["kind"] == "escalated" and ev["actor"] is None and "4 h" in ev["reason"]
    assert (await run_job("ticket_watch"))["escalated"] == 0  # once only


async def test_job_does_nothing_with_the_area_off(client, monkeypatch):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    await age(t["id"], 600)
    from app.core.config import ini
    from app.jobs import runner

    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    assert runner.should_run("ticket_watch", True) is False
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(TicketAssignee))).all() == []
        assert (await db.get(TicketSettings, 1)) is not None


async def test_a_cleared_escalation_stays_cleared(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_ids=[await uid("e@kjsindia.com")])
    await age(t["id"], 600)
    assert (await run_job("ticket_watch"))["escalated"] == 1
    await client.patch(f"{T}/{t['id']}", json={"reason": "handled", "escalated": False}, headers=HDR)
    assert (await run_job("ticket_watch"))["escalated"] == 0


async def test_escalation_with_nobody_to_tell_goes_to_the_admins(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")  # no manager, nobody assigned
    await settings({"auto_assign": {"enabled": False, "after_minutes": 30}})  # stays unassigned
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="High")  # not P1: the admin has no bell yet
    await age(t["id"], 60 * 10)  # High resolves in 9 h
    assert (await run_job("ticket_watch"))["escalated"] == 1
    assert "ticket.escalated" in await kinds("boss@kjsindia.com")


async def test_never_given_back_to_someone_who_left_it_and_disabled_assignees_dont_count(client, monkeypatch):
    daytime(monkeypatch)
    for e in ("a@kjsindia.com", "b@kjsindia.com", "gone@kjsindia.com"):
        await make_user(e)
    await login(client, "a@kjsindia.com")
    a, b = await uid("a@kjsindia.com"), await uid("b@kjsindia.com")
    t = await raise_(client, assignee_ids=[a])
    await client.patch(f"{T}/{t['id']}", json={"reason": "not mine", "remove_assignees": [a]}, headers=HDR)
    async with AsyncSessionLocal() as db:  # the removal was over 30 minutes ago
        from app.models.ticket import TicketEvent

        for e in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))).all():
            e.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        (await db.get(Ticket, t["id"])).created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
    await run_job("ticket_watch")
    got = [p["id"] for p in (await client.get(f"{T}/{t['id']}")).json()["assignees"]]
    assert a not in got and b in got
    # A ticket whose only assignee left the company waits for someone again
    t2 = await raise_(client, assignee_ids=[await uid("gone@kjsindia.com")])
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("gone@kjsindia.com"))).status = "disabled"
        (await db.get(Ticket, t2["id"])).created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        for e in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t2["id"]))).all():
            e.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1
    async with AsyncSessionLocal() as db:
        from app.models.audit import AuditLog

        assert (await db.scalars(select(AuditLog).where(AuditLog.action == "ticket.auto_assign"))).first()


async def test_no_p1_alert_when_a_closed_ticket_is_relabelled(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Low")
    await client.patch(f"{T}/{t['id']}", json={"reason": "done", "status": "Closed"}, headers=HDR)
    await client.patch(f"{T}/{t['id']}", json={"reason": "wrong label", "severity": "Critical"}, headers=HDR)
    assert "ticket.p1" not in await kinds("boss@kjsindia.com")


async def test_a_holiday_counts_as_an_off_day(client, monkeypatch):
    daytime(monkeypatch)
    from zoneinfo import ZoneInfo

    from app.core.config.ini import cfg
    from app.models.calendar import Holiday

    async with AsyncSessionLocal() as db:
        db.add(Holiday(day=datetime.now(ZoneInfo(cfg().app.timezone)).date(), name="Test day"))
        await db.commit()
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    low = await raise_(client, severity="Low")
    await age(low["id"], 60)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0


async def test_ticking_escalated_early_still_tells_managers_at_the_deadline(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("boss@kjsindia.com")
    await make_user("w@kjsindia.com")
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("w@kjsindia.com"))).reporting_to = await uid("boss@kjsindia.com")
        await db.commit()
    await login(client, "w@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_ids=[await uid("w@kjsindia.com")])
    await client.patch(f"{T}/{t['id']}", json={"reason": "looks bad", "escalated": True}, headers=HDR)
    await age(t["id"], 600)
    assert (await run_job("ticket_watch"))["escalated"] == 1
    assert "ticket.escalated" in await kinds("boss@kjsindia.com")


async def test_reopening_a_ticket_that_became_p1_while_closed_alerts(client):
    await make_user("raiser@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client, severity="Low")
    for body in ({"status": "Closed"}, {"severity": "Critical"}, {"status": "Open"}):
        await client.patch(f"{T}/{t['id']}", json={"reason": "x"} | body, headers=HDR)
    assert (await kinds("boss@kjsindia.com")).count("ticket.p1") == 1


async def test_not_given_back_to_the_raiser_unless_nobody_else(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("alone@kjsindia.com")
    await login(client, "alone@kjsindia.com")
    t = await raise_(client)
    await age(t["id"], 60)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1  # the only person: they get it
    await make_user("helper@kjsindia.com")
    t2 = await raise_(client)
    await age(t2["id"], 60)
    await run_job("ticket_watch")
    got = (await client.get(f"{T}/{t2['id']}")).json()["assignees"]
    assert [p["id"] for p in got] == [await uid("helper@kjsindia.com")]


async def test_reopened_or_raised_severity_restarts_the_escalation_clock(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    reopened = await raise_(client, severity="Low", assignee_ids=[me])
    raised = await raise_(client, severity="Medium", assignee_ids=[me])
    await client.patch(f"{T}/{reopened['id']}", json={"reason": "fixed", "status": "Closed"}, headers=HDR)
    await age(reopened["id"], 60 * 24 * 7)  # a week old
    await age(raised["id"], 60 * 5)  # 5 h old
    await client.patch(f"{T}/{reopened['id']}", json={"reason": "broke again", "status": "Open"}, headers=HDR)
    await client.patch(f"{T}/{raised['id']}", json={"reason": "worse", "severity": "Critical"}, headers=HDR)
    assert (await run_job("ticket_watch"))["escalated"] == 0


async def test_reopening_an_already_alerted_p1_does_not_alert_again(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    for st in ("Closed", "Open", "Closed", "Open"):
        await client.patch(f"{T}/{t['id']}", json={"reason": "x", "status": st}, headers=HDR)
    assert (await kinds("boss@kjsindia.com")).count("ticket.p1") == 1


async def _backdate_events(tid: int, minutes: int) -> None:
    from app.models.ticket import TicketEvent

    async with AsyncSessionLocal() as db:
        for e in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == tid))).all():
            e.created_at = e.created_at - timedelta(minutes=minutes)
        t = await db.get(Ticket, tid)
        if t.sla_from:  # the saved clock start moves back with its rows
            t.sla_from -= timedelta(minutes=minutes)
        await db.commit()


async def test_escalates_again_after_a_reopen_and_lowering_buys_no_time(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_ids=[me])
    await age(t["id"], 60 * 24 * 3)
    assert (await run_job("ticket_watch"))["escalated"] == 1
    for st in ("Closed", "Open"):
        await client.patch(f"{T}/{t['id']}", json={"reason": "x", "status": st}, headers=HDR)
    await _backdate_events(t["id"], 60 * 5)  # reopened 5 h ago: past the 4 h again
    assert (await run_job("ticket_watch"))["escalated"] == 1
    # Down to High and back to Critical: the clock keeps running from the raise
    t2 = await raise_(client, severity="Critical", assignee_ids=[me])
    await age(t2["id"], 60 * 5)
    for sev in ("High", "Critical"):
        await client.patch(f"{T}/{t2['id']}", json={"reason": "x", "severity": sev}, headers=HDR)
    assert (await run_job("ticket_watch"))[
        "escalated"
    ] == 1  # 5 h at Critical level: late, toggling buys nothing


async def test_a_deleted_persons_manual_tick_is_not_the_system_escalation(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_ids=[await uid("e@kjsindia.com")])
    await client.patch(f"{T}/{t['id']}", json={"reason": "early", "escalated": True}, headers=HDR)
    from app.models.ticket import TicketEvent

    async with AsyncSessionLocal() as db:  # as if the person was deleted (actor set to NULL)
        for e in (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))).all():
            e.actor_id = None
        await db.commit()
    await age(t["id"], 600)
    assert (await run_job("ticket_watch"))["escalated"] == 1


async def test_p1_alerts_once_per_open_period(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Critical")
    for sev in ("High", "Critical", "High", "Critical"):  # relabelling while open: no new alert
        await client.patch(f"{T}/{t['id']}", json={"reason": "x", "severity": sev}, headers=HDR)
    assert (await kinds("boss@kjsindia.com")).count("ticket.p1") == 1
    # Lowered, closed, made P1 while closed, reopened: a new period, one new alert
    for body in ({"severity": "Low"}, {"status": "Closed"}, {"severity": "Critical"}, {"status": "Open"}):
        await client.patch(f"{T}/{t['id']}", json={"reason": "x"} | body, headers=HDR)
    assert (await kinds("boss@kjsindia.com")).count("ticket.p1") == 2


async def test_moving_from_a_severity_without_sla_starts_the_clock(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Low", assignee_ids=[await uid("e@kjsindia.com")])
    async with AsyncSessionLocal() as db:  # 'Low' with no SLA at all
        row = await ticket_settings_service.get_row(db)
        sev = [
            dict(s)
            for s in row.data.get("severities")
            or (await ticket_settings_service.get_settings(db))["severities"]
        ]
        for s in sev:
            if s["key"] == "Low":
                s["resolve_hours"] = None
        row.data = {**row.data, "severities": sev}
        await db.commit()
    await age(t["id"], 60 * 24 * 3)
    await client.patch(f"{T}/{t['id']}", json={"reason": "worse", "severity": "Critical"}, headers=HDR)
    assert (await run_job("ticket_watch"))["escalated"] == 0


def test_clock_rules():
    from app.services.ticket_sla_service import clock

    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    h = {"Critical": 4, "High": 9, "Low": 45}
    at = lambda m: t0 + timedelta(minutes=m)  # noqa: E731
    sev = lambda a, b, m: ("severity", {"from": a, "to": b}, at(m))  # noqa: E731
    st = lambda a, b, m: ("status", {"from": a, "to": b}, at(m))  # noqa: E731
    done = ["Closed"]
    assert clock(t0, "Open", "Critical", [], h, done) == (at(240), t0)
    # Medium-like (High) raised to Critical late: fresh 4 h from the raise
    assert clock(t0, "Open", "High", [sev("High", "Critical", 300)], h, done)[0] == at(540)
    # Critical lowered and raised back: still from the start
    assert clock(
        t0, "Open", "Critical", [sev("Critical", "High", 200), sev("High", "Critical", 210)], h, done
    )[0] == at(240)
    # Lowered only: the looser deadline counts from the raise
    assert clock(t0, "Open", "Critical", [sev("Critical", "Low", 200)], h, done)[0] == at(45 * 60)
    # More urgent never means more time: Low (45 h) raised to High (9 h) at 44 h stays due at 45 h
    assert clock(t0, "Open", "Low", [sev("Low", "High", 44 * 60)], h, done)[0] == at(45 * 60)
    # Already 50 h late and raised to Critical: still late
    assert clock(t0, "Open", "Low", [sev("Low", "Critical", 50 * 60)], h, done)[0] == at(45 * 60)
    # No SLA, then Critical: from the move
    assert clock(t0, "Open", "Info", [sev("Info", "Critical", 600)], h, done)[0] == at(840)
    assert clock(t0, "Open", "Info", [], h, done)[0] is None
    # Reopened: a new clock from the reopen
    assert clock(t0, "Open", "Critical", [st("Open", "Closed", 60), st("Closed", "Open", 1000)], h, done) == (
        at(1240),
        at(1000),
    )


async def test_p1_alert_is_an_activity_row_even_when_nobody_gets_it(client):
    await make_user("only@kjsindia.com", role="admin")  # the only admin raises it: nobody else to tell
    await login(client, "only@kjsindia.com")
    t = await raise_(client, severity="Critical")
    ev = [e["kind"] for e in (await client.get(f"{T}/{t['id']}/events")).json()]
    assert "p1_alert" in ev
    await make_user("oncall@kjsindia.com")
    await settings({"p1_alert_user_ids": [await uid("oncall@kjsindia.com")]})
    for sev in ("High", "Critical"):  # same incident: no 'first' alert now
        await client.patch(f"{T}/{t['id']}", json={"reason": "x", "severity": sev}, headers=HDR)
    assert await kinds("oncall@kjsindia.com") == []


async def test_the_leads_available_switch_does_not_stop_auto_assign(client, monkeypatch):
    daytime(monkeypatch)
    for e in ("raiser@kjsindia.com", "away@kjsindia.com", "here@kjsindia.com"):
        await make_user(e)
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("away@kjsindia.com"))).is_available = False
        await db.commit()
    await login(client, "raiser@kjsindia.com")
    busy = await raise_(client, assignee_ids=[await uid("here@kjsindia.com")])  # 'here' has 1, 'away' has 0
    t = await raise_(client)
    await age(t["id"], 60)
    await run_job("ticket_watch")
    got = [p["id"] for p in (await client.get(f"{T}/{t['id']}")).json()["assignees"]]
    assert got == [await uid("away@kjsindia.com")] and busy  # 'away' only stopped receiving leads


async def test_a_late_escalated_ticket_raised_to_critical_stays_late_without_a_second_bell(
    client, monkeypatch
):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="High", assignee_ids=[await uid("e@kjsindia.com")])  # 9 h
    await age(t["id"], 60 * 10)
    assert (await run_job("ticket_watch"))["escalated"] == 1
    await client.patch(f"{T}/{t['id']}", json={"reason": "worse", "severity": "Critical"}, headers=HDR)
    assert (await client.get(T)).json()["counts"]["breached"] == 1  # more urgent: no fresh 4 h
    assert (await run_job("ticket_watch"))["escalated"] == 0  # escalated already for this deadline


async def test_many_already_escalated_tickets_do_not_block_a_new_late_one(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    me = await uid("e@kjsindia.com")
    old = [await raise_(client, severity="Critical", assignee_ids=[me]) for _ in range(3)]
    for o in old:
        await age(o["id"], 60 * 24)
    assert (await run_job("ticket_watch"))["escalated"] == 3
    new = await raise_(client, severity="Critical", assignee_ids=[me])
    await age(new["id"], 60 * 5)
    assert (await run_job("ticket_watch"))["escalated"] == 1


async def test_the_list_shows_the_same_deadline_the_job_uses(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client, severity="Medium", assignee_ids=[await uid("e@kjsindia.com")])
    await age(t["id"], 60 * 20)
    await client.patch(f"{T}/{t['id']}", json={"reason": "worse", "severity": "Critical"}, headers=HDR)
    got = (await client.get(f"{T}/{t['id']}")).json()
    due = datetime.fromisoformat(got["resolution_due"])
    assert due > datetime.now(timezone.utc) + timedelta(hours=3)  # a fresh 4 h, not 16 h overdue
    assert (await client.get(T)).json()["counts"]["breached"] == 0
    assert (await run_job("ticket_watch"))["escalated"] == 0


async def test_a_reopened_unassigned_ticket_waits_its_minutes_again(client, monkeypatch):
    daytime(monkeypatch)
    await make_user("e@kjsindia.com")
    await make_user("helper@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    await client.patch(f"{T}/{t['id']}", json={"reason": "sorted", "status": "Closed"}, headers=HDR)
    await age(t["id"], 60 * 24 * 3)
    await _backdate_events(t["id"], 60 * 24 * 3)
    await client.patch(f"{T}/{t['id']}", json={"reason": "back again", "status": "Open"}, headers=HDR)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 0  # reopened a moment ago
    await _backdate_events(t["id"], 31)
    assert (await run_job("ticket_watch"))["auto_assigned"] == 1
