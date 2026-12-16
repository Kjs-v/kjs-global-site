"""Tickets: no new files while the super admin hides the Files tab (nobody could see or remove them)."""

from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_list import raise_
from tests.helpers.tickets_settings import S, body, boss, save

PNG = ("screen.png", b"\x89PNG\r\n\x1a\n..IEND\xaeB`\x82", "image/png")


async def upload(client, tid):
    return await client.post(
        "/api/v1/files", data={"owner_type": "ticket", "owner_id": str(tid)}, files={"file": PNG}, headers=HDR
    )


async def hide(client, tabs, first=True):
    """The super admin hides these tabs (first=False: the super admin was already made)."""
    if first:
        cur = await boss(client)
    else:
        await login(client, "tech@kjsindia.com")
        cur = (await client.get(S)).json()
    assert (await save(client, body(cur, hidden_tabs=tabs))).status_code == 200


async def test_files_are_refused_while_the_files_tab_is_hidden(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await upload(client, t["id"])).status_code == 201  # shown: allowed
    await hide(client, ["Files"])
    await login(client, "e@kjsindia.com")
    assert (await upload(client, t["id"])).status_code == 403  # hidden: refused
    r = await client.get("/api/v1/files", params={"owner_type": "ticket", "owner_id": str(t["id"])})
    assert r.status_code == 200 and len(r.json()) == 1  # what is already there can still be read


async def test_files_are_allowed_again_when_the_tab_comes_back_or_another_tab_is_hidden(client):
    await make_user("e@kjsindia.com")
    await hide(client, ["Links"])
    await login(client, "e@kjsindia.com")
    t = await raise_(client)
    assert (await upload(client, t["id"])).status_code == 201  # another tab hidden: files still fine
    await hide(client, ["Files"], first=False)
    await login(client, "e@kjsindia.com")
    assert (await upload(client, t["id"])).status_code == 403
    await hide(client, [], first=False)
    await login(client, "e@kjsindia.com")
    assert (await upload(client, t["id"])).status_code == 201
