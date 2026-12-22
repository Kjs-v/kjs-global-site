"""Admin plan step 3 (7 Dec): every approval request rings the people who may approve it, each of them once, and no one
else; its bell opens a page they may open. One contract over every kind that waits for a yes / no, so a new kind or a
changed rule is noticed here. (Laptop unlocks come from the monitoring server: tests/test_monitoring_pages.py.)

The page rules are the portal's (frontend/src/shells/portal/nav.ts, PAGES); they are written out here because a bell
that opens a page its reader can't open sends them to an empty frame."""

from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.file import StoredFile
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service, file_service, leave_service, notification_service
from app.services.attendance import regularization
from tests.conftest import HDR, login, make_user
from tests.helpers.admin_bell import MONDAY, _signup
from tests.helpers.board_people import _create_as_plain_owner, _team

# nav.ts PAGES (the admin pages a bell can open): path -> any one of these permissions opens it
PAGES = {
    "/admin/approvals": {"staff.approve", "attendance.manage", "files.approve", "leave.approve_hr"},
    "/employee/leave-approvals": {"leave.approve_hr"},  # opens for everyone: a manager needs no permission
    "/admin/team-attendance": {"attendance.manage"},
}


@pytest.fixture
async def people(client):
    """Who holds which approval permission, plus people who must never be rung."""
    return {
        "admin": await make_user("admin1@kjsindia.com", role="admin"),
        "hr": await make_user("hr@kjsindia.com", permissions=["staff.approve"]),
        "boss": await make_user("boss@kjsindia.com", permissions=["attendance.manage", "leave.approve_hr"]),
        "files": await make_user("files@kjsindia.com", permissions=["files.approve"]),
        "all3": await make_user(
            "all3@kjsindia.com",
            permissions=["staff.approve", "attendance.manage", "files.approve", "leave.approve_hr"],
        ),
        "me": await make_user("me@kjsindia.com", permissions=["leads.view"]),
        # Holds everything, but must not be rung: switched off, and a sign-up still waiting
        "off": await make_user(
            "off@kjsindia.com",
            status="disabled",
            permissions=["staff.approve", "attendance.manage", "files.approve", "leave.approve_hr"],
        ),
        "waiting": await make_user(
            "waiting@kjsindia.com",
            status="pending",
            permissions=["staff.approve", "attendance.manage", "files.approve", "leave.approve_hr"],
        ),
    }


async def _bells(kind):
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(
                select(Notification).where(Notification.kind == kind, Notification.team_copy.is_(False))
            )
        ).all()


async def _do(fn, user, *args):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(user), *args)


async def _file_of(user) -> int:
    async with AsyncSessionLocal() as db:
        f = StoredFile(
            key=f"t/{user.id}/x.pdf",
            name="x.pdf",
            content_type="application/pdf",
            size=1,
            sha256="0" * 64,
            owner_type="user",
            owner_id=str(user.id),
            uploaded_by=user.id,
        )
        db.add(f)
        await db.commit()
        return f.id


def _check(bells, expected, permission):
    """Each expected person exactly once, nobody else; the bell opens a page that permission opens."""
    got = [b.user_id for b in bells]
    assert sorted(got) == sorted(u.id for u in expected), "wrong people, or someone rung twice"
    for b in bells:
        page = urlsplit(b.link).path
        assert page in PAGES, f"{b.kind} opens {page}: no page rule"
        assert permission in PAGES[page], f"{b.kind} opens {page}, which {permission} doesn't open"


async def test_a_sign_up_rings_every_sign_up_approver_once(people, monkeypatch):
    await _signup(monkeypatch, email="new@x.test")
    p = people
    _check(await _bells("staff.signup"), [p["admin"], p["hr"], p["all3"]], "staff.approve")


async def test_a_missed_punch_rings_every_attendance_approver_once(people):
    p = people
    await _do(
        regularization.request_regularization,
        p["me"],
        attendance_service.today_local() - timedelta(days=1),
        "09:30",
        None,
        "x",
    )
    _check(await _bells("attendance.request"), [p["admin"], p["boss"], p["all3"]], "attendance.manage")


