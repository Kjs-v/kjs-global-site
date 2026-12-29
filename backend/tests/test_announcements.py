"""Announcements to all staff: who may send, who gets it, never twice, reading and acknowledging, and who sees results."""

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.permissions import ADMIN_BASE, PERMISSIONS, protected
from app.models.announcement import Announcement
from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.user import User
from app.services import announcement_service as svc
from app.services import role_service
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_foundation import person

A = "/api/v1/announcements"
BODY = {
    "title": "Office closed on Friday",
    "body": "The office is closed.\nPlease finish your tickets.",
    "kind": "read",
    "email": True,
    "send_key": "key-0000000000000001",
}
SUPER = "tech@kjsindia.com"


async def _super(client):
    await person(SUPER, "Super admin")
    await login(client, SUPER)


async def _send(client, **change):
    return await client.post(A, json=BODY | change, headers=HDR)


async def _notices() -> list[Notification]:
    async with AsyncSessionLocal() as db:
        q = select(Notification).where(Notification.kind == svc.NOTICE).order_by(Notification.user_id)
        return list((await db.scalars(q)).all())


async def _count(model) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model))


# ---------- Who may send ----------
async def test_only_the_super_admin_at_first(client):
    assert (await client.get(A)).status_code == 401
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        assert (await client.get(A)).status_code == 403, who
        assert (await _send(client)).status_code == 403, who
        assert (await client.get(f"{A}/1/people")).status_code == 403, who
    assert await _count(Announcement) == 0
    assert svc.SEND in PERMISSIONS and svc.SEND not in ADMIN_BASE and svc.SEND in protected()


async def test_the_super_admin_gives_it_to_others_and_an_admin_can_not():
    await person(SUPER, "Super admin")
    await person("admin@kjsindia.com", "Admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == SUPER))
        adm = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        role_service.check_can_give(sup, [svc.SEND], extras=True)  # allowed
        with pytest.raises(AppError):
            role_service.check_can_give(adm, [svc.SEND], extras=True)


async def test_someone_given_the_permission_can_send(client):
    await make_user("ravi@kjsindia.com")
    await signed_in(client, "hr@kjsindia.com", permissions=[svc.SEND])
    r = await _send(client)
    assert r.status_code == 200, r.text
    assert (r.json()["people"], r.json()["sender"]) == (1, "hr")


# ---------- Who gets it ----------
async def test_every_active_person_gets_one_bell_and_email_but_not_the_sender(client):
    ravi = await make_user("ravi@kjsindia.com")
    asha = await make_user("asha@kjsindia.com")
    await make_user("left@kjsindia.com", status="disabled")
    await make_user("new@kjsindia.com", status="pending")
    await _super(client)
    assert (await client.get(A)).json()["people"] == 2
    out = (await _send(client, title="  Office   closed ")).json()
    assert (out["title"], out["people"], out["read"], out["acked"]) == ("Office closed", 2, 0, 0)
    rows = await _notices()
    assert [n.user_id for n in rows] == [ravi.id, asha.id]
    n = rows[0]
    assert (n.title, n.link, n.email_status) == (
        "Announcement: Office closed",
        f"/employee/announcements/{out['id']}",
        "pending",
    )
    assert "Please finish" not in n.body  # the message itself is only in the portal
    async with AsyncSessionLocal() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "announcement.sent"))
    assert log.after == {"title": "Office closed", "kind": "read", "email": True, "people": 2}


async def test_without_email_only_the_bell(client):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    assert (await _send(client, email=False)).status_code == 200
    assert [n.email_status for n in await _notices()] == ["skipped"]


async def test_someone_who_joins_later_does_not_see_it(client):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    out = (await _send(client)).json()
    await signed_in(client, "new@kjsindia.com")
    assert (await client.get(f"{A}/{out['id']}")).status_code == 404
    assert (await client.post(f"{A}/{out['id']}/read", headers=HDR)).status_code == 404


