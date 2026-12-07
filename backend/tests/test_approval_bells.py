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
from app.services import attendance_service, auth_service, file_service, leave_service
from tests.conftest import make_user
from tests.test_admin_bell import MONDAY, _signup

# nav.ts PAGES (the admin pages a bell can open): path -> any one of these permissions opens it
PAGES = {
    "/admin/approvals": {"staff.approve", "attendance.manage", "files.approve"},
    "/admin/team-attendance": {"attendance.manage"},
}


async def _user(email, status="active", **fields):
    await make_user(email, **{k: v for k, v in fields.items() if k in ("role", "permissions")})
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        u.status = status
        await db.commit()
        await db.refresh(u)
        return u


@pytest.fixture
async def people(client):
    """Who holds which approval permission, plus people who must never be rung."""
    return {
        "admin": await _user("admin1@kjsindia.com", role="admin"),
        "hr": await _user("hr@kjsindia.com", permissions=["staff.approve"]),
        "boss": await _user("boss@kjsindia.com", permissions=["attendance.manage"]),
        "files": await _user("files@kjsindia.com", permissions=["files.approve"]),
        "all3": await _user("all3@kjsindia.com", permissions=["staff.approve", "attendance.manage", "files.approve"]),
        "me": await _user("me@kjsindia.com", permissions=["leads.view"]),
        # Holds everything, but must not be rung: switched off, and a sign-up still waiting
        "off": await _user("off@kjsindia.com", status="disabled", permissions=["staff.approve", "attendance.manage", "files.approve"]),
        "waiting": await _user("waiting@kjsindia.com", status="pending", permissions=["staff.approve", "attendance.manage", "files.approve"]),
    }


async def _bells(kind):
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(Notification).where(Notification.kind == kind, Notification.team_copy.is_(False)))).all()


async def _do(fn, user, *args):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(user), *args)


async def _file_of(user) -> int:
    async with AsyncSessionLocal() as db:
        f = StoredFile(key=f"t/{user.id}/x.pdf", name="x.pdf", content_type="application/pdf", size=1, sha256="0" * 64,
                       owner_type="user", owner_id=str(user.id), uploaded_by=user.id)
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
    await _do(attendance_service.request_regularization, p["me"], attendance_service.today_local() - timedelta(days=1), "09:30", None, "x")
    _check(await _bells("attendance.request"), [p["admin"], p["boss"], p["all3"]], "attendance.manage")


async def test_a_leave_rings_every_attendance_approver_once(people):
    p = people
    await _do(leave_service.request_leave, p["me"], "sick", MONDAY, MONDAY, "x")
    _check(await _bells("leave.request"), [p["admin"], p["boss"], p["all3"]], "attendance.manage")


async def test_a_file_delete_rings_every_file_approver_once(people):
    p = people
    fid = await _file_of(p["me"])
    await _do(file_service.request_delete, p["me"], fid, "wrong file")
    _check(await _bells("file.delete_request"), [p["admin"], p["files"], p["all3"]], "files.approve")


async def test_an_approver_asking_for_themselves_is_not_rung(people):
    """The one who asks is never told about their own request, even when they could approve it."""
    p = people
    await _do(leave_service.request_leave, p["all3"], "sick", MONDAY, MONDAY, "x")
    await _do(attendance_service.request_regularization, p["boss"], attendance_service.today_local() - timedelta(days=1), "09:30", None, "x")
    fid = await _file_of(p["files"])
    await _do(file_service.request_delete, p["files"], fid, "mine")
    assert p["all3"].id not in [b.user_id for b in await _bells("leave.request")]
    assert p["boss"].id not in [b.user_id for b in await _bells("attendance.request")]
    assert p["files"].id not in [b.user_id for b in await _bells("file.delete_request")]


async def test_attendance_switched_off_rings_nobody_for_leaves_or_punches(people, monkeypatch):
    for area in ("ATTENDANCE", "BREAKS", "MONITORING", "BATCHES", "PEOPLE"):  # the others need attendance
        monkeypatch.setenv(f"KJS__MODULES__{area}", "off")
    ini.reload_now()
    p = people
    await _do(leave_service.request_leave, p["me"], "sick", MONDAY, MONDAY, "x")
    await _do(attendance_service.request_regularization, p["me"], attendance_service.today_local() - timedelta(days=1), "09:30", None, "x")
    assert await _bells("leave.request") == []
    assert await _bells("attendance.request") == []


async def test_long_and_odd_names_still_ring_once_with_one_line_titles(people, monkeypatch):
    name = ("Ana\tMaría  O'Brien-Ñúñez 😀 " + "x" * 100)[:100]  # the longest the sign-up form takes (schemas/auth.py)
    await _signup(monkeypatch, email="odd@x.test", name=name)
    bells = await _bells("staff.signup")
    assert len(bells) == 3 and len({b.user_id for b in bells}) == 3
    assert all("\t" not in b.title and "\n" not in b.title and len(b.title) <= 200 for b in bells)