async def test_a_leave_without_a_manager_rings_every_hr_approver_once(people):
    p = people
    await _do(leave_service.request_leave, p["me"], "sick", MONDAY, MONDAY, "x")
    _check(await _bells("leave.request"), [p["admin"], p["boss"], p["all3"]], "leave.approve_hr")


async def test_a_file_delete_rings_every_file_approver_once(people):
    p = people
    fid = await _file_of(p["me"])
    await _do(file_service.request_delete, p["me"], fid, "wrong file")
    _check(await _bells("file.delete_request"), [p["admin"], p["files"], p["all3"]], "files.approve")


async def test_an_approver_asking_for_themselves_is_not_rung(people):
    """The one who asks is never told about their own request, even when they could approve it; every OTHER approver
    still is (the request isn't lost)."""
    p = people
    await _do(leave_service.request_leave, p["all3"], "sick", MONDAY, MONDAY, "x")
    await _do(
        regularization.request_regularization,
        p["boss"],
        attendance_service.today_local() - timedelta(days=1),
        "09:30",
        None,
        "x",
    )
    fid = await _file_of(p["files"])
    await _do(file_service.request_delete, p["files"], fid, "mine")
    _check(await _bells("leave.request"), [p["admin"], p["boss"]], "leave.approve_hr")
    _check(await _bells("attendance.request"), [p["admin"], p["all3"]], "attendance.manage")
    _check(await _bells("file.delete_request"), [p["admin"], p["all3"]], "files.approve")


async def test_attendance_switched_off_rings_nobody_for_leaves_or_punches(people, monkeypatch):
    for area in (
        "ATTENDANCE",
        "BREAKS",
        "MEETINGS",
        "MONITORING",
        "BATCHES",
        "PEOPLE",
        "LEAVE",
    ):  # the others need attendance
        monkeypatch.setenv(f"KJS__MODULES__{area}", "off")
    ini.reload_now()
    p = people
    await _do(leave_service.request_leave, p["me"], "sick", MONDAY, MONDAY, "x")
    await _do(
        regularization.request_regularization,
        p["me"],
        attendance_service.today_local() - timedelta(days=1),
        "09:30",
        None,
        "x",
    )
    assert await _bells("leave.request") == []
    assert await _bells("attendance.request") == []


async def test_long_and_odd_names_still_ring_once_with_one_line_titles(people, monkeypatch):
    name = ("Ana\tMaría  O'Brien-Ñúñez 😀 " + "x" * 100)[
        :100
    ]  # the longest the sign-up form takes (schemas/auth.py)
    await _signup(monkeypatch, email="odd@x.test", name=name)
    bells = await _bells("staff.signup")
    assert len(bells) == 3 and len({b.user_id for b in bells}) == 3
    assert all("\t" not in b.title and "\n" not in b.title for b in bells)
    assert bells[0].title == "New sign-up waiting: " + " ".join(name.split())


async def test_a_title_is_one_line_of_200_characters_at_most(people):
    """notify() itself: line breaks and tabs become spaces, and a title is cut at 200 (it becomes an email subject)."""
    async with AsyncSessionLocal() as db:
        notification_service.notify(db, [people["hr"].id], "test.kind", "a\nb\tc  " + "😀" * 300)
        await db.commit()
    (b,) = await _bells("test.kind")
    assert b.title.startswith("a b c 😀") and len(b.title) == 200


