"""The bell: requests that need an answer, and copies of employees' notifications for admins (Team activity)."""

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.user import User
from app.services import (
    attendance_service,
    auth_service,
    complaint_service,
    leave_service,
    notification_service,
    task_service,
)
from app.services.attendance import regularization
from app.services.auth import approvals
from app.services.leads import work
from tests.conftest import HDR, login, make_user

BELL = "/api/v1/employee/notifications"


async def _user(email: str, **fields) -> User:
    await make_user(email, **{k: v for k, v in fields.items() if k in ("role", "permissions")})
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


@pytest.fixture
async def team(client):
    """Two admins, one manager who may decide attendance, one employee."""
    return {
        "a": await _user("a@kjsindia.com", role="admin"),
        "b": await _user("b@kjsindia.com", role="admin"),
        "boss": await _user("manager@kjsindia.com", permissions=["leads.view", "attendance.manage"]),
        "me": await _user("me@kjsindia.com", permissions=["leads.view"]),
    }


async def _rows(kind=None, copies=None, unread=False):
    q = select(Notification).order_by(Notification.id)
    if kind:
        q = q.where(Notification.kind == kind)
    if copies is not None:
        q = q.where(Notification.team_copy.is_(copies))
    if unread:
        q = q.where(Notification.read_at.is_(None))
    async with AsyncSessionLocal() as db:
        return (await db.scalars(q)).all()


async def _ids(kind, **k):
    return sorted(n.user_id for n in await _rows(kind, **k))


async def _do(fn, user, *args, **kw):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(user) if user is not None else None, *args, **kw)


def _in(*users):
    return sorted(u.id for u in users)


MONDAY = date(2026, 12, 7)


# ---------- Requests that need an answer ----------
async def test_a_leave_request_reaches_everyone_who_may_decide(team):
    await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "a private illness")
    rows = await _rows("leave.request")
    assert sorted(n.user_id for n in rows) == _in(team["a"], team["b"], team["boss"])
    assert all(not n.team_copy and n.link.startswith("/admin/team-attendance") for n in rows)
    assert "private illness" not in str([(n.title, n.body) for n in await _rows()])


async def test_nobody_is_told_about_their_own_request(team):
    await _do(leave_service.request_leave, team["a"], "casual", MONDAY, MONDAY, "x")
    assert await _ids("leave.request") == _in(team["b"], team["boss"])


@pytest.mark.parametrize("approve, word", [(True, "approved"), (False, "rejected")])
async def test_a_decided_leave_clears_every_bell_and_tells_the_employee(team, approve, word):
    req = await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "x")
    other = await _do(
        leave_service.request_leave,
        team["me"],
        "sick",
        MONDAY + timedelta(days=1),
        MONDAY + timedelta(days=1),
        "x",
    )
    async with AsyncSessionLocal() as db:
        await leave_service.decide_leave(
            db, await db.merge(team["a"]), req["id"], approve, "no cover that day"
        )
    left = await _rows("leave.request", unread=True)
    assert len(left) == 3 and all(
        n.link.endswith(f"={other['id']}") for n in left
    )  # the other request still waits
    mine = [n for n in await _rows("leave.decided", copies=False)]
    assert [n.user_id for n in mine] == [team["me"].id] and word in mine[0].title
    assert ("no cover" in mine[0].body) is (not approve)
    assert [n.user_id for n in await _rows("leave.decided", copies=True)] == [
        team["b"].id
    ]  # not the one who decided
    settled = [n for n in await _rows("leave.request") if n.read_at]
    assert {n.email_status for n in settled} == {"skipped"}  # no email about something already decided


async def test_a_missed_punch_request_and_its_answer(team):
    reg = await _do(
        regularization.request_regularization,
        team["me"],
        attendance_service.today_local() - timedelta(days=1),
        "09:30",
        None,
        "x",
    )
    assert await _ids("attendance.request") == _in(team["a"], team["b"], team["boss"])
    async with AsyncSessionLocal() as db:
        await regularization.decide(db, await db.merge(team["b"]), reg.id, False)
    assert await _rows("attendance.request", unread=True) == []
    assert await _ids("attendance.decided", copies=False) == [team["me"].id]
    assert await _ids("attendance.decided", copies=True) == [team["a"].id]


