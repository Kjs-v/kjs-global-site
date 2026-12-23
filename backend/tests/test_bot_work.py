"""KJS Bot changes a ticket, works on a lead, cancels leave: a card, then Confirm (bot_work.py). The AI is faked."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.models.ticket import Ticket, TicketEvent
from app.models.user import User
from tests.helpers.chat import _team
from tests.helpers.leave import MON, both_yes, team
from tests.helpers.leave import ask as ask_leave
from tests.test_bot_ai import _open, _say, ai, tool  # noqa: F401
from tests.test_bot_cards import _card, _count, _decide


async def _do(client, ai, cid, name, **values):  # noqa: F811
    ai.say = tool(name, **values)
    return await _say(client, cid, "please")


async def _ticket(client, ai, cid) -> int:  # noqa: F811
    await _decide(client, (await _card(client, ai, cid))["id"])
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Ticket.number).order_by(Ticket.id.desc()))


async def _statuses(client) -> tuple[str, str]:
    s = (await client.get("/api/v1/tickets/settings")).json()["statuses"]
    return s[0]["key"], next(x["key"] for x in s if x.get("done"))


def _state(r) -> str:
    return r.json()["meta"]["card"]["state"]


# ---------- Tickets ----------
async def test_change_a_ticket(client, ai):  # noqa: F811
    ids = await _team("ravi", "meena")
    cid = await _open(client)
    n = await _ticket(client, ai, cid)
    new, done = await _statuses(client)
    m = await _do(
        client,
        ai,
        cid,
        "change_ticket",
        number=n,
        status=done,
        severity="Low",
        assignee="Meena",
        reason="Fixed",
    )
    assert f"Status: {new} -> {done}" in m["body"] and "Severity: High -> Low" in m["body"]
    assert "Assigned to: nobody -> meena" in m["body"] and "Reason: Fixed" in m["body"]
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(Ticket.status))) == new  # nothing before Confirm
    assert _state(await _decide(client, m["id"])) == "done"
    async with AsyncSessionLocal() as db:
        t = await db.scalar(select(Ticket))
        assert (t.status, t.severity, t.assignee_id) == (done, "Low", ids["meena"])
        assert "Fixed" in (await db.scalars(select(TicketEvent.reason))).all()
    m = await _do(
        client, ai, cid, "change_ticket", number=n, severity="High", reason="Again", correction=True
    )
    assert _state(await _decide(client, m["id"])) == "done"  # a second change after Confirm is fine
    m = await _do(client, ai, cid, "change_ticket", number=n, assignee="nobody", reason="Left")
    assert _state(await _decide(client, m["id"])) == "done"
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(Ticket.assignee_id))) is None


async def test_ticket_changes_that_need_a_question(client, ai):  # noqa: F811
    await _team("ravi", "meena")
    cid = await _open(client)
    n = await _ticket(client, ai, cid)
    new, done = await _statuses(client)
    for values, says in (
        ({"number": 999_999, "status": done}, "no ticket"),
        ({"number": n}, "What should change"),
        ({"number": n, "severity": "High", "reason": "x"}, "like that already"),
        ({"number": n, "severity": "Low"}, "Why?"),
        ({"number": n, "status": "Moon", "reason": "x"}, "Which status"),
        ({"number": n, "assignee": "Zorro", "reason": "x"}, "can't find Zorro"),
        ({"number": n, "severity": "Low", "reason": "y" * 4000}, "Keep the reason under"),
    ):
        m = await _do(client, ai, cid, "change_ticket", **values)
        assert says in m["body"] and "card" not in m["meta"], (values, m["body"])
    m = await _do(client, ai, cid, "change_ticket", number=n, status=done, reason="Fixed")
    await _decide(client, m["id"])
    cid = await _open(client, "meena")  # not hers, not an admin
    m = await _do(client, ai, cid, "change_ticket", number=n, status=new, reason="Again")
    assert "can reopen" in m["body"] and "card" not in m["meta"]


async def test_a_ticket_changed_meanwhile_is_not_overwritten(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    n = await _ticket(client, ai, cid)
    m = await _do(client, ai, cid, "change_ticket", number=n, severity="Low", reason="Small")
    async with AsyncSessionLocal() as db:
        await db.execute(update(Ticket).values(severity="Critical"))
        await db.commit()
    r = await _decide(client, m["id"])
    assert _state(r) == "failed" and "meanwhile" in r.json()["meta"]["card"]["note"]
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(Ticket.severity))) == "Critical"


# ---------- Leads ----------
async def _lead(name="Omar", company="", to: int | None = None, status="new") -> int:
    async with AsyncSessionLocal() as db:
        x = Lead(
            source="enquiry_form", name=name, company=company, phone="+971501234567", email="o@alnoor.ae",
            consent=True, consent_at=datetime.now(timezone.utc), assigned_to=to, status=status,
        )  # fmt: skip
        db.add(x)
        await db.commit()
        return x.id


async def _sales(*names) -> dict[str, int]:
    """Admins: they may see every lead."""
    ids = await _team(*names)
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.id.in_(ids.values())).values(role="admin"))
        await db.commit()
    return ids


async def test_a_note_a_status_and_a_handover(client, ai):  # noqa: F811
    ids = await _sales("ravi", "meena")
    lead = await _lead("Omar", "Al Noor", ids["ravi"])
    cid = await _open(client)
    m = await _do(client, ai, cid, "change_lead", lead="al noor", note="Wants samples", kind="call")
    assert f"Lead: #{lead} Omar, Al Noor" in m["body"] and "new -> contacted" in m["body"]
    assert "501234567" not in m["body"] and "o@alnoor" not in m["body"]
    assert await _count(LeadNote) == 0
    r = await _decide(client, m["id"])
    assert _state(r) == "done" and r.json()["meta"]["link"] == f"/employee/contacts/{lead}"
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), status="closed")
    assert "How did it end" in m["body"]
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), outcome="Order won")
    assert "Status: contacted -> closed" in m["body"] and "Outcome: Order won" in m["body"]
    assert _state(await _decide(client, m["id"])) == "done"
    other = await _lead("Sara", to=ids["ravi"])
    m = await _do(client, ai, cid, "change_lead", lead=f"#{other}", hand_to="Meena")
    assert _state(await _decide(client, m["id"])) == "done"
    async with AsyncSessionLocal() as db:
        x, y = await db.get(Lead, lead), await db.get(Lead, other)
        assert (x.status, x.outcome, y.assigned_to) == ("closed", "order_won", ids["meena"])


async def test_leads_that_need_a_question(client, ai):  # noqa: F811
    ids = await _sales("ravi", "meena")
    a, b = (
        await _lead("Omar Aziz", to=ids["ravi"]),
        await _lead("Omar Khan", to=ids["ravi"], status="contacted"),
    )
    cid = await _open(client)
    for values, says in (
        ({"lead": "omar", "note": "x"}, f"#{a} Omar Aziz (new)"),
        ({"lead": "%", "note": "x"}, "can't find a lead"),
        ({"lead": "99999999999999", "note": "x"}, "can't find a lead"),
        ({"lead": " ", "note": "x"}, "Which lead?"),
        ({"lead": str(a)}, "What should I do"),
        ({"lead": str(a), "note": "x", "hand_to": "Meena"}, "One thing per card"),
        ({"lead": str(b), "status": "contacted"}, "already contacted"),
        ({"lead": str(a), "status": "sold"}, "Which status"),
        ({"lead": str(a), "hand_to": "ravi"}, "has it already"),
        ({"lead": str(a), "note": "y" * 2001}, "under 2000"),
    ):
        m = await _do(client, ai, cid, "change_lead", **values)
        assert says in m["body"] and "card" not in m["meta"], (values, m["body"])
    await _say(client, cid, "the first")
    assert "Khan" not in str(ai.sent[-1]["messages"])  # names from our leads are not sent to the AI


async def test_leads_only_for_those_who_have_them(client, ai):  # noqa: F811
    ids = await _team("ravi", "meena")
    cid = await _open(client)
    await _say(client, cid, "hello")
    offered = "change_lead" in ai.sent[-1]["tools"]
    r = await client.get("/api/v1/employee/leads")
    assert offered is (r.status_code == 200)
    if offered:  # someone else's lead is not found, and not told to exist
        await _lead("Secret Buyer", to=ids["meena"])
        m = await _do(client, ai, cid, "change_lead", lead="secret", note="x")
        assert "can't find a lead" in m["body"]


async def test_a_lead_that_moved_away_before_confirm(client, ai):  # noqa: F811
    ids = await _sales("ravi", "meena")
    lead = await _lead(to=ids["ravi"])
    cid = await _open(client)
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), status="contacted")
    async with AsyncSessionLocal() as db:
        await db.execute(update(Lead).values(status="closed", outcome="spam"))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed"
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), note="Late note")
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.id == ids["ravi"]).values(role="employee", role_id=None))
        await db.execute(update(Lead).values(assigned_to=ids["meena"]))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed" and await _count(LeadNote) == 0


# ---------- Leave ----------
async def _leave_status(leave: int) -> str:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(LeaveRequest.status).where(LeaveRequest.id == leave))


async def test_cancel_leave(client, ai):  # noqa: F811
    await team()
    first = await ask_leave(client, MON)
    cid = await _open(client, "amy")
    m = await _do(client, ai, cid, "cancel_leave")
    assert "it still waits" in m["body"] and await _leave_status(first) == "pending"
    assert _state(await _decide(client, m["id"])) == "done" and await _leave_status(first) == "cancelled"
    assert "can't find coming leave" in (await _do(client, ai, cid, "cancel_leave"))["body"]


async def test_cancel_approved_leave_asks_hr(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    await both_yes(client, leave)
    cid = await _open(client, "amy")
    m = await _do(client, ai, cid, "cancel_leave", day=MON.isoformat())
    assert "HR is asked" in m["body"]
    r = await _decide(client, m["id"])
    assert "Sent to HR" in r.json()["meta"]["card"]["note"] and await _leave_status(leave) == "approved"


@pytest.mark.parametrize("who", ["mia"])
async def test_someone_elses_leave_is_not_found(client, ai, who):  # noqa: F811
    await team()
    await ask_leave(client, MON)
    cid = await _open(client, who)
    assert (
        "can't find coming leave" in (await _do(client, ai, cid, "cancel_leave", day=MON.isoformat()))["body"]
    )


async def test_a_correction_after_confirm_leaves_other_waiting_cards(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    one, two = await _ticket(client, ai, cid), await _ticket(client, ai, cid)
    waiting = await _do(client, ai, cid, "change_ticket", number=one, severity="Low", reason="a")
    m = await _do(client, ai, cid, "change_ticket", number=two, severity="Low", reason="b")
    await _decide(client, m["id"])
    await _do(client, ai, cid, "change_ticket", number=two, severity="Critical", reason="c", correction=True)
    assert _state(await _decide(client, waiting["id"])) == "done"


async def test_a_handover_never_takes_a_lead_from_a_third_person(client, ai):  # noqa: F811
    ids = await _sales("ravi", "meena", "asha")
    lead = await _lead(to=ids["ravi"])
    cid = await _open(client)
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), hand_to="Meena")
    assert "Moves: ravi -> meena" in m["body"]
    async with AsyncSessionLocal() as db:
        await db.execute(update(Lead).values(assigned_to=ids["asha"]))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed"
    async with AsyncSessionLocal() as db:
        assert (await db.get(Lead, lead)).assigned_to == ids["asha"]


async def test_a_free_lead_without_a_name(client, ai):  # noqa: F811
    await _sales("ravi")
    lead = await _lead("")
    m = await _do(
        client, ai, await _open(client), "change_lead", lead=str(lead), note="Asked prices", kind="call"
    )
    assert f"#{lead} (no name)" in m["body"] and "alnoor" not in m["body"] and "4567" not in m["body"]
    assert "it becomes yours" in m["body"]


async def test_the_waiting_change_of_an_approved_leave(client, ai):  # noqa: F811
    await team()
    old = await ask_leave(client, MON)
    await both_yes(client, old)
    async with AsyncSessionLocal() as db:  # new dates asked for: overlaps the approved one
        x = await db.get(LeaveRequest, old)
        new = LeaveRequest(
            user_id=x.user_id, leave_type=x.leave_type, start_date=MON, end_date=MON, reason="New dates",
            status="pending", replaces_id=old,
        )  # fmt: skip
        db.add(new)
        await db.commit()
        waiting = new.id
    cid = await _open(client, "amy")
    assert "pending or approved" in (await _do(client, ai, cid, "cancel_leave", day=MON.isoformat()))["body"]
    m = await _do(client, ai, cid, "cancel_leave", day=MON.isoformat(), which="pending")
    assert _state(await _decide(client, m["id"])) == "done"
    assert (await _leave_status(waiting), await _leave_status(old)) == ("cancelled", "approved")


def test_a_value_that_may_be_empty_may_be_sent_empty():
    from app.services import bot_ai

    words = {"change_lead": {"kind": ["note"], "status": ["closed"]}, "raise_ticket": {"severity": ["High"]}}
    tools = {t["name"]: t["parameters"]["properties"] for t in bot_ai.tools_for(bot_ai.ACTIONS, words)}
    assert tools["change_lead"]["status"]["enum"] == ["closed", ""]
    assert tools["change_lead"]["kind"]["enum"] == ["note"] and tools["raise_ticket"]["severity"]["enum"] == [
        "High"
    ]


async def test_a_note_corrected_after_confirm_is_not_added_twice(client, ai):  # noqa: F811
    ids = await _sales("ravi")
    lead = await _lead(to=ids["ravi"])
    cid = await _open(client)
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), note="Wants 50")
    await _decide(client, m["id"])
    m = await _do(client, ai, cid, "change_lead", lead=str(lead), note="Wants 500", correction=True)
    assert "card" not in m["meta"] and await _count(LeadNote) == 1


async def test_correcting_the_first_after_cancelling_the_second(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    first = await _card(client, ai, cid)
    second = await _card(client, ai, cid, title="Lights on floor three broken")
    await _decide(client, second["id"], False)
    await _card(client, ai, cid, severity="Low", correction=True)
    assert _state(await _decide(client, first["id"])) == "replaced"


async def test_a_lead_that_changed_hands_before_confirm(client, ai):  # noqa: F811
    ids = await _sales("ravi", "meena")
    lead = await _lead()
    cid = await _open(client)
    call = await _do(client, ai, cid, "change_lead", lead=str(lead), note="Called", kind="call")
    plain = await _do(client, ai, cid, "change_lead", lead=str(lead), note="Nice buyer")
    close = await _do(client, ai, cid, "change_lead", lead=str(lead), status="closed", outcome="Spam")
    assert "other free enquiries" in call["body"] and "other free enquiries" not in close["body"]
    async with AsyncSessionLocal() as db:
        await db.execute(update(Lead).values(assigned_to=ids["meena"]))
        await db.commit()
    assert [_state(await _decide(client, m["id"])) for m in (call, close, plain)] == [
        "failed",
        "failed",
        "done",
    ]
    async with AsyncSessionLocal() as db:
        x = await db.get(Lead, lead)
        assert (x.status, x.assigned_to) == ("new", ids["meena"])
