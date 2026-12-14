"""Tickets, step 4: comments with @mentions, the ticket's files (delete needs the manager), bells and emails."""

from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.file import StoredFile
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.models.user import User
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.tickets_list import T, raise_, uid

PNG = ("screen.png", b"\x89PNG\r\n\x1a\n..IEND\xaeB`\x82", "image/png")


async def bells(email: str) -> list[Notification]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Notification)
                    .where(Notification.user_id == await uid(email))
                    .order_by(Notification.id)
                )
            ).all()
        )


async def comment(client, tid, body="Looked at it, the roller is worn", mentions=()):
    return await client.post(
        f"{T}/{tid}/comments", json={"body": body, "mention_ids": list(mentions)}, headers=HDR
    )


# ---------- Comments ----------


async def test_comment_mention_and_who_is_told(client):
    for e in ("raiser@kjsindia.com", "on@kjsindia.com", "tagged@kjsindia.com", "other@kjsindia.com"):
        await make_user(e)
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client, assignee_ids=[await uid("on@kjsindia.com")])
    await login(client, "other@kjsindia.com")
    r = await comment(client, t["id"], mentions=[await uid("tagged@kjsindia.com")])
    assert r.status_code == 201, r.text
    assert r.json()["author"]["id"] == await uid("other@kjsindia.com") and r.json()["edited"] is False
    assert [b.kind for b in await bells("tagged@kjsindia.com")] == ["ticket.mention"]
    assert [b.kind for b in await bells("raiser@kjsindia.com")] == ["ticket.comment"]
    on = await bells("on@kjsindia.com")
    assert [b.kind for b in on] == ["ticket.assigned", "ticket.comment"]
    assert (
        on[-1].link == f"/employee/tasks?ticket={t['id']}" and on[-1].email_status == "pending"
    )  # email copy too
    assert await bells("other@kjsindia.com") == []  # never told about your own comment
    got = (await client.get(f"{T}/{t['id']}")).json()
    assert got["first_response_at"] is not None  # someone else's comment is a response


async def test_comment_needs_no_reason_but_has_limits(client):
    await make_user("e@kjsindia.com")
    await make_user("gone@kjsindia.com", status="disabled")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await comment(client, t["id"], body="   ")).status_code == 422
    assert (await comment(client, t["id"], body="x" * 5001)).status_code == 422
    r = await comment(client, t["id"], mentions=[await uid("gone@kjsindia.com")])
    assert r.status_code == 201  # a disabled person in the mention is simply not told
    assert await bells("gone@kjsindia.com") == []
    assert (await comment(client, t["id"], body="ok\x00 fine")).json()["body"] == "ok fine"
    assert (await comment(client, 999999)).status_code == 404
    assert (await client.get(f"{T}/{t['id']}")).json()[
        "first_response_at"
    ] is None  # the raiser's own comment


async def test_only_the_author_edits_or_removes_a_comment(client):
    await make_user("e@kjsindia.com")
    await make_user("f@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    c = (await comment(client, t["id"])).json()
    url = f"{T}/{t['id']}/comments/{c['id']}"
    await login(client, "f@kjsindia.com")
    assert (await client.patch(url, json={"body": "hacked"}, headers=HDR)).status_code == 403
    assert (await client.delete(url, headers=HDR)).status_code == 403
    await login(client, "e@kjsindia.com")
    r = await client.patch(url, json={"body": "Roller replaced, works now"}, headers=HDR)
    assert r.json()["edited"] is True
    assert (await client.delete(url, headers=HDR)).status_code == 204
    assert (await client.get(f"{T}/{t['id']}/comments")).json() == []
    assert (await client.patch(url, json={"body": "again"}, headers=HDR)).status_code == 404
    # a comment id of another ticket is not found through this one
    t2 = await raise_(client)
    c2 = (await comment(client, t2["id"])).json()
    assert (await client.delete(f"{T}/{t['id']}/comments/{c2['id']}", headers=HDR)).status_code == 404


# ---------- Notifications on changes ----------


async def test_assigning_and_status_changes_tell_the_right_people(client):
    for e in ("raiser@kjsindia.com", "a@kjsindia.com", "b@kjsindia.com"):
        await make_user(e)
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client)
    await login(client, "a@kjsindia.com")
    await client.post(f"{T}/{t['id']}/take", json={"reason": "mine"}, headers=HDR)
    assert [b.kind for b in await bells("raiser@kjsindia.com")] == ["ticket.updated"]
    await client.patch(
        f"{T}/{t['id']}",
        json={"reason": "needs b", "add_assignees": [await uid("b@kjsindia.com")], "status": "In progress"},
        headers=HDR,
    )
    assert [b.kind for b in await bells("b@kjsindia.com")] == ["ticket.assigned"]  # not also "moved"
    assert [b.kind for b in await bells("raiser@kjsindia.com")][-1] == "ticket.updated"
    assert await bells("a@kjsindia.com") == []  # the one who did it
    await client.patch(f"{T}/{t['id']}", json={"reason": "less urgent", "severity": "Low"}, headers=HDR)
    assert len(await bells("raiser@kjsindia.com")) == 2  # severity alone: no bell


# ---------- Files ----------


async def upload(client, tid):
    return await client.post(
        "/api/v1/files", data={"owner_type": "ticket", "owner_id": str(tid)}, files={"file": PNG}, headers=HDR
    )