async def test_an_admin_deciding_their_own_request_is_not_told(team):
    reg = await _do(
        regularization.request_regularization,
        team["a"],
        attendance_service.today_local() - timedelta(days=1),
        "09:30",
        None,
        "x",
    )
    async with AsyncSessionLocal() as db:
        await regularization.decide(db, await db.merge(team["a"]), reg.id, False)
    assert await _ids("attendance.decided", copies=False) == []


async def test_attendance_hidden_from_staff_rings_only_admins(team, monkeypatch):
    for area in ("ATTENDANCE", "BREAKS", "MONITORING", "BATCHES", "PEOPLE"):  # the others need the first
        monkeypatch.setenv(f"KJS__MODULES__{area}", "admin")
    ini.reload_now()
    await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "x")
    assert await _ids("leave.request") == _in(team["a"], team["b"])


async def _signup(monkeypatch, email="new@x.test", name="New Person"):
    async def claims(*a, **k):
        return {"uid": f"uid-{email}", "email": email, "email_verified": True, "auth_time": 1}

    monkeypatch.setattr(auth_service, "_claims", claims)
    async with AsyncSessionLocal() as db:
        return await auth_service.signup(db, "t" * 30, name, "", "hash")


async def test_a_sign_up_rings_the_approvers_once(team, monkeypatch):
    u = await _signup(monkeypatch)
    await _signup(monkeypatch)  # the same person clicking twice
    rows = await _rows("staff.signup")
    assert sorted(n.user_id for n in rows) == _in(team["a"], team["b"])
    assert "New Person" in rows[0].title and rows[0].link == f"/admin/approvals?signup={u.id}"
    async with AsyncSessionLocal() as db:
        await approvals.approve(db, await db.merge(team["a"]), u.id, [])
    assert await _rows("staff.signup", unread=True) == []


async def test_a_rejected_sign_up_clears_the_bells(team, monkeypatch):
    u = await _signup(monkeypatch)
    async with AsyncSessionLocal() as db:
        await approvals.reject(db, await db.merge(team["a"]), u.id, "unknown person")
    assert await _rows("staff.signup", unread=True) == []


def test_text_typed_by_a_stranger_is_marked_in_the_email():
    assert notification_service.typed_by_visitor("staff.signup") and notification_service.typed_by_visitor(
        "lead.new"
    )
    assert not notification_service.typed_by_visitor("leave.request")


async def test_a_problem_report_names_the_person_not_the_text(team):
    await _do(
        complaint_service.file_complaint,
        team["me"],
        "bug",
        "customer Mr Secret",
        "secret details",
        "/employee/tasks",
    )
    rows = await _rows("complaint.new")
    assert sorted(n.user_id for n in rows) == _in(team["a"], team["b"])
    assert (
        "me" in rows[0].title
        and "ecret" not in str([(n.title, n.body) for n in rows])
        and rows[0].link == "/admin/complaints"
    )


# ---------- Copies: Team activity ----------
async def test_a_task_for_someone_is_copied_to_the_other_admins(team):
    await _do(task_service.create, team["a"], "Send the sheet", "", None, team["me"].id)
    copies = await _rows("task.assigned", copies=True)
    assert [n.user_id for n in copies] == [team["b"].id]  # not the one who did it
    assert (
        "me" in copies[0].title
        and "Send the sheet" in copies[0].title
        and copies[0].email_status == "skipped"
    )
    assert [n.user_id for n in await _rows("ticket.assigned", copies=False)] == [team["me"].id]


async def test_an_admin_who_is_told_anyway_gets_no_copy(team):
    await _do(task_service.create, team["a"], "For b", "", None, team["b"].id)
    assert await _ids("ticket.assigned") == [team["b"].id]


async def test_a_lead_given_to_someone_is_copied(team):
    async with AsyncSessionLocal() as db:
        lead = Lead(
            source="internal",
            name="Buyer",
            consent=True,
            consent_at=datetime.now(timezone.utc),
            status="new",
            assigned_to=team["a"].id,
        )
        db.add(lead)
        await db.commit()
        lid = lead.id
    await _do(work.assign, team["a"], lid, team["me"].id)
    copies = await _rows("lead.assigned", copies=True)
    assert (
        [n.user_id for n in copies] == [team["b"].id]
        and "me" in copies[0].title
        and copies[0].link == "/admin/leads"
    )