async def test_a_board_file_delete_rings_its_owner_only_while_they_can_act(client, monkeypatch):
    """An order board's owner may approve deletes of its files and is told about them, but not once their account
    is switched off or order boards are hidden from them: then only files.approve holders are rung, and the owner
    can't decide either."""
    ids = await _team()
    await _create_as_plain_owner(client, ids)

    async def ask(name):
        await login(client, "pack@kjsindia.com")
        fid = (
            await client.post(
                "/api/v1/files",
                data={"owner_type": "board", "owner_id": "ABC117-3"},
                files={"file": (name, b"%PDF-1.4 %%EOF", "application/pdf")},
                headers=HDR,
            )
        ).json()["id"]
        r = await client.post(
            f"/api/v1/files/{fid}/delete-request", json={"reason": "wrong version"}, headers=HDR
        )
        assert r.status_code == 200, r.text

    async def owner_bells():
        async with AsyncSessionLocal() as db:
            return (
                await db.scalars(
                    select(Notification).where(
                        Notification.kind == "file.delete_request", Notification.user_id == ids["owner"]
                    )
                )
            ).all()

    async def owner_may_decide():
        async with AsyncSessionLocal() as db:
            return await file_service.can_decide(db, await db.get(User, ids["owner"]), "board", "ABC117-3")

    await ask("one.pdf")
    bells = await owner_bells()
    assert len(bells) == 1 and bells[0].link.startswith(
        "/employee/order-boards/ABC117-3?file="
    )  # active owner: once
    assert await owner_may_decide()

    async with AsyncSessionLocal() as db:  # the owner's account is switched off
        (await db.get(User, ids["owner"])).status = "disabled"
        await db.commit()
    await ask("two.pdf")
    assert len(await owner_bells()) == 1  # still only the first bell
    assert not await owner_may_decide()

    async with AsyncSessionLocal() as db:  # active again, but order boards are for admins only
        (await db.get(User, ids["owner"])).status = "active"
        await db.commit()
    monkeypatch.setenv("KJS__MODULES__ORDER_BOARDS", "admin")
    ini.reload_now()
    async with AsyncSessionLocal() as db:
        assert (await file_service._owner_approvers(db, "board", "ABC117-3"))[0] == set()
    assert not await owner_may_decide()


async def test_deciding_a_file_delete_clears_its_bells_but_not_another_files(people):
    """Like sign-ups, leaves and punches: once decided, its bells are read for everyone and unsent emails are not sent;
    another file's request still waits."""
    p = people
    one, two = await _file_of(p["me"]), None
    async with AsyncSessionLocal() as db:
        f = StoredFile(
            key="t/two.pdf",
            name="two.pdf",
            content_type="application/pdf",
            size=1,
            sha256="1" * 64,
            owner_type="user",
            owner_id=str(p["me"].id),
            uploaded_by=p["me"].id,
        )
        db.add(f)
        await db.commit()
        two = f.id
    await _do(file_service.request_delete, p["me"], one, "wrong file")
    await _do(file_service.request_delete, p["me"], two, "wrong file")
    await _do(file_service.decide_delete, p["files"], one, False)
    bells = await _bells("file.delete_request")
    waiting = {b.link for b in bells if b.read_at is None}
    assert waiting == {f"/admin/approvals?file={two}"}
    assert all(b.email_status != "pending" for b in bells if b.link.endswith(f"file={one}"))
    assert all(b.email_status == "pending" for b in bells if b.link.endswith(f"file={two}"))


async def test_a_board_file_delete_skips_approvers_who_cant_see_order_boards(client, monkeypatch):
    """files.approve holders are rung only for files of an area open to them; admins still are."""
    ids = await _team()
    await _create_as_plain_owner(client, ids)
    admin = await make_user("boss-admin@kjsindia.com", role="admin")
    files = await make_user("files2@kjsindia.com", permissions=["files.approve"])
    monkeypatch.setenv("KJS__MODULES__ORDER_BOARDS", "admin")
    ini.reload_now()
    async with AsyncSessionLocal() as db:
        f = StoredFile(
            key="b/x.pdf",
            name="x.pdf",
            content_type="application/pdf",
            size=1,
            sha256="2" * 64,
            owner_type="board",
            owner_id="ABC117-3",
            uploaded_by=admin.id,
        )
        db.add(f)
        await db.commit()
        fid = f.id
    await _do(file_service.request_delete, admin, fid, "wrong version")
    rung = {b.user_id for b in await _bells("file.delete_request")}
    assert files.id not in rung  # board files are hidden from them: no bell
    assert ids["owner"] not in rung  # nor the owner (order boards hidden from them too)