async def test_anyone_adds_and_sees_files_and_a_manager_decides_deletes(client):
    for e in ("boss@kjsindia.com", "raiser@kjsindia.com", "other@kjsindia.com"):
        await make_user(e)
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("raiser@kjsindia.com"))).reporting_to = await uid("boss@kjsindia.com")
        await db.commit()
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client)
    await login(client, "other@kjsindia.com")
    r = await upload(client, t["id"])
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert (
        len((await client.get("/api/v1/files", params={"owner_type": "ticket", "owner_id": t["id"]})).json())
        == 1
    )
    assert (await client.get(f"{T}/{t['id']}")).json()["can_decide_files"] is False
    assert (
        await client.post(f"/api/v1/files/{fid}/delete-decision", json={"approve": True}, headers=HDR)
    ).status_code == 403
    r = await client.post(f"/api/v1/files/{fid}/delete-request", json={"reason": "wrong photo"}, headers=HDR)
    assert r.status_code == 200, r.text
    assert [b.kind for b in await bells("boss@kjsindia.com")] == ["file.delete_request"]
    await login(client, "boss@kjsindia.com")
    assert (await client.get(f"{T}/{t['id']}")).json()["can_decide_files"] is True
    r = await client.post(f"/api/v1/files/{fid}/delete-decision", json={"approve": True}, headers=HDR)
    assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as db:
        assert (await db.get(StoredFile, fid)).deleted_at is not None


async def test_files_of_a_deleted_or_missing_ticket_and_area_off(client, monkeypatch):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    fid = (await upload(client, t["id"])).json()["id"]
    assert (await upload(client, 999999)).status_code == 403
    assert (
        await client.post(
            "/api/v1/files", data={"owner_type": "ticket", "owner_id": "x1"}, files={"file": PNG}, headers=HDR
        )
    ).status_code == 403
    async with AsyncSessionLocal() as db:
        from datetime import datetime, timezone

        (await db.get(Ticket, t["id"])).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await client.get(f"/api/v1/files/{fid}/download")).status_code == 404
    assert (await upload(client, t["id"])).status_code == 403
    monkeypatch.setenv("KJS__MODULES__TICKETS", "off")
    ini.reload_now()
    r = await client.get("/api/v1/files", params={"owner_type": "ticket", "owner_id": t["id"]})
    assert r.status_code == 404


async def test_logged_out(client):
    assert (await client.get(f"{T}/1/comments")).status_code == 401
    assert (await client.post(f"{T}/1/comments", json={"body": "x"}, headers=HDR)).status_code in (401, 403)


async def test_disabled_people_are_never_told_and_the_raiser_gets_one_bell(client, monkeypatch):
    for e in ("raiser@kjsindia.com", "a@kjsindia.com", "left@kjsindia.com"):
        await make_user(e)
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client, assignee_ids=[await uid("left@kjsindia.com")])
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("left@kjsindia.com"))).status = "disabled"
        await db.commit()
    await login(client, "a@kjsindia.com")
    await comment(client, t["id"])
    await client.patch(
        f"{T}/{t['id']}",
        json={"reason": "you too", "status": "Open", "add_assignees": [await uid("raiser@kjsindia.com")]},
        headers=HDR,
    )
    assert len(await bells("left@kjsindia.com")) == 1  # only the "assigned" from before they left
    assert [b.kind for b in await bells("raiser@kjsindia.com")] == ["ticket.comment", "ticket.assigned"]


async def test_the_newest_comments_show_when_there_are_too_many(client, monkeypatch):
    await signed_in(client, "e@kjsindia.com")
    t = await raise_(client)
    monkeypatch.setenv("KJS__TICKETS__COMMENTS_MAX", "50")
    ini.reload_now()
    for i in range(52):
        await comment(client, t["id"], body=f"note {i}")
    got = (await client.get(f"{T}/{t['id']}/comments")).json()
    assert len(got) == 50 and got[0]["body"] == "note 2" and got[-1]["body"] == "note 51"


async def test_no_bell_for_people_who_cannot_open_tickets(client, monkeypatch):
    await make_user("emp@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    monkeypatch.setenv("KJS__MODULES__TICKETS", "admin")
    ini.reload_now()
    await login(client, "boss@kjsindia.com")
    t = await raise_(client, assignee_ids=[await uid("emp@kjsindia.com")])
    assert await bells("emp@kjsindia.com") == []  # assigned, but the area is admins-only for now
    assert t["assignees"][0]["id"] == await uid("emp@kjsindia.com")


async def test_ticket_counts_its_comments_for_the_tab_badge(client):
    await signed_in(client, "count@kjsindia.com")
    t = await raise_(client)
    assert (await client.get(f"{T}/{t['id']}")).json()["comment_count"] == 0
    await comment(client, t["id"])
    c = (await comment(client, t["id"], body="Second look")).json()
    assert (await client.get(f"{T}/{t['id']}")).json()["comment_count"] == 2
    # a removed comment is not counted; another ticket's comments are not counted
    assert (await client.delete(f"{T}/{t['id']}/comments/{c['id']}", headers=HDR)).status_code == 204
    t2 = await raise_(client)
    await comment(client, t2["id"])
    assert (await client.get(f"{T}/{t['id']}")).json()["comment_count"] == 1