async def test_chat_mentions_and_unlock_answers_are_never_copied(team):
    from app.services import monitoring_service

    async with AsyncSessionLocal() as db:
        await monitoring_service._tell_employee(
            db, {"decision": "approved", "employee_id": str(team["me"].id), "id": 5}
        )
        await db.commit()
    assert await _rows(copies=True) == []
    import inspect

    from app.services import chat_service

    assert "copy_to_admins" not in inspect.getsource(chat_service)


async def test_copies_can_be_switched_off(team, monkeypatch):
    monkeypatch.setenv("KJS__NOTIFICATIONS__ADMIN_GETS_ALL", "false")
    ini.reload_now()
    await _do(task_service.create, team["a"], "x", "", None, team["me"].id)
    assert await _rows(copies=True) == []


async def test_a_switched_off_admin_gets_no_copy(team):
    async with AsyncSessionLocal() as db:
        (await db.get(User, team["b"].id)).status = "disabled"
        await db.commit()
    await _do(task_service.create, team["a"], "x", "", None, team["me"].id)
    assert await _rows(copies=True) == []


async def test_a_long_title_is_cut_to_fit(team):
    async with AsyncSessionLocal() as db:
        (await db.get(User, team["me"].id)).name = "n" * 100
        await db.commit()
    await _do(task_service.create, team["a"], "t" * 190, "", None, team["me"].id)
    assert len((await _rows("task.assigned", copies=True))[0].title) == 200


# ---------- The bell keeps the two apart ----------
async def _fill(user, n, copy):
    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                Notification(
                    user_id=user.id,
                    kind="x",
                    title=f"{'copy' if copy else 'mine'} {i}",
                    team_copy=copy,
                    email_status="skipped",
                )
                for i in range(n)
            ]
        )
        await db.commit()


async def test_copies_never_push_out_what_needs_an_answer(client, team):
    await _fill(team["a"], 1, False)
    await _fill(team["a"], 60, True)
    await login(client, "a@kjsindia.com")
    b = (await client.get(BELL, params={"unread": 1})).json()
    assert (b["unread"], [n["title"] for n in b["items"]]) == (1, ["mine 0"])
    t = (await client.get(BELL, params={"unread": 1, "team": 1})).json()
    assert (
        t["unread"] == 60 and len(t["items"]) == 30 and all(n["title"].startswith("copy") for n in t["items"])
    )
    u = (await client.get("/api/v1/employee/updates")).json()
    assert (u["notifications"], u["notifications_team"]) == (1, 60)
    async with AsyncSessionLocal() as db:
        last = await db.scalar(select(Notification.id).where(Notification.title == "mine 0"))
    assert u["notification_last"] == last  # a copy never starts a pop-up


async def test_mark_all_read_touches_only_its_own_group(client, team):
    await _fill(team["a"], 2, False)
    await _fill(team["a"], 3, True)
    await login(client, "a@kjsindia.com")
    assert (await client.post(f"{BELL}/read", json={"team": True}, headers=HDR)).status_code == 204
    assert (await client.get(BELL, params={"team": 1})).json()["unread"] == 0
    assert (await client.get(BELL)).json()["unread"] == 2
    await client.post(f"{BELL}/read", json={}, headers=HDR)
    assert (await client.get(BELL)).json()["unread"] == 0


async def test_nobody_marks_someone_elses_as_read(client, team):
    await _fill(team["b"], 1, True)
    await login(client, "a@kjsindia.com")
    nid = (await _rows(copies=True))[0].id
    await client.post(f"{BELL}/read", json={"ids": [nid]}, headers=HDR)
    assert len(await _rows(copies=True, unread=True)) == 1


async def test_an_employee_has_no_team_number(client, team):
    await login(client, "me@kjsindia.com")
    assert (await client.get("/api/v1/employee/updates")).json()["notifications_team"] is None


async def test_someone_who_is_no_longer_admin_sees_no_copies(client, team):
    await _fill(team["b"], 3, True)
    async with AsyncSessionLocal() as db:
        (await db.get(User, team["b"].id)).role = "employee"
        await db.commit()
    await login(client, "b@kjsindia.com")
    assert (await client.get(BELL, params={"team": 1})).json() == {"unread": 0, "items": []}


