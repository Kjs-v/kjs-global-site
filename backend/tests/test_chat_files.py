"""KJS Chat PR 3: files and pictures in a chat (migration 0063).
A file is first a private draft of its uploader in that chat ("chat_draft", "<chat>.<user>"); sending moves it to
the chat, where members open it; deleting the message moves it back. A message carries only my own live drafts of
that chat; at most files_per_message; a message may be files only; the chat list shows a files-only last message.
Code review (14 Dec 2026): unsent and unshared files stay private, deleted files disappear, nobody asks to delete
someone else's chat file."""

from datetime import datetime, timezone

from sqlalchemy import update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatChannel
from app.models.file import StoredFile
from tests.conftest import HDR, login, real_png
from tests.helpers.chat import C, _channel, _send, _team

F = "/api/v1/files"


async def _upload(
    client, cid: int, uid: int, name: str = "photo.png", data: bytes | None = None, kind: str = "image/png"
):
    """Upload as a draft of user `uid` in chat `cid` (the page does this for the person logged in)."""
    return await client.post(
        F,
        data={"owner_type": "chat_draft", "owner_id": f"{cid}.{uid}"},
        files={"file": (name, data if data is not None else real_png(), kind)},
        headers=HDR,
    )


async def _setup(client):
    ids = await _team("asha", "ravi", "meena")
    await login(client, "asha@kjsindia.com")
    ch = await _channel(client, member_ids=[ids["ravi"]])
    return ids, ch["id"]


async def test_send_a_picture_and_a_pdf_without_text_and_members_open_them(client):
    ids, cid = await _setup(client)
    pic = (await _upload(client, cid, ids["asha"])).json()
    pdf = (await _upload(client, cid, ids["asha"], "spec.pdf", b"%PDF-1.4 %%EOF", "application/pdf")).json()
    r = await _send(client, cid, "", file_ids=[pic["id"], pdf["id"], pic["id"]])  # a repeat counts once
    assert r.status_code == 201, r.text
    sent = r.json()
    assert sent["body"] == "" and [f["name"] for f in sent["files"]] == ["photo.png", "spec.pdf"]
    assert "file_ids" not in sent  # the page gets `files` only
    assert sent["files"][0]["content_type"] == "image/png" and sent["files"][0]["size"] > 0

    await login(client, "ravi@kjsindia.com")
    page = (await client.get(f"{C}/channels/{cid}/messages")).json()
    assert [f["id"] for f in page["messages"][-1]["files"]] == [pic["id"], pdf["id"]]
    assert (await client.get(f"{F}/{pic['id']}/view")).status_code == 200
    listed = (await client.get(F, params={"owner_type": "chat", "owner_id": str(cid)})).json()
    assert {f["id"] for f in listed} == {pic["id"], pdf["id"]}  # sent files only
    last = (await client.get(f"{C}/channels")).json()[0]["last"]
    assert last["text"] == "" and last["files"] == 2


async def test_a_file_not_sent_stays_private_to_its_uploader(client):
    """Asha attaches the wrong file and removes it before sending: nobody else can find or open it."""
    ids, cid = await _setup(client)
    oops = (
        await _upload(client, cid, ids["asha"], "salaries.pdf", b"%PDF-1.4 %%EOF", "application/pdf")
    ).json()
    assert (await client.get(f"{F}/{oops['id']}/view")).status_code == 200  # mine: I can look at it
    await login(client, "ravi@kjsindia.com")
    assert (await client.get(f"{F}/{oops['id']}/view")).status_code == 404
    assert (await client.get(F, params={"owner_type": "chat", "owner_id": str(cid)})).json() == []
    r = await client.get(F, params={"owner_type": "chat_draft", "owner_id": f"{cid}.{ids['asha']}"})
    assert r.status_code == 403
    assert (await _upload(client, cid, ids["asha"])).status_code == 403  # not as someone else


async def test_outsiders_cannot_upload_to_a_chat_or_open_its_files(client):
    ids, cid = await _setup(client)
    pic = (await _upload(client, cid, ids["asha"])).json()
    await _send(client, cid, "", file_ids=[pic["id"]])
    await login(client, "meena@kjsindia.com")
    assert (await _upload(client, cid, ids["meena"])).status_code == 403
    assert (await client.get(f"{F}/{pic['id']}/view")).status_code == 404
    assert (await client.get(f"{F}/{pic['id']}/download")).status_code == 404
    assert (await client.get(F, params={"owner_type": "chat", "owner_id": str(cid)})).status_code == 403
    assert (await _upload(client, 999999, ids["meena"])).status_code == 403
    for direct in ({"owner_type": "chat", "owner_id": str(cid)},):  # nobody uploads straight into the chat
        r = await client.post(F, data=direct, files={"file": ("p.png", real_png(), "image/png")}, headers=HDR)
        assert r.status_code == 403


