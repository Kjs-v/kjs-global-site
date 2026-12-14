"""KJS Chat messages (day 2): list, send, edit, delete, mark read. Moved out of chat_service.py (it was on the
file-size allow-list); the rules are still numbered there (9 to 13). Chat lookups shared with it (membership,
archived, members, live push) stay in chat_service.py and are imported from there.
"""

from datetime import datetime, timezone

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.modules import link_for
from app.core.rate_limit import chat_send_limiter
from app.models.chat import ChatChannel, ChatMember, ChatMessage
from app.models.user import User
from app.services import chat_files, notification_service
from app.services.bot_service import BOT_NAME
from app.services.chat_hub import hub
from app.services.chat_service import _members_of, _membership, _newest_id, _not_archived, _push, _title


def _msg_out(m: ChatMessage, sender_name: str) -> dict:
    deleted = m.deleted_at is not None
    return {
        "id": m.id,
        "channel_id": m.channel_id,
        "sender_id": m.sender_id,
        "sender_name": sender_name,
        "body": "" if deleted else m.body,
        "mentions": [] if deleted else m.mentions,
        "file_ids": [] if deleted else m.file_ids,  # chat_files.attach turns these into `files`
        "meta": m.meta,  # KJS Bot messages only: link, kind, notification_id (bot_service.py)
        "deleted": deleted,
        "edited_at": m.edited_at,
        "created_at": m.created_at,
    }


def _clean_body(body: str) -> str:
    body = body.strip()
    if not body:
        raise AppError(422, "empty", "Type a message first.")
    return body


async def _valid_mentions(db: AsyncSession, channel_id: int, ids: list[int], me: int) -> list[int]:
    """Keep only people in this chat (not me). Anyone else is silently dropped."""
    wanted = {i for i in ids if i != me}
    if not wanted:
        return []
    found = await db.scalars(
        select(ChatMember.user_id).where(ChatMember.channel_id == channel_id, ChatMember.user_id.in_(wanted))
    )
    return sorted(found.all())


def _where(ch: ChatChannel, members: list[dict], user_id: int) -> str:
    """'#sales', 'a direct message' or the group's title: for notification texts."""
    if ch.kind == "channel":
        return f"#{ch.name}"
    if ch.kind == "dm":
        return "a direct message"
    return _title(ch, members, user_id)


async def _notify_mentions(db: AsyncSession, user: User, ch: ChatChannel, ids: list[int], body: str) -> None:
    """One notification per person, each with the chat named as THEY see it (an unnamed group's title
    leaves out the reader's own name: PR #55 review)."""
    if not ids:
        return
    members = (await _members_of(db, [ch.id]))[ch.id]
    for uid in ids:
        notification_service.notify(
            db,
            [uid],
            "chat.mention",
            f"{user.name} mentioned you in {_where(ch, members, uid)}",
            body=body[:200],
            link=f"/employee/chat?c={ch.id}",
        )


async def list_messages(
    db: AsyncSession,
    user: User,
    channel_id: int,
    *,
    before: int | None = None,
    after: int | None = None,
    limit: int = 50,
) -> dict:
    """Oldest first, `limit` at a time (cursor pagination: ids, not page numbers, so new messages
    arriving meanwhile never shift what you get).
    1. Neither: the newest messages (opening a chat).
    2. before=X: the ones just before X (scrolling up).
    3. after=X: the ones just after X (catching up after a dropped connection).
    has_more: there are more in that direction."""
    await _membership(db, channel_id, user.id)
    limit = max(1, limit)  # the route already keeps it at most chat.ini page_max
    q = (
        select(ChatMessage, User.name)
        .outerjoin(User, User.id == ChatMessage.sender_id)  # no sender: KJS Bot
        .where(ChatMessage.channel_id == channel_id)
    )
    if after is not None:
        q = q.where(ChatMessage.id > after).order_by(ChatMessage.id)
    else:
        if before is not None:
            q = q.where(ChatMessage.id < before)
        q = q.order_by(ChatMessage.id.desc())
    rows = (await db.execute(q.limit(limit + 1))).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    if after is None:
        rows.reverse()
    messages = await chat_files.attach(db, [_msg_out(m, name or BOT_NAME) for m, name in rows])
    for (
        m
    ) in messages:  # a bot message's link, for this reader now (as the bell does): "" if they can't open it
        if m["meta"] and m["meta"].get("link"):
            m["meta"] = m["meta"] | {"link": link_for(user, m["meta"]["link"])}
    return {"messages": messages, "has_more": has_more}


