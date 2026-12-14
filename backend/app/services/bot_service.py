"""KJS Bot (mine.md, B1): every notification is also posted in the person's own "KJS Bot" chat, so they can read it
again after the bell is cleared. Switch: modules.ini `bot` (does nothing while chat is hidden). Settings: config/bot.ini.

- One bot chat per person: chat_channels kind "bot", dm_key "bot:<user id>", that person its only member, muted
  when it is made (the bell already counts the notification; the chat badge shouldn't count it twice).
- Its messages have no sender (sender_id NULL) and show as "KJS Bot". meta = {link, kind, notification_id}; the
  link is checked for the reader each time it is shown (chat_messages.list_messages), like the bell's.
- The bot_copy job looks at notifications not looked at yet (bot_copied_at NULL), oldest first, `batch` at a time,
  each row locked (SKIP LOCKED) and marked in the same transaction as its message: never copied twice, even if two
  runs overlap. Left out (marked, not copied): admins' Team activity copies, kinds in skip_kinds (monitoring.,
  chat.mention), ones older than max_age_hours, people who are inactive or can't see chat or bot.
- Read-only in B1: the server refuses a message sent into a bot chat (chat_messages.send_message); people can't
  add members, rename or leave it (chat_service._not_dm).
- bot_purge deletes bot messages older than keep_days.
"""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.modules import visible
from app.jobs.runner import job
from app.models.chat import ChatChannel, ChatMember, ChatMessage
from app.models.notification import Notification
from app.models.user import User
from app.services.chat_service import _push

BOT_NAME = "KJS Bot"


def bot_key(user_id: int) -> str:
    return f"bot:{user_id}"


async def bot_chat(db: AsyncSession, user_id: int) -> int:
    """This person's bot chat, made the first time (muted). Safe if two runs make it at once (unique dm_key)."""
    key = bot_key(user_id)
    new_id = await db.scalar(
        pg_insert(ChatChannel)
        .values(kind="bot", name=BOT_NAME, is_private=True, dm_key=key)
        .on_conflict_do_nothing(index_elements=["dm_key"])
        .returning(ChatChannel.id)
    )
    channel_id = new_id or await db.scalar(select(ChatChannel.id).where(ChatChannel.dm_key == key))
    if new_id:
        db.add(ChatMember(channel_id=channel_id, user_id=user_id, role="member", muted=True))
        await db.flush()
    return channel_id


# Requests the bot chat can decide (B2): kind -> (what, the link's query key naming the request). The buttons call the
# same API the Approvals page uses (frontend chat/BotActions.tsx), so the same permission checks apply.
ACTIONS = {
    "leave.request": ("leave", "leave"),
    "attendance.request": ("punch", "punch"),
    "file.delete_request": ("file", "file"),
}
_ID = {key: re.compile(rf"[?&]{key}=(\d+)") for _, key in ACTIONS.values()}


def action_of(kind: str, link: str) -> dict | None:
    """{"type": "leave", "id": 12} for a request the bot chat can approve or reject, else None."""
    if kind not in ACTIONS:
        return None
    what, key = ACTIONS[kind]
    m = _ID[key].search(link or "")
    return {"type": what, "id": int(m.group(1))} if m else None


def _text(n: Notification) -> str:
    return f"{n.title}\n{n.body}".strip() if n.body else n.title


@job("bot_copy", any_time=True, module="bot")
async def bot_copy(db: AsyncSession, now: datetime | None = None) -> dict:
    """Copies new notifications into each person's KJS Bot chat."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().bot, {"copied": 0, "left_out": 0}
    rows = (
        await db.scalars(
            select(Notification)
            .where(Notification.bot_copied_at.is_(None))
            .order_by(Notification.id)
            .limit(c.batch)
            .with_for_update(skip_locked=True)
        )
    ).all()
    if not rows:
        return out
    users = {
        u.id: u for u in (await db.scalars(select(User).where(User.id.in_({n.user_id for n in rows})))).all()
    }
    chats: dict[int, int] = {}
    new: list[ChatMessage] = []
    too_old = now - timedelta(hours=c.max_age_hours)
    for n in rows:
        n.bot_copied_at = now
        u = users.get(n.user_id)
        if (
            n.team_copy
            or c.skipped(n.kind)
            or n.created_at < too_old
            or u is None
            or u.status != "active"
            or not (visible(u, "chat") and visible(u, "bot"))
        ):
            out["left_out"] += 1
            continue
        if u.id not in chats:
            chats[u.id] = await bot_chat(db, u.id)
        m = ChatMessage(
            channel_id=chats[u.id],
            sender_id=None,
            body=_text(n),
            created_at=n.created_at,
            meta={
                "link": n.link,
                "kind": n.kind,
                "notification_id": n.id,
                "action": action_of(n.kind, n.link),
            },
        )
        db.add(m)
        new.append(m)
        out["copied"] += 1
    await db.commit()
    for m in new:  # live: an open chat page shows it at once
        await _push(db, m.channel_id, {"type": "message.new", "message": message_out(m)})
    return out


def message_out(m: ChatMessage) -> dict:
    from app.services.chat_messages import _msg_out  # here, not at the top: chat_messages imports this file

    return _msg_out(m, BOT_NAME)


@job("bot_purge", any_time=True, module="bot")
async def bot_purge(db: AsyncSession, now: datetime | None = None) -> dict:
    """Deletes KJS Bot messages older than bot.ini keep_days."""
    now = now or datetime.now(timezone.utc)
    old = now - timedelta(days=cfg().bot.keep_days)
    gone = (
        await db.execute(
            delete(ChatMessage).where(ChatMessage.sender_id.is_(None), ChatMessage.created_at < old)
        )
    ).rowcount
    await db.commit()
    return {"deleted": gone}
