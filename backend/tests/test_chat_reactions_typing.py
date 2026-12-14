"""KJS Chat PR 2: emoji reactions and "typing…".
Reactions: anyone in the chat, not outsiders (404); not on deleted messages or archived chats; twice = once; only
emojis; at most reaction_kinds_max kinds; pushed live; listed with the messages. Typing: passed on live to the
others in that chat only, never to outsiders or for a chat you're not in, and never faster than typing_send_seconds."""

import asyncio

from sqlalchemy import select, update
from starlette.testclient import TestClient

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.chat import ChatChannel, ChatReaction
from app.services import chat_typing
from tests.conftest import HDR, login
from tests.helpers.chat import C, _channel, _send, _team, next_event
from tests.test_chat_live import OURS, WS, _hello, _login

THUMBS, HEART = "\U0001f44d", "\u2764\ufe0f"


async def _react(client, mid: int, emoji: str):
    return await client.post(f"{C}/messages/{mid}/reactions", json={"emoji": emoji}, headers=HDR)


async def _unreact(client, mid: int, emoji: str):
    return await client.delete(f"{C}/messages/{mid}/reactions", params={"emoji": emoji}, headers=HDR)


async def _setup(client):
    ids = await _team("asha", "ravi", "meena")
    await login(client, "asha@kjsindia.com")
    ch = await _channel(client, member_ids=[ids["ravi"]])
    msg = (await _send(client, ch["id"], "lunch?")).json()
    return ids, ch, msg


# ---------- Reactions ----------
async def test_members_react_and_see_reactions_with_the_messages(client):
    ids, ch, msg = await _setup(client)
    r = await _react(client, msg["id"], THUMBS)
    assert r.status_code == 200 and r.json()["reactions"] == [{"emoji": THUMBS, "user_ids": [ids["asha"]]}]
    assert (await _react(client, msg["id"], THUMBS)).json()["reactions"][0]["user_ids"] == [
        ids["asha"]
    ]  # twice
    await login(client, "ravi@kjsindia.com")
    await _react(client, msg["id"], THUMBS)
    await _react(client, msg["id"], HEART)
    page = (await client.get(f"{C}/channels/{ch['id']}/messages")).json()
    assert page["messages"][0]["reactions"] == [
        {"emoji": THUMBS, "user_ids": [ids["asha"], ids["ravi"]]},
        {"emoji": HEART, "user_ids": [ids["ravi"]]},
    ]
    # removing mine leaves the others; removing one I never added changes nothing
    assert (await _unreact(client, msg["id"], THUMBS)).json()["reactions"][0]["user_ids"] == [ids["asha"]]
    assert (await _unreact(client, msg["id"], "\U0001f602")).status_code == 200


async def test_outsiders_and_strangers_get_404(client):
    _, _, msg = await _setup(client)
    await login(client, "meena@kjsindia.com")  # not in the chat
    assert (await _react(client, msg["id"], THUMBS)).status_code == 404
    assert (await _unreact(client, msg["id"], THUMBS)).status_code == 404
    assert (await _react(client, 999999, THUMBS)).status_code == 404
    await client.post("/api/v1/auth/logout", headers=HDR)
    assert (await _react(client, msg["id"], THUMBS)).status_code == 401


async def test_only_emojis_are_accepted(client):
    _, _, msg = await _setup(client)
    # Also invisible / text-direction characters: an empty or garbled chip (code review, 14 Dec 2026)
    for bad in [
        "a",
        "<b>",
        "hello\U0001f44d",
        " ",
        "\U0001f44d x",
        "x" * 40,
        "\u202e",
        "\u200b",
        "\U0001f44d\u202e",
        "\u200d",
    ]:
        r = await _react(client, msg["id"], bad)
        assert r.status_code == 422, bad
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(ChatReaction))).all() == []


async def test_no_reactions_on_deleted_messages_or_archived_chats(client):
    _, ch, msg = await _setup(client)
    await client.delete(f"{C}/messages/{msg['id']}", headers=HDR)
    r = await _react(client, msg["id"], THUMBS)
    assert r.status_code == 409 and r.json()["code"] == "deleted"

    other = (await _send(client, ch["id"], "still here")).json()
    await _react(client, other["id"], THUMBS)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ChatChannel).where(ChatChannel.id == ch["id"]).values(archived_at=ChatChannel.created_at)
        )
        await db.commit()
    r = await _unreact(client, other["id"], THUMBS)
    assert r.status_code == 409 and r.json()["code"] == "archived"