async def test_only_my_own_live_drafts_of_this_chat_can_be_sent(client):
    ids, cid = await _setup(client)
    other = (await _channel(client, name="ops", member_ids=[ids["ravi"]]))["id"]
    mine = (await _upload(client, cid, ids["asha"])).json()["id"]
    elsewhere = (await _upload(client, other, ids["asha"])).json()["id"]
    gone = (await _upload(client, cid, ids["asha"])).json()["id"]
    async with AsyncSessionLocal() as db:  # an approved delete
        await db.execute(
            update(StoredFile)
            .where(StoredFile.id == gone)
            .values(deleted_at=datetime.now(timezone.utc), delete_status="approved")
        )
        await db.commit()
    await login(client, "ravi@kjsindia.com")
    ravis = (await _upload(client, cid, ids["ravi"])).json()["id"]
    await login(client, "asha@kjsindia.com")

    for bad in ([ravis], [elsewhere], [gone], [999999]):
        r = await _send(client, cid, "look", file_ids=bad)
        assert r.status_code == 422 and r.json()["code"] == "bad_files", bad
    assert (await _send(client, cid, "first", file_ids=[mine])).status_code == 201
    r = await _send(client, cid, "again", file_ids=[mine])  # already on a message
    assert r.status_code == 422 and r.json()["details"]["file_ids"] == [mine]


async def test_files_per_message_and_empty_messages(client, monkeypatch):
    monkeypatch.setenv("KJS__CHAT__FILES_PER_MESSAGE", "1")
    ini.reload_now()
    try:
        ids, cid = await _setup(client)
        a = (await _upload(client, cid, ids["asha"])).json()["id"]
        b = (await _upload(client, cid, ids["asha"])).json()["id"]
        r = await _send(client, cid, "two", file_ids=[a, b])
        assert r.status_code == 422 and r.json()["code"] == "too_many_files"
        r = await _send(client, cid, "  ")  # no text and no files
        assert r.status_code == 422 and r.json()["code"] == "empty"
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_message_with_files_can_lose_its_text_but_not_its_files(client):
    ids, cid = await _setup(client)
    fid = (await _upload(client, cid, ids["asha"])).json()["id"]
    sent = (await _send(client, cid, "caption", file_ids=[fid])).json()
    r = await client.patch(f"{C}/messages/{sent['id']}", json={"body": "", "file_ids": []}, headers=HDR)
    assert r.status_code == 200 and r.json()["body"] == "" and [f["id"] for f in r.json()["files"]] == [fid]


async def test_a_deleted_file_disappears_from_the_chat(client):
    ids, cid = await _setup(client)
    fid = (await _upload(client, cid, ids["asha"])).json()["id"]
    await _send(client, cid, "", file_ids=[fid])
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(StoredFile)
            .where(StoredFile.id == fid)
            .values(deleted_at=datetime.now(timezone.utc), delete_status="approved")
        )
        await db.commit()
    msg = (await client.get(f"{C}/channels/{cid}/messages")).json()["messages"][-1]
    assert msg["files"] == []  # no broken picture


async def test_nobody_asks_to_delete_a_file_in_the_chat(client):
    ids, cid = await _setup(client)
    fid = (await _upload(client, cid, ids["asha"])).json()["id"]
    await _send(client, cid, "", file_ids=[fid])
    await login(client, "ravi@kjsindia.com")
    r = await client.post(
        f"{F}/{fid}/delete-request", json={"reason": "not mine but I want it gone"}, headers=HDR
    )
    assert r.status_code == 403


async def test_deleting_the_message_takes_its_files_back_and_archived_chats_take_no_uploads(client):
    ids, cid = await _setup(client)
    fid = (await _upload(client, cid, ids["asha"])).json()["id"]
    sent = (await _send(client, cid, "", file_ids=[fid])).json()
    await client.delete(f"{C}/messages/{sent['id']}", headers=HDR)
    msg = (await client.get(f"{C}/channels/{cid}/messages")).json()["messages"][-1]
    assert msg["deleted"] is True and msg["files"] == []
    assert (await client.get(f"{F}/{fid}/view")).status_code == 200  # the sender still has it
    await login(client, "ravi@kjsindia.com")
    assert (await client.get(f"{F}/{fid}/view")).status_code == 404  # the others don't

    await login(client, "asha@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ChatChannel).where(ChatChannel.id == cid).values(archived_at=datetime.now(timezone.utc))
        )
        await db.commit()
    assert (await _upload(client, cid, ids["asha"])).status_code == 403