async def send_message(
    db: AsyncSession,
    user: User,
    channel_id: int,
    body: str,
    mention_ids: list[int],
    file_ids: list[int] | None = None,
) -> dict:
    """With files (chat_files.py), the text may be empty."""
    ch, me = await _membership(db, channel_id, user.id)
    _not_archived(ch)
    if ch.kind == "bot":  # your own KJS Bot chat: commands only, answered by the bot (bot_commands.py)
        if file_ids:
            raise AppError(422, "bot_no_files", "KJS Bot reads commands only. Type /help.")
        from app.services import bot_commands  # here: bot_commands imports this file

        return await bot_commands.ask(db, user, ch, me, body)
    body = body.strip() if file_ids else _clean_body(body)
    chat_send_limiter.check(
        f"user:{user.id}", "You're sending messages too fast. Wait a moment and try again."
    )

    m = ChatMessage(
        channel_id=ch.id,
        sender_id=user.id,
        body=body,
        created_at=datetime.now(timezone.utc),
        mentions=await _valid_mentions(db, ch.id, mention_ids, user.id),
        file_ids=await chat_files.claim(db, user, ch.id, file_ids or []),
    )
    db.add(m)
    await db.flush()  # gives m.id
    me.last_read_message_id = m.id  # my own message is never unread for me
    await _notify_mentions(db, user, ch, m.mentions, body)
    await db.commit()
    out = (await chat_files.attach(db, [_msg_out(m, user.name)]))[0]
    await _push(db, ch.id, {"type": "message.new", "message": out})
    return out


async def _my_message(db: AsyncSession, user: User, message_id: int) -> tuple[ChatMessage, ChatChannel]:
    """My own message in a chat I'm still in, or 404 (someone else's looks the same as a missing one)."""
    row = (
        await db.execute(
            select(ChatMessage, ChatChannel)
            .join(ChatChannel, ChatChannel.id == ChatMessage.channel_id)
            .join(ChatMember, and_(ChatMember.channel_id == ChatChannel.id, ChatMember.user_id == user.id))
            .where(ChatMessage.id == message_id, ChatMessage.sender_id == user.id)
        )
    ).first()
    if row is None:
        raise AppError(404, "not_found", "Message not found.")
    return row[0], row[1]


async def edit_message(
    db: AsyncSession, user: User, message_id: int, body: str, mention_ids: list[int]
) -> dict:
    """Only people newly @mentioned by the edit get a notification."""
    m, ch = await _my_message(db, user, message_id)
    _not_archived(ch)
    if m.deleted_at is not None:
        raise AppError(409, "deleted", "This message was deleted.")
    old = set(m.mentions)
    m.body = body.strip() if m.file_ids else _clean_body(body)  # a message with files may lose its text
    m.mentions = await _valid_mentions(db, ch.id, mention_ids, user.id)
    m.edited_at = datetime.now(timezone.utc)
    await _notify_mentions(db, user, ch, [i for i in m.mentions if i not in old], m.body)
    await db.commit()
    out = (await chat_files.attach(db, [_msg_out(m, user.name)]))[0]
    await _push(db, ch.id, {"type": "message.edited", "message": out})
    return out


async def delete_message(db: AsyncSession, user: User, message_id: int) -> None:
    """Soft delete: the row stays (so replies and the order still make sense), the text is wiped."""
    m, ch = await _my_message(db, user, message_id)
    _not_archived(ch)
    if m.deleted_at is None:
        m.deleted_at, m.body, m.mentions = datetime.now(timezone.utc), "", []
        await chat_files.unshare(db, ch.id, m.sender_id, m.file_ids)  # the others can't open them any more
        await db.commit()
        await _push(db, ch.id, {"type": "message.deleted", "message_id": m.id})


async def mark_read(db: AsyncSession, user: User, channel_id: int, message_id: int | None = None) -> None:
    """Read up to message_id (default: the newest). Never moves backwards, never past the newest."""
    ch, me = await _membership(db, channel_id, user.id)
    newest = await _newest_id(db, ch.id)
    target = min(message_id if message_id is not None else newest, newest)
    moved = (
        await db.execute(
            update(ChatMember)
            .where(ChatMember.id == me.id, ChatMember.last_read_message_id < target)
            .values(last_read_message_id=target)
        )
    ).rowcount
    await db.commit()
    if (
        moved
    ):  # tell my other tabs only when something changed (each event makes them re-count: PR #55 review)
        await hub.push([user.id], {"type": "read", "channel_id": ch.id, "message_id": target})
