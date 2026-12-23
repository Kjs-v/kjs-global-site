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
- People can't add members, rename or leave it (chat_service._not_dm). What they type there is a command, answered by
  the bot (bot_commands.py, B5).
- bot_purge deletes everything in the bot chats older than keep_days, what the person typed too.
"""

import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.modules import link_for, visible
from app.jobs.runner import job
from app.models.chat import ChatChannel, ChatMember, ChatMessage
from app.models.notification import Notification
from app.models.user import User
from app.services.chat_service import _push, get_channel

log = logging.getLogger(__name__)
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


async def open_chat(db: AsyncSession, user: User) -> dict:
    """My own bot chat, for the portal's bot button; made on the first open (before any notification was copied).
    Only ever the caller's own: there is no user id to ask for."""
    channel_id = await bot_chat(db, user.id)
    await db.commit()
    return await get_channel(db, user, channel_id)


# Requests the bot chat can decide (B2): kind -> (what, the link's query key naming the request). The buttons call the
# same API the Approvals page uses (frontend chat/BotActions.tsx), so the same permission checks apply.
ACTIONS = {
    "leave.request": ("leave", "leave"),
    "attendance.request": ("punch", "punch"),
    "file.delete_request": ("file", "file"),
}
_ID = {key: re.compile(rf"[?&]{key}=(\d+)") for _, key in ACTIONS.values()}

_STEP = re.compile(r"[?&]step=(manager|hr)\b")


def action_of(kind: str, link: str) -> dict | None:
    """{"type": "leave", "id": 12, "step": "hr"} (step: leave only) for a request the bot chat can approve or reject,
    else None."""
    if kind not in ACTIONS:
        return None
    what, key = ACTIONS[kind]
    m = _ID[key].search(link or "")
    if m is None:
        return None
    step = _STEP.search(link) if what == "leave" else None
    return {"type": what, "id": int(m.group(1))} | ({"step": step.group(1)} if step else {})


def _text(n: Notification) -> str:
    return f"{n.title}\n{n.body}".strip() if n.body else n.title


@job("bot_copy", any_time=True, module="bot")
async def bot_copy(db: AsyncSession, now: datetime | None = None) -> dict:
    """Copies new notifications into each person's KJS Bot chat."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().bot, {"copied": 0, "left_out": 0, "failed": 0}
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
    new: list[tuple[ChatMessage, User]] = []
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
        try:  # one bad notification never blocks the queue: logged, marked looked at, skipped
            async with db.begin_nested():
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
                await db.flush()
            new.append((m, u))
            out["copied"] += 1
        except Exception:
            log.exception("bot.copy_failed", extra={"notification_id": n.id})
            chats.pop(u.id, None)  # a chat made in the failed step is gone with it
            n.bot_copied_at = now
            out["failed"] += 1
    await db.commit()
    for m, u in new:  # live: an open chat page shows it at once, with the link checked for that person
        await _push(db, m.channel_id, {"type": "message.new", "message": message_out(m, u)})
    return out


def for_reader(meta: dict | None, reader: User) -> dict | None:
    """A bot message's meta as this person may see it: the link only if they can open it (as the bell does), and
    no buttons without a link. Used for the list (chat_messages.list_messages) and for live pushes alike."""
    if not meta or not meta.get("link"):
        return meta
    link = link_for(reader, meta["link"])
    return meta | {"link": link} | ({} if link else {"action": None})


def message_out(m: ChatMessage, reader: User | None = None) -> dict:
    """A bot message for the page; with `reader`, its link checked for that person."""
    from app.services.chat_messages import _msg_out  # here, not at the top: chat_messages imports this file

    out = _msg_out(m, BOT_NAME)
    return out | {"meta": for_reader(out["meta"], reader)} if reader is not None else out


@job("bot_purge", any_time=True, module="bot")
async def bot_purge(db: AsyncSession, now: datetime | None = None) -> dict:
    """Deletes everything in the KJS Bot chats older than bot.ini keep_days: the bot's messages and the person's own."""
    now = now or datetime.now(timezone.utc)
    old = now - timedelta(days=cfg().bot.keep_days)
    gone = (
        await db.execute(
            delete(ChatMessage).where(
                ChatMessage.channel_id.in_(select(ChatChannel.id).where(ChatChannel.kind == "bot")),
                ChatMessage.created_at < old,
            )
        )
    ).rowcount
    await db.commit()
    return {"deleted": gone}