async def test_the_switch(client, monkeypatch):
    await make_user("ravi@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    await _super(client)
    monkeypatch.setenv("KJS__MODULES__ANNOUNCEMENTS", "admin")
    ini.reload_now()
    assert (await client.get(A)).json()["people"] == 1  # admins only: nobody gets one they can't open
    monkeypatch.setenv("KJS__MODULES__ANNOUNCEMENTS", "off")
    ini.reload_now()
    r = await _send(client)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- Never twice ----------
async def test_the_same_message_sent_again_goes_out_once(client):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    first, second = await asyncio.gather(_send(client), _send(client))
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    r = await _send(
        client, body="Changed text"
    )  # the first one did go out: say so, don't drop the change quietly
    assert r.status_code == 409 and r.json()["code"] == "already_sent"
    assert await _count(Announcement) == 1 and len(await _notices()) == 1


async def test_the_daily_limit(client, monkeypatch):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    monkeypatch.setenv("KJS__ANNOUNCEMENTS__DAILY_MAX", "1")
    ini.reload_now()
    assert (await _send(client)).status_code == 200
    r = await _send(client, send_key="key-0000000000000002")
    assert r.status_code == 409 and r.json()["code"] == "daily_limit"
    assert (await _send(client)).status_code == 200  # a retry of the first one is not a new one


async def test_nobody_to_send_to(client):
    await _super(client)
    assert (await _send(client)).json()["code"] == "nobody"


@pytest.mark.parametrize(
    "bad",
    [
        {"title": " \n "}, {"title": "x" * 121}, {"title": "x" * 1001}, {"title": None},
        {"body": "  "}, {"body": "x" * 4001}, {"kind": "yes_no"}, {"email": "yes"},
        {"send_key": "short"}, {"send_key": "x" * 65}, {"send_key": "has spaces in it 123"}, {"extra": 1},
    ],
)  # fmt: skip
async def test_odd_values_are_refused(client, bad):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    assert (await _send(client, **bad)).status_code == 422, bad
    assert await _count(Announcement) == 0


# ---------- Reading and acknowledging ----------
async def test_opening_it_counts_once_and_clears_the_bell(client):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    one = f"{A}/{(await _send(client)).json()['id']}"
    await login(client, "ravi@kjsindia.com")
    got = (await client.get(one)).json()
    assert (got["body"], got["sender"], got["for_me"], got["read_at"]) == (BODY["body"], "tech", True, None)
    first = (await client.post(f"{one}/read", headers=HDR)).json()["read_at"]
    assert first and (await client.post(f"{one}/read", headers=HDR)).json()["read_at"] == first
    assert [n.read_at is not None for n in await _notices()] == [True]
    r = await client.post(f"{one}/ack", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "no_ack"


async def test_acknowledging_and_the_results(client):
    await make_user("ravi@kjsindia.com")
    await make_user("asha@kjsindia.com")
    await make_user("bina@kjsindia.com")
    await _super(client)
    one = f"{A}/{(await _send(client, kind='ack')).json()['id']}"
    await login(client, "asha@kjsindia.com")
    first = (await client.post(f"{one}/ack", headers=HDR)).json()
    assert first["acked_at"] and first["read_at"]
    assert (await client.post(f"{one}/ack", headers=HDR)).json()["acked_at"] == first["acked_at"]
    await login(client, "bina@kjsindia.com")
    await client.post(f"{one}/read", headers=HDR)
    await login(client, SUPER)
    item = (await client.get(A)).json()["items"][0]
    assert (item["people"], item["read"], item["acked"]) == (3, 2, 1)
    rows = (await client.get(f"{one}/people")).json()
    assert [(p["name"], bool(p["read_at"]), bool(p["acked_at"])) for p in rows] == [
        ("bina", True, False),  # the ones still missing come first
        ("ravi", False, False),
        ("asha", True, True),
    ]


async def test_the_sender_can_look_but_is_not_counted(client):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    one = f"{A}/{(await _send(client)).json()['id']}"
    assert (await client.get(one)).json()["for_me"] is False
    assert (await client.post(f"{one}/read", headers=HDR)).status_code == 404


async def test_a_sender_sees_only_their_own_results_the_super_admin_all(client):
    await make_user("other@kjsindia.com", permissions=[svc.SEND])
    await signed_in(client, "hr@kjsindia.com", permissions=[svc.SEND])
    one = f"{A}/{(await _send(client)).json()['id']}"
    await login(client, "other@kjsindia.com")
    assert (await client.get(A)).json()["items"] == []
    assert (await client.get(f"{one}/people")).status_code == 404
    await _super(client)
    assert len((await client.get(A)).json()["items"]) == 1
    assert (await client.get(f"{one}/people")).status_code == 200


async def test_older_ones_come_page_by_page(client, monkeypatch):
    await make_user("ravi@kjsindia.com")
    await _super(client)
    monkeypatch.setenv("KJS__ANNOUNCEMENTS__PAGE_SIZE", "5")
    ini.reload_now()
    ids = [(await _send(client, send_key=f"key-000000000000000{i}")).json()["id"] for i in range(6)]
    page = (await client.get(A)).json()
    assert [i["id"] for i in page["items"]] == ids[:0:-1] and page["more"] is True
    rest = (await client.get(f"{A}?before={ids[1]}")).json()
    assert [i["id"] for i in rest["items"]] == ids[:1] and rest["more"] is False
