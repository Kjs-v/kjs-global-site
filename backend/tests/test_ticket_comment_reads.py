"""Tickets: the Comments tab badge counts only new comments from other people, and clears once the tab is opened."""

from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import T, raise_


async def comment(client, tid, body="Looked at it, the roller is worn"):
    r = await client.post(f"{T}/{tid}/comments", json={"body": body, "mention_ids": []}, headers=HDR)
    assert r.status_code == 201, r.text
    return r.json()


async def badge(client, tid) -> int:
    return (await client.get(f"{T}/{tid}")).json()["unread_comments"]


async def seen(client, tid):
    return await client.post(f"{T}/{tid}/comments/seen", headers=HDR)


async def test_badge_clears_when_the_tab_is_opened_and_comes_back_for_a_new_comment(client):
    await make_user("me@kjsindia.com")
    await make_user("you@kjsindia.com")
    await login(client, "me@kjsindia.com")
    t = await raise_(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    await comment(client, t["id"], body="Second look")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 2
    assert (await seen(client, t["id"])).status_code == 204
    assert await badge(client, t["id"]) == 0
    assert (await seen(client, t["id"])).status_code == 204  # again: still fine, still 0
    assert await badge(client, t["id"]) == 0
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"], body="One more thing")
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # only the new one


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
    await comment(client, t["id"])
    await login(client, "b@kjsindia.com")
    await seen(client, t["id"])
    assert await badge(client, t["id"]) == 0
    await login(client, "c@kjsindia.com")
    assert await badge(client, t["id"]) == 1  # b opening the tab doesn't clear it for c


async def test_removed_comments_and_other_tickets_dont_count(client):
    await make_user("me@kjsindia.com")
    await make_user("you@kjsindia.com")
    await login(client, "me@kjsindia.com")
    t = await raise_(client)
    t2 = await raise_(client)
    await login(client, "you@kjsindia.com")
    await comment(client, t["id"])
    c = await comment(client, t["id"], body="Wrong ticket, sorry")
    await comment(client, t2["id"])
    assert (await client.delete(f"{T}/{t['id']}/comments/{c['id']}", headers=HDR)).status_code == 204
    await login(client, "me@kjsindia.com")
    assert await badge(client, t["id"]) == 1


async def test_seen_needs_a_real_ticket_and_a_login(client):
    await make_user("me@kjsindia.com")
    assert (await seen(client, 1)).status_code in (401, 403)  # not logged in
    await login(client, "me@kjsindia.com")
    assert (await seen(client, 999999)).status_code == 404  # no such ticket
    assert (await seen(client, 0)).status_code == 422
    t = await raise_(client)
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    r = await client.request("DELETE", f"{T}/{t['id']}", json={"reason": "Duplicate of another"}, headers=HDR)
    assert r.status_code == 204
    assert (await seen(client, t["id"])).status_code == 404  # a deleted ticket can't be marked seen
