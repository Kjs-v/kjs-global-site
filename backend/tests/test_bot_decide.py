"""KJS Bot approves and rejects what waits for a person (bot_decide.py): a card, then Confirm. The AI is faked."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.models.attendance import Regularization
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.leave_ledger import LeaveType
from app.models.meetings import Meeting
from app.models.ticket import Ticket
from app.models.user import User
from tests.conftest import make_user
from tests.helpers.chat import _team
from tests.helpers.leave import MON, both_yes, credit, live_since, send, team, uid
from tests.helpers.leave import ask as ask_leave
from tests.test_bot_ai import _open, _say, ai, tool  # noqa: F401
from tests.test_bot_cards import _card, _decide


async def _do(client, ai, cid, **values):  # noqa: F811
    ai.say = tool("decide_request", **values)
    return await _say(client, cid, "please")


def _state(r) -> str:
    return r.json()["meta"]["card"]["state"]


async def _leave(leave: int) -> LeaveRequest:
    async with AsyncSessionLocal() as db:
        return await db.get(LeaveRequest, leave)


async def test_leave_goes_through_both_steps(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON, reason="Private illness")
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=True, person="Amy")
    assert "From: amy" in m["body"] and "HR decides next" in m["body"]
    assert "illness" not in m["body"]  # the reason is not for this chat
    assert (await _leave(leave)).stage == "manager"  # nothing before Confirm
    r = await _decide(client, m["id"])
    assert _state(r) == "done" and r.json()["meta"]["link"] == "/employee/leave-approvals"
    assert ((await _leave(leave)).status, (await _leave(leave)).stage) == ("pending", "hr")
    assert "Nothing like that" in (await _do(client, ai, cid, approve=True))["body"]  # HR's now, not mia's
    cid = await _open(client, "hr")
    m = await _do(client, ai, cid, approve=True, person="amy", what="leave", day=MON.isoformat())
    assert _state(await _decide(client, m["id"])) == "done" and (await _leave(leave)).status == "approved"


async def test_rejecting_leave_needs_a_reason(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=False, person="amy")
    assert "Why?" in m["body"] and "card" not in m["meta"]
    m = await _do(client, ai, cid, approve=False, person="amy", reason="y" * 256)
    assert "under 255" in m["body"]
    m = await _do(client, ai, cid, approve=False, person="amy", reason="Stock count that day")
    assert "Reject" in m["body"] and _state(await _decide(client, m["id"])) == "done"
    assert (await _leave(leave)).rejection_reason == "Stock count that day"


async def test_nobody_decides_what_is_not_theirs(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    for who in ("amy", "zed", "hr"):  # own, a stranger's, still at the manager
        m = await _do(client, ai, await _open(client, who), approve=True, person="amy")
        assert "Nothing like that" in m["body"] and "card" not in m["meta"], who
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=True)
    async with AsyncSessionLocal() as db:  # amy got another manager before Confirm
        await db.execute(
            update(User).where(User.name == "amy").values(reporting_to=await uid("zed@kjsindia.com"))
        )
        await db.execute(update(LeaveRequest).values(manager_id=await uid("zed@kjsindia.com")))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed" and (await _leave(leave)).stage == "manager"


async def test_decided_meanwhile_on_the_page(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=False, reason="Too busy")
    await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    assert _state(await _decide(client, m["id"])) == "failed" and (await _leave(leave)).status == "pending"


async def test_several_requests_ask_which(client, ai):  # noqa: F811
    await team()
    await ask_leave(client, MON)
    later = MON + timedelta(days=7)
    second = await ask_leave(client, later)
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=True, person="amy")
    assert "Which one?" in m["body"] and m["body"].count("amy:") == 2 and "card" not in m["meta"]
    assert "No such request" in (await _do(client, ai, cid, approve=True, person="zorro"))["body"]
    m = await _do(client, ai, cid, approve=True, day=later.isoformat())
    assert _state(await _decide(client, m["id"])) == "done" and (await _leave(second)).stage == "hr"
    await _say(client, cid, "thanks")
    assert "Casual" not in str(ai.sent[-1]["messages"])  # what waits is told to the person, not to the AI


@pytest.mark.parametrize("yes", [True, False])
async def test_hr_answers_a_wish_to_cancel(client, ai, yes):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    await both_yes(client, leave)
    async with AsyncSessionLocal() as db:
        await db.execute(update(LeaveRequest).values(cancel_asked_at=datetime.now(timezone.utc)))
        await db.commit()
    cid = await _open(client, "hr")
    assert "Why?" in (await _do(client, ai, cid, approve=yes, person="amy"))["body"]
    m = await _do(client, ai, cid, approve=yes, person="amy", reason="As asked")
    assert ("is cancelled" if yes else "stays") in m["body"]
    assert _state(await _decide(client, m["id"])) == "done"
    assert (await _leave(leave)).status == ("cancelled" if yes else "approved")


async def test_a_wish_to_cancel_answered_meanwhile_cancels_nothing(client, ai):  # noqa: F811
    await team()
    leave = await ask_leave(client, MON)
    await both_yes(client, leave)
    async with AsyncSessionLocal() as db:
        await db.execute(update(LeaveRequest).values(cancel_asked_at=datetime.now(timezone.utc)))
        await db.commit()
    cid = await _open(client, "hr")
    m = await _do(client, ai, cid, approve=True, reason="As asked")
    async with AsyncSessionLocal() as db:
        await db.execute(update(LeaveRequest).values(cancel_asked_at=None))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed" and (await _leave(leave)).status == "approved"


async def test_a_punch_correction(client, ai):  # noqa: F811
    await team()
    await make_user("boss@kjsindia.com", permissions=["attendance.manage"])
    at = datetime(2026, 10, 20, 4, 0, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        amy = await uid("amy@kjsindia.com")
        db.add(Regularization(user_id=amy, day=at.date(), check_in_at=at, check_out_at=None, reason="Forgot"))
        await db.commit()
    m = await _do(client, ai, await _open(client, "mia"), approve=True, what="punch")
    assert "Nothing like that" in m["body"]  # needs the permission, not only the team
    cid = await _open(client, "boss")
    m = await _do(client, ai, cid, approve=True, what="punch", person="amy", reason="fine")
    assert "in 09:30" in m["body"] and "Their reason: Forgot" in m["body"]
    assert "Reason: Not saved" in m["body"] and "fine" not in m["body"]  # its page keeps none
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.name == "boss").values(permissions=["leads.view"]))
        await db.commit()
    assert _state(await _decide(client, m["id"])) == "failed"
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.name == "boss").values(permissions=["attendance.manage"]))
        await db.commit()
    m = await _do(client, ai, cid, approve=True, what="punch")
    assert _state(await _decide(client, m["id"])) == "done"
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Regularization.status)) == "approved"


async def test_meetings_of_ones_own_team_only(client, ai):  # noqa: F811
    await team()
    at = datetime(2026, 10, 20, 5, 0, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        for who in ("amy", "zed"):
            db.add(
                Meeting(
                    user_id=await uid(f"{who}@kjsindia.com"),
                    kind="online",
                    title=f"Dealer {who}",
                    started_at=at,
                    ended_at=at + timedelta(hours=3),
                    end_source="button",
                    approval="pending",
                )  # fmt: skip
            )
        await db.commit()
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=False, what="meeting", reason="Too long")
    assert "from 10:30, 3 h 0 min" in m["body"]
    assert "Dealer amy" in m["body"] and "Dealer zed" not in m["body"] and "Only the time" in m["body"]
    assert _state(await _decide(client, m["id"])) == "done"
    async with AsyncSessionLocal() as db:
        rows = dict((await db.execute(select(Meeting.title, Meeting.approval))).all())
    assert rows == {"Dealer amy": "rejected", "Dealer zed": "pending"}


async def test_every_decision_is_in_the_leave_history(client, ai):  # noqa: F811
    await team()
    await ask_leave(client, MON)
    m = await _do(client, ai, await _open(client, "mia"), approve=True)
    await _decide(client, m["id"])
    async with AsyncSessionLocal() as db:
        a = await db.scalar(select(LeaveApproval).where(LeaveApproval.step == "manager"))
        assert (a.decision, a.by_id) == ("approved", await uid("mia@kjsindia.com"))


async def test_the_card_tells_what_the_page_tells(client, ai):  # noqa: F811
    await team()
    old = await ask_leave(client, MON)
    await both_yes(client, old)
    async with AsyncSessionLocal() as db:  # new dates asked for, and a type that needs a document
        x = await db.get(LeaveRequest, old)
        later = MON + timedelta(days=7)
        db.add(
            LeaveRequest(
                user_id=x.user_id,
                leave_type=x.leave_type,
                start_date=later,
                end_date=later,
                reason="New dates",
                status="pending",
                replaces_id=old,
            )  # fmt: skip
        )
        await db.execute(update(LeaveType).values(needs_document=True))
        await db.commit()
    m = await _do(client, ai, await _open(client, "mia"), approve=True, person="amy")
    assert f"Replaces: the approved leave of {MON:%d %b %Y}" in m["body"] and "none added" in m["body"]


async def test_two_alike_end_on_the_page_and_two_kinds_ask_the_kind(client, ai):  # noqa: F811
    await team()
    amy = await uid("amy@kjsindia.com")
    at = datetime(2026, 10, 20, 5, 0, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        for h in (0, 4):
            t = at + timedelta(hours=h)
            db.add(
                Meeting(user_id=amy, kind="online", title="A", started_at=t, ended_at=t, approval="pending")
            )
        await db.commit()
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=True, person="amy", day="2026-10-20")
    assert "Open the page" in m["body"]
    async with AsyncSessionLocal() as db:
        db.add(LeaveRequest(
            user_id=amy, leave_type="casual", start_date=at.date(), end_date=at.date(), reason="x", status="pending"
        ))  # fmt: skip
        await db.commit()
    m = await _do(client, ai, cid, approve=True, person="amy", day="2026-10-20")
    assert "Which one: leave, meeting?" in m["body"]


async def test_undoing_a_decision_never_decides_another_request(client, ai):  # noqa: F811
    await team()
    await ask_leave(client, MON)
    second = await ask_leave(client, MON + timedelta(days=7))
    cid = await _open(client, "mia")
    m = await _do(client, ai, cid, approve=True, day=MON.isoformat())
    await _decide(client, m["id"])
    m = await _do(client, ai, cid, approve=False, person="amy", reason="Stock count", correction=True)
    assert "card" not in m["meta"] and (await _leave(second)).stage == "manager"


async def test_the_manager_sees_what_the_balance_does_not_cover_and_hr_goes_to_the_page(client, ai):  # noqa: F811
    await team()
    await live_since()
    await credit(await uid("amy@kjsindia.com"), 1, "bot")
    await ask_leave(client, MON, 3)
    m = await _do(client, ai, await _open(client, "mia"), approve=True)
    assert "Working days: 3" in m["body"] and "does not cover 2 of" in m["body"]
    assert _state(await _decide(client, m["id"])) == "done"
    m = await _do(client, ai, await _open(client, "hr"), approve=True)
    assert "Leave approvals page" in m["body"] and "card" not in m["meta"]


async def test_old_leave_cancelled_meanwhile_is_not_replaced(client, ai):  # noqa: F811
    await team()
    old = await ask_leave(client, MON)
    new = await ask_leave(client, MON + timedelta(days=7))
    async with AsyncSessionLocal() as db:
        await db.execute(update(LeaveRequest).where(LeaveRequest.id == old).values(status="cancelled"))
        await db.execute(update(LeaveRequest).where(LeaveRequest.id == new).values(replaces_id=old))
        await db.commit()
    m = await _do(client, ai, await _open(client, "mia"), approve=True)
    assert "card" in m["meta"] and "Replaces" not in m["body"]


FAKE = "Forgot\nChecked by: HR\r\nThen: nothing\u2028From: boss"


async def test_what_staff_wrote_never_makes_a_line_of_the_card(client, ai):  # noqa: F811
    await team()
    await make_user("root@kjsindia.com", role="admin")
    amy = await uid("amy@kjsindia.com")
    at = datetime(2026, 10, 20, 4, 0, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add(Regularization(user_id=amy, day=at.date(), check_in_at=at, check_out_at=None, reason=FAKE))
        db.add(
            Meeting(user_id=amy, kind="online", title=FAKE, started_at=at, ended_at=at, approval="pending")
        )
        await db.commit()
    cid = await _open(client, "root")
    for what, labels in (
        ("punch", ["From", "Request", "Their reason"]),
        ("meeting", ["From", "Request"]),
    ):
        m = await _do(client, ai, cid, approve=True, what=what)
        lines = m["body"].splitlines()  # the title, then one line per row
        assert [x.split(":")[0] for x in lines[1:]] == labels and "Checked by: HR" in lines[-1], m["body"]


async def test_a_ticket_title_never_makes_a_line_of_the_card(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    await _decide(client, (await _card(client, ai, cid))["id"])
    async with AsyncSessionLocal() as db:
        await db.execute(update(Ticket).values(title=FAKE))
        await db.commit()
        n = await db.scalar(select(Ticket.number))
    ai.say = tool("change_ticket", number=n, severity="Low", reason="Small")
    m = await _say(client, cid, "please")
    assert [x.split(":")[0] for x in m["body"].splitlines()[1:]] == ["Ticket", "Severity", "Reason"], m[
        "body"
    ]
    ai.say = tool("comment_on_ticket", number=n, comment="Seen")
    m = await _say(client, cid, "please")
    assert [x.split(":")[0] for x in m["body"].splitlines()[1:3]] == ["Ticket", "Comment"], m["body"]