# ---------- Old copies are deleted ----------
async def test_old_copies_are_deleted_other_notifications_stay(team):
    await _fill(team["a"], 2, True)
    await _fill(team["a"], 2, False)
    old = datetime.now(timezone.utc) - timedelta(days=31)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Notification).where(Notification.title.in_(["copy 0", "mine 0"])).values(created_at=old)
        )
        await db.commit()
        assert await notification_service.delete_old_copies(db) == {"deleted": 1}
    assert sorted(n.title for n in await _rows()) == ["copy 1", "mine 0", "mine 1"]


async def test_the_confirmation_time_reaches_the_portal(client, team):
    await login(client, "me@kjsindia.com")
    assert (await client.get("/api/v1/auth/me")).json()["limits"]["confirm_seconds"] == 5


async def test_board_copies_name_people_once_per_event(client, team):
    from tests.test_board_people import B, _create_as_plain_owner, _team

    ids = await _team()
    await _create_as_plain_owner(client, ids)
    made = await _rows("board.added", copies=True)
    assert (
        sorted(n.user_id for n in made) == _in(team["a"], team["b"]) and "owner" in made[0].title
    )  # one each, not one per person
    assert (
        "blend" in made[0].body and "pack" in made[0].body and made[0].link == "/admin/order-boards/ABC117-3"
    )
    assert await _rows("board.step_started", copies=True) == []  # step 1 starts with the board
    await login(client, "a@kjsindia.com")
    await client.post(f"{B}/people", json={"user_id": ids["extra"]}, headers=HDR)
    last = (await _rows("board.added", copies=True))[-1]
    assert (last.user_id, "extra was added" in last.title) == (team["b"].id, True)
    n = [x for x in await _rows("board.added", copies=True) if x.user_id == team["a"].id]
    assert len(n) == 1  # a did the second one


async def test_a_batch_is_copied(client, team):
    from app.services import assign_service
    from tests.test_assign import _boss, _import, _uid

    await _boss(client)
    await _import(client)
    await make_user("w@kjsindia.com")
    w = await _uid("w@kjsindia.com")
    await client.post(f"/api/v1/assign/staff/{w}/categories", json={"categories": ["coffee"]}, headers=HDR)
    await login(client, "w@kjsindia.com")
    await client.post("/api/v1/attendance/check-in", headers=HDR)
    async with AsyncSessionLocal() as db:
        await assign_service.run(db, None, datetime.now(timezone.utc))
    copies = await _rows("batch.assigned", copies=True)
    assert {team["a"].id, team["b"].id} <= {n.user_id for n in copies} and "w got a batch" in copies[0].title


# ---------- From the review ----------
async def test_an_old_account_waiting_again_rings_the_approvers(team):
    async with AsyncSessionLocal() as db:
        (await db.get(User, team["me"].id)).firebase_uid = None
        await db.commit()
        await auth_service._link_old_account(db, {"uid": "new-uid", "email": team["me"].email}, None)
    assert await _ids("staff.signup") == _in(team["a"], team["b"])


async def test_an_old_admin_account_is_not_a_request(team):
    async with AsyncSessionLocal() as db:
        (await db.get(User, team["b"].id)).firebase_uid = None
        await db.commit()
        await auth_service._link_old_account(db, {"uid": "new-uid", "email": team["b"].email}, None)
    assert await _rows("staff.signup") == []


async def test_mark_all_read_clears_a_long_team_list_but_not_what_came_meanwhile(client, team):
    await _fill(team["a"], 40, True)
    await _fill(team["a"], 1, False)
    await login(client, "a@kjsindia.com")
    newest = (await client.get(BELL, params={"unread": 1, "team": 1})).json()["items"][0]["id"]
    await _fill(team["a"], 1, True)  # comes while the list is open
    assert (
        await client.post(f"{BELL}/read", json={"team": True, "up_to": newest}, headers=HDR)
    ).status_code == 204
    assert (await client.get(BELL, params={"team": 1})).json()["unread"] == 1
    assert (await client.get(BELL)).json()["unread"] == 1


class _Mail:
    def __init__(self):
        self.sent = []

    def send_message(self, m):
        self.sent.append(m["To"])

    def quit(self): ...