async def test_kinds_per_message_are_capped(client, monkeypatch):
    monkeypatch.setenv("KJS__CHAT__REACTION_KINDS_MAX", "2")
    ini.reload_now()
    try:
        _, _, msg = await _setup(client)
        assert (await _react(client, msg["id"], THUMBS)).status_code == 200
        assert (await _react(client, msg["id"], HEART)).status_code == 200
        r = await _react(client, msg["id"], "\U0001f602")
        assert r.status_code == 409 and r.json()["code"] == "too_many_reactions"
        await login(client, "ravi@kjsindia.com")  # an emoji already there can still be added by someone else
        assert (await _react(client, msg["id"], HEART)).status_code == 200
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_reactions_are_pushed_live_to_the_chat_only():
    ids = await _team("asha", "ravi", "meena")

    def scenario():
        with TestClient(app) as tc:
            _login(tc, "asha")
            cid = tc.post(
                f"{C}/channels", json={"name": "sales", "member_ids": [ids["ravi"]]}, headers=HDR
            ).json()["id"]
            mid = tc.post(f"{C}/channels/{cid}/messages", json={"body": "hi"}, headers=HDR).json()["id"]
            _login(tc, "meena")
            with tc.websocket_connect(WS, headers=OURS) as meena:
                _hello(meena)
                _login(tc, "ravi")
                with tc.websocket_connect(WS, headers=OURS) as ravi:
                    _hello(ravi)
                    _login(tc, "asha")
                    tc.post(f"{C}/messages/{mid}/reactions", json={"emoji": THUMBS}, headers=HDR)
                    assert next_event(ravi) == {
                        "type": "reaction",
                        "channel_id": cid,
                        "message_id": mid,
                        "reactions": [{"emoji": THUMBS, "user_ids": [ids["asha"]]}],
                    }
                    # meena is outside the chat: the first thing she gets is her own new DM, nothing before it
                    dm = tc.post(f"{C}/dm/{ids['meena']}", headers=HDR).json()["id"]
                    assert next_event(meena) == {"channel_id": dm, "type": "channel.changed"}

    await asyncio.to_thread(scenario)


# ---------- Typing ----------
async def test_typing_reaches_the_others_in_that_chat_only(monkeypatch):
    ids = await _team("asha", "ravi", "meena")
    chat_typing._last.clear()

    def scenario():
        with TestClient(app) as tc:
            _login(tc, "asha")
            cid = tc.post(
                f"{C}/channels", json={"name": "sales", "member_ids": [ids["ravi"]]}, headers=HDR
            ).json()["id"]
            _login(tc, "meena")
            with tc.websocket_connect(WS, headers=OURS) as meena:
                _hello(meena)
                _login(tc, "ravi")
                with tc.websocket_connect(WS, headers=OURS) as ravi:
                    _hello(ravi)
                    _login(tc, "asha")
                    with tc.websocket_connect(WS, headers=OURS) as asha:
                        _hello(asha)
                        next_event(ravi)  # asha came online (presence)
                        asha.send_json({"type": "typing", "channel_id": cid})
                        assert next_event(ravi) == {
                            "type": "typing",
                            "channel_id": cid,
                            "user_id": ids["asha"],
                        }
                        # again at once: too soon, not passed on. A chat asha isn't in, or junk: dropped quietly.
                        asha.send_json({"type": "typing", "channel_id": cid})
                        asha.send_json({"type": "typing", "channel_id": 999999})
                        asha.send_json({"type": "typing", "channel_id": "x"})
                        tc.post(f"{C}/channels/{cid}/messages", json={"body": "done"}, headers=HDR)
                        assert next_event(ravi)["type"] == "message.new"  # the next event: no second typing
                    # meena isn't in the chat: her first chat event is her own new DM (asha's grey dot may come first)
                    dm = tc.post(f"{C}/dm/{ids['meena']}", headers=HDR).json()["id"]
                    assert next_event(meena, skip=("ping", "presence")) == {
                        "channel_id": dm,
                        "type": "channel.changed",
                    }

    await asyncio.to_thread(scenario)


async def test_presence_tells_the_page_the_typing_settings(client):
    ids = await _team("asha", "ravi")
    await login(client, "asha@kjsindia.com")
    await client.post(f"{C}/dm/{ids['ravi']}", headers=HDR)
    body = (await client.get(f"{C}/presence")).json()
    assert body["typing_send_seconds"] == ini.cfg().chat.typing_send_seconds
    assert body["typing_show_seconds"] == ini.cfg().chat.typing_show_seconds


def test_typing_must_show_longer_than_it_is_sent():
    from app.core.config.ini_chat import ChatIni

    assert ChatIni().typing_show_seconds > ChatIni().typing_send_seconds
    try:
        ChatIni(typing_send_seconds=5, typing_show_seconds=5)
    except ValueError:
        return
    raise AssertionError("typing_show_seconds = typing_send_seconds must be refused")
