"""KJS Chat: files and pictures sent in a chat (migration 0063).

1. Draft first: the page uploads each file as a draft of mine in that chat (POST /files, owner_type "chat_draft",
   owner_id "<chat id>.<my id>"). Only I can open my drafts, and only while I'm in the chat and it isn't archived
   can I upload one. Size and types: config/storage.ini (as everywhere). Pictures are made smaller and lose their
   location data (EXIF, like profile photos: R43); animated pictures are refused.
2. Sending a message moves its files to the chat (owner_type "chat", owner_id = the chat's id): from then on every
   member may open them; for anyone else they don't exist (404), like the chat itself. A draft I removed before
   sending stays mine and private (code review, 14 Dec 2026).
3. A message may carry only my own drafts of that chat (so nobody can "send" someone else's file, one from another
   chat, a deleted one or one already sent). At most files_per_message (chat.ini).
4. Deleting a message moves its files back to the sender's drafts: the others can't open them any more.
5. Nobody asks to delete a chat file directly (write = no): delete the message, then the file is a draft again.
6. Drafts never sent stay in storage (accepted: the clean-up of such files is for later).
"""

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.chat import ChatChannel, ChatMember
from app.models.file import StoredFile
from app.models.user import User
from app.services import file_service

OWNER, DRAFT = "chat", "chat_draft"


def _num(text: str) -> int | None:
    return int(text) if text.isascii() and text.isdigit() and 0 < len(text) <= 9 else None


def _draft_of(owner_id: str) -> tuple[int, int] | None:
    """ "<chat id>.<user id>" -> (chat id, user id)."""
    chat, _, person = owner_id.partition(".")
    c, u = _num(chat), _num(person)
    return (c, u) if c and u else None


def draft_owner(channel_id: int, user_id: int) -> str:
    return f"{channel_id}.{user_id}"


async def _archived(db: AsyncSession, user: User, channel_id: int) -> bool | None:
    """None: I'm not in that chat (or there is no such chat)."""
    return await db.scalar(
        select(ChatChannel.archived_at.is_not(None))
        .join(ChatMember, and_(ChatMember.channel_id == ChatChannel.id, ChatMember.user_id == user.id))
        .where(ChatChannel.id == channel_id)
    )


async def _chat_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    """Sent files: read = I'm in the chat. Write = never (rule 5)."""
    cid = _num(owner_id)
    return action == "read" and cid is not None and await _archived(db, user, cid) is not None


async def _draft_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    """My drafts: read = mine and I'm in the chat; write (upload, delete request) = also not archived."""
    d = _draft_of(owner_id)
    if d is None or d[1] != user.id:
        return False
    archived = await _archived(db, user, d[0])
    return archived is not None and (action == "read" or not archived)


file_service.register_owner(
    OWNER, _chat_access, clean=lambda owner_id: str(n) if (n := _num(owner_id.strip())) else owner_id
)
file_service.register_owner(DRAFT, _draft_access, shrink=True)


def _live():
    return StoredFile.deleted_at.is_(None), StoredFile.delete_status != "approved"


async def claim(db: AsyncSession, user: User, channel_id: int, file_ids: list[int]) -> list[int]:
    """Check the files a new message carries (rule 3) and move them to the chat (rule 2). Returns them in order,
    without repeats; 422 if any fails. The caller commits."""
    wanted = list(dict.fromkeys(file_ids))
    if not wanted:
        return []
    if len(wanted) > cfg().chat.files_per_message:
        raise AppError(422, "too_many_files", f"Send at most {cfg().chat.files_per_message} files at a time.")
    mine = and_(
        StoredFile.id.in_(wanted),
        StoredFile.owner_type == DRAFT,
        StoredFile.owner_id == draft_owner(channel_id, user.id),
        *_live(),
    )
    ok = set((await db.scalars(select(StoredFile.id).where(mine).with_for_update())).all())
    bad = [i for i in wanted if i not in ok]
    if bad:
        raise AppError(422, "bad_files", "Some files can't be sent. Upload them again.", {"file_ids": bad})
    await db.execute(update(StoredFile).where(mine).values(owner_type=OWNER, owner_id=str(channel_id)))
    return wanted


async def unshare(db: AsyncSession, channel_id: int, sender_id: int, file_ids: list[int]) -> None:
    """A message was deleted: its files go back to the sender's drafts (rule 4). The caller commits."""
    if file_ids:
        await db.execute(
            update(StoredFile)
            .where(
                StoredFile.id.in_(file_ids),
                StoredFile.owner_type == OWNER,
                StoredFile.owner_id == str(channel_id),
            )
            .values(owner_type=DRAFT, owner_id=draft_owner(channel_id, sender_id))
        )


async def attach(db: AsyncSession, messages: list[dict]) -> list[dict]:
    """Add `files` ([{id, name, content_type, size}], in the order sent) to messages from chat_messages.py.
    One query for the whole page. A deleted message shows none; a deleted file (approved request) is left out."""
    wanted = {i for m in messages if not m["deleted"] for i in m.get("file_ids", [])}
    found: dict[int, dict] = {}
    if wanted:
        rows = await db.scalars(select(StoredFile).where(StoredFile.id.in_(wanted), *_live()))
        found = {
            f.id: {"id": f.id, "name": f.name, "content_type": f.content_type, "size": f.size}
            for f in rows.all()
        }
    out = []
    for m in messages:
        ids = [] if m["deleted"] else m.get("file_ids", [])
        files = [found[i] for i in ids if i in found]
        out.append({k: v for k, v in m.items() if k != "file_ids"} | {"files": files})
    return out