@pytest.fixture
def mail(monkeypatch):
    box = _Mail()
    monkeypatch.setattr(notification_service, "_smtp_connect", lambda: box)
    monkeypatch.setattr(notification_service.settings, "SMTP_HOST", "mail.test")
    monkeypatch.setenv("KJS__ALERTS__CHANNELS", "in_app, email")
    ini.reload_now()
    return box


async def _send():
    async with AsyncSessionLocal() as db:
        return await notification_service.send_emails(db)


def _decide_while_connecting(monkeypatch, team, leave_id, then):
    """The rows are claimed already; the decision comes before the first email."""
    import asyncio

    loop = asyncio.get_running_loop()

    async def decide():
        async with AsyncSessionLocal() as db:
            await leave_service.decide_leave(db, await db.merge(team["a"]), leave_id, True)

    def connect():
        asyncio.run_coroutine_threadsafe(decide(), loop).result(20)
        return then()

    monkeypatch.setattr(notification_service, "_smtp_connect", connect)


async def test_a_request_decided_during_the_run_is_not_emailed(team, mail, monkeypatch):
    req = await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "x")
    _decide_while_connecting(monkeypatch, team, req["id"], lambda: mail)
    await _send()
    assert mail.sent == [] and {n.email_status for n in await _rows("leave.request")} == {"skipped"}


async def test_a_request_decided_while_the_mail_server_is_down_is_never_emailed(team, mail, monkeypatch):
    req = await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "x")

    def down():
        raise OSError("mail server down")

    _decide_while_connecting(monkeypatch, team, req["id"], down)
    await _send()  # claims them, then puts them back
    assert {n.email_status for n in await _rows("leave.request")} == {"skipped"}
    monkeypatch.setattr(notification_service, "_smtp_connect", lambda: mail)
    await _send()
    assert mail.sent == [team["me"].email]  # only the answer


async def test_reading_a_request_in_the_bell_does_not_cancel_its_email(client, team, mail):
    await _do(leave_service.request_leave, team["me"], "sick", MONDAY, MONDAY, "x")
    await login(client, "a@kjsindia.com")
    await client.post(f"{BELL}/read", json={}, headers=HDR)
    await _send()
    assert sorted(mail.sent) == sorted(team[k].email for k in ("a", "b", "boss"))  # nobody has decided it


async def test_other_emails_still_go_back_in_the_queue(team, mail, monkeypatch):
    await _do(task_service.create, team["a"], "x", "", None, team["me"].id)

    def down():
        raise OSError("mail server down")

    monkeypatch.setattr(notification_service, "_smtp_connect", down)
    await _send()
    assert [n.email_status for n in await _rows("ticket.assigned", copies=False)] == ["pending"]
    monkeypatch.setattr(notification_service, "_smtp_connect", lambda: mail)
    await _send()
    assert mail.sent == [team["me"].email]


async def test_an_id_that_is_too_big_is_refused(client, team):
    await login(client, "a@kjsindia.com")
    assert (
        await client.post(f"{BELL}/read", json={"team": True, "up_to": 3_000_000_000}, headers=HDR)
    ).status_code == 422


async def test_a_sign_up_from_before_firebase_rings_once_when_linked(team):
    async with AsyncSessionLocal() as db:
        u = await db.get(User, team["me"].id)
        u.firebase_uid, u.status = None, "pending"
        await db.commit()
        await auth_service._link_old_account(db, {"uid": "new-uid", "email": team["me"].email}, None)
    assert await _ids("staff.signup") == _in(team["a"], team["b"])


async def test_a_plan_edit_with_many_new_people_is_one_copy(client, team):
    from tests.test_board_people import B, _team
    from tests.test_board_plan import _board, keep, plan

    ids = await _team()
    blending, packing = await _board(client, ids)
    await login(client, "a@kjsindia.com")
    before = len(await _rows("board.added", copies=True))
    body = plan(
        [
            keep(blending, size=40),
            keep(packing, size=30),
            {"name": "Checking", "size": 30, "member_ids": [ids["extra"], ids["stranger"]]},
        ]
    )
    r = await client.put(f"{B}/plan", json=body, headers=HDR)
    assert r.status_code == 200, r.text
    new = (await _rows("board.added", copies=True))[before:]
    assert [n.user_id for n in new] == [team["b"].id] and "extra" in new[0].body and "stranger" in new[0].body
