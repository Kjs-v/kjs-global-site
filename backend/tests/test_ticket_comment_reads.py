"""Tickets: the Comments tab badge counts only new comments from other people, and clears once the tab is opened.
The tab sends the newest comment id it showed (upto): only those count as seen."""

import importlib.util
from pathlib import Path

from sqlalchemy import delete, text

from app.core.database import AsyncSessionLocal
from app.models.ticket import TicketCommentRead
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import T, raise_

BIG = 2**31 - 1


async def comment(client, tid, body="Looked at it, the roller is worn"):
    r = await client.post(f"{T}/{tid}/comments", json={"body": body, "mention_ids": []}, headers=HDR)
    assert r.status_code == 201, r.text
    return r.json()


async def badge(client, tid) -> int:
    return (await client.get(f"{T}/{tid}")).json()["unread_comments"]


async def seen(client, tid, upto):
    return await client.post(f"{T}/{tid}/comments/seen", json={"upto": upto}, headers=HDR)


async def two_people(client):
    await make_user("me@kjsindia.com")
    await make_user("you@kjsindia.com")
    await login(client, "me@kjsindia.com")
    return await raise_(client)


async def test_badge_clears_when_the_tab_is_opened_and_comes_back_for_a_new_comment(client):
    t = await two_people(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    c = await comment(client, t["id"], body="Second look")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 2
    assert (await seen(client, t["id"], c["id"])).json() == {"unread_comments": 0}
    assert await badge(client, t["id"]) == 0
    assert (await seen(client, t["id"], c["id"])).json() == {"unread_comments": 0}  # again: still 0
    assert await badge(client, t["id"]) == 0
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"], body="One more thing")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # only the new one


async def test_only_what_the_tab_showed_is_seen(client):
    t = await two_people(client)
    await login(client, "you@kjsindia.com")
    first = await comment(client, t["id"])
    await comment(client, t["id"], body="Came in after the tab loaded")
    await login(client, "me@kjsindia.com")
    r = await seen(client, t["id"], first["id"])
    assert r.status_code == 200 and r.json() == {"unread_comments": 1}  # the answer has the real count
    assert await badge(client, t["id"]) == 1  # the newer one was not shown yet: still new


async def test_seen_never_goes_backwards(client):
    t = await two_people(client)
    await login(client, "you@kjsindia.com")
    first = await comment(client, t["id"])
    last = await comment(client, t["id"], body="Second look")
    await login(client, "me@kjsindia.com")
    await seen(client, t["id"], last["id"])
    await seen(client, t["id"], first["id"])  # an older tab sends late
    assert await badge(client, t["id"]) == 0


async def test_an_id_too_big_or_from_another_ticket_marks_only_this_tickets_comments(client):
    t = await two_people(client)
    t2 = await raise_(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    await login(client, "me@kjsindia.com")
    await seen(client, t["id"], BIG)  # up to everything that exists now
    assert await badge(client, t["id"]) == 0
    await login(client, "you@kjsindia.com")
    later = await comment(client, t["id"], body="Written after that")
    other = await comment(client, t2["id"], body="On the other ticket")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # a big id did not mark future comments
    assert later["id"] < other["id"]
    # another ticket's (newer) comment id: marks only this ticket's comments up to it, nothing of that ticket
    await seen(client, t["id"], other["id"])
    assert await badge(client, t["id"]) == 0
    assert await badge(client, t2["id"]) == 1


async def test_my_own_comments_never_count(client):
    await make_user("me@kjsindia.com")
    await login(client, "me@kjsindia.com")
    t = await raise_(client)
    await comment(client, t["id"])
    await comment(client, t["id"], body="And another note")
    assert await badge(client, t["id"]) == 0


async def test_seen_is_per_person(client):
    for e in ("a@kjsindia.com", "b@kjsindia.com", "c@kjsindia.com"):
        await make_user(e)
    await login(client, "a@kjsindia.com")
    t = await raise_(client)
    c = await comment(client, t["id"])
    await login(client, "b@kjsindia.com")
    await seen(client, t["id"], c["id"])
    assert await badge(client, t["id"]) == 0
    await login(client, "c@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # b opening the tab doesn't clear it for c


async def test_removed_comments_and_other_tickets_dont_count(client):
    t = await two_people(client)
    t2 = await raise_(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    c = await comment(client, t["id"], body="Wrong ticket, sorry")
    await comment(client, t2["id"])
    assert (await client.delete(f"{T}/{t['id']}/comments/{c['id']}", headers=HDR)).status_code == 204
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1


async def test_seen_needs_a_real_ticket_a_login_and_a_good_id(client):
    await make_user("me@kjsindia.com")
    assert (await seen(client, 1, 1)).status_code in (401, 403)  # not logged in
    await login(client, "me@kjsindia.com")
    assert (await seen(client, 999999, 1)).status_code == 404  # no such ticket
    assert (await seen(client, 0, 1)).status_code == 422
    t = await raise_(client)
    for bad in (0, -1, BIG + 1, "5", True, None):
        assert (await seen(client, t["id"], bad)).status_code == 422, bad
    assert (await client.post(f"{T}/{t['id']}/comments/seen", json={}, headers=HDR)).status_code == 422
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    r = await client.request("DELETE", f"{T}/{t['id']}", json={"reason": "Duplicate of another"}, headers=HDR)
    assert r.status_code == 204
    assert (await seen(client, t["id"], 1)).status_code == 404  # a deleted ticket can't be marked seen


async def test_the_update_marks_old_comments_seen(client):
    """Migration 0066 runs MARK_OLD_SEEN: after the update, old comments are not new; later ones are."""
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0066_ticket_comment_reads.py"
    spec = importlib.util.spec_from_file_location("m0066", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    t = await two_people(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    await comment(client, t["id"], body="Second look")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 2  # before the update step
    async with AsyncSessionLocal() as db:
        await db.execute(delete(TicketCommentRead))  # as on the day of the update: no rows yet
        await db.execute(text(m.MARK_OLD_SEEN))
        await db.commit()
    assert await badge(client, t["id"]) == 0
    await login(client, "you@kjsindia.com")
    assert await badge(client, t["id"]) == 0  # for everyone, also the people who wrote them
    await comment(client, t["id"], body="Written after the update")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1


async def test_someone_who_joins_later_does_not_see_old_comments_as_new(client):
    t = await two_people(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    await comment(client, t["id"], body="Second look")
    await login(client, "me@kjsindia.com")
    assert (
        await badge(client, t["id"]) == 2
    )  # was here before: no record yet, every comment from others counts
    await make_user("new@kjsindia.com")  # joins after those comments
    await login(client, "new@kjsindia.com")
    assert await badge(client, t["id"]) == 0
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"], body="Written after they joined")
    await login(client, "new@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # a comment since they joined counts
    r = await seen(client, t["id"], BIG)
    assert r.json() == {"unread_comments": 0}  # and opening the tab clears it, like for everyone
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"], body="One more")
    await login(client, "new@kjsindia.com")
    assert await badge(client, t["id"]) == 1
