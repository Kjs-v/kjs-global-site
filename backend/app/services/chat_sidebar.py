"""KJS Chat sidebar: who is online, on a break or offline (the coloured dots), and each chat's last message.

Kept apart from chat_service.py (on the file-size allow-list, it may not grow).

Status of one person:
1. break   = an open break on today's attendance, or on yesterday's when it started less than max_shift_hours
   ago (a night shift: break_service puts a break after midnight on the day of the check-in). A break left
   open longer ago doesn't count.
2. online  = the chat page is open in at least one tab (a live connection in chat_hub).
3. offline = neither. A break beats online: someone on a break with the page open shows "on a break".
You only see, and are only told about, people who share a chat with you.
Live: a `presence` event {user_id, state} when someone's first tab connects, the last one closes, or a break
starts or ends (attendance routes). The rest (a break closed by check-out or by a job) shows at the page's next
refresh (config/chat.ini presence_refresh_seconds). Like the hub, this works while the API runs as one process.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.breaks import Break
from app.models.chat import ChatMember, ChatMessage
from app.models.user import User
from app.services.chat_hub import hub

log = logging.getLogger(__name__)
_tasks: set[asyncio.Task] = set()  # announcements still running (a task nobody holds can vanish mid-way)


async def _contacts(db: AsyncSession, user_id: int) -> list[int]:
    """Everyone who shares at least one chat with this person (not the person)."""
    my_chats = select(ChatMember.channel_id).where(ChatMember.user_id == user_id)
    ids = await db.scalars(select(ChatMember.user_id).where(ChatMember.channel_id.in_(my_chats)).distinct())
    return sorted(i for i in ids.all() if i != user_id)


async def _on_break(db: AsyncSession, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    today = today_local()
    rows = await db.scalars(
        select(Break.user_id)
        .join(Attendance, Attendance.id == Break.attendance_id)
        .where(
            Break.user_id.in_(ids),
            Break.ended_at.is_(None),
            (Attendance.day == today)
            | (
                (Attendance.day == today - timedelta(days=1))
                & (
                    Break.started_at
                    > datetime.now(timezone.utc) - timedelta(hours=cfg().attendance.max_shift_hours)
                )
            ),
        )
    )
    return set(rows.all())


def _state(user_id: int, on_break: set[int]) -> str:
    if user_id in on_break:
        return "break"
    return "online" if hub.online(user_id) else "offline"


async def presence(db: AsyncSession, user: User) -> dict:
    """{states: {user id: online | break | offline}, refresh_seconds}: the people who share a chat with me."""
    ids = await _contacts(db, user.id)
    on_break = await _on_break(db, ids)
    return {
        "states": {str(i): _state(i, on_break) for i in ids},
        "refresh_seconds": cfg().chat.presence_refresh_seconds,
        # For "typing…" (chat_typing.py): how often the page may send, and how long the others show it
        "typing_send_seconds": cfg().chat.typing_send_seconds,
        "typing_show_seconds": cfg().chat.typing_show_seconds,
    }


async def announce(user_id: int) -> None:
    """Tell the people who share a chat with this person their status now. Uses its own session, so it can run
    after a commit or when a live connection closes. Never raises: a dot is not worth failing a request for."""
    try:
        async with AsyncSessionLocal() as db:
            to = await _contacts(db, user_id)
            state = _state(user_id, await _on_break(db, [user_id]))
        await hub.push(to, {"type": "presence", "user_id": user_id, "state": state})
    except Exception:
        log.warning("chat.presence_failed", extra={"user": user_id}, exc_info=True)


def announce_later(user_id: int) -> None:
    """announce(), as its own task: for a live connection that is closing. The connection's handler may be
    cancelled while it closes (a server restart; the test client always does it), which would cancel an awaited
    announce() too, and the person would stay "online" for the others until their next refresh."""
    task = asyncio.get_running_loop().create_task(announce(user_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def with_last_message(db: AsyncSession, chats: list[dict]) -> list[dict]:
    """Add `last` to each chat of the list: {text, at, sender_id, sender_name, deleted} or None (no messages).
    One query for the whole list, by the newest message ids the list already has."""
    ids = [c["last_message_id"] for c in chats if c.get("last_message_id")]
    found: dict[int, dict] = {}
    if ids:
        size = cfg().chat.preview_chars
        rows = await db.execute(
            select(ChatMessage, User.name)
            .outerjoin(User, User.id == ChatMessage.sender_id)  # no sender: KJS Bot
            .where(ChatMessage.id.in_(ids))
        )
        for m, name in rows.all():
            deleted = m.deleted_at is not None
            text = "" if deleted else " ".join(m.body.split())  # one line: no new lines in the list
            found[m.id] = {
                "text": text if len(text) <= size else text[: size - 1] + "…",
                "at": m.created_at,
                "sender_id": m.sender_id,
                "sender_name": name or "KJS Bot",
                "deleted": deleted,
                "files": 0 if deleted else len(m.file_ids),  # a message with only files shows "📎 …"
            }
    return [c | {"last": found.get(c.get("last_message_id") or 0)} for c in chats]
