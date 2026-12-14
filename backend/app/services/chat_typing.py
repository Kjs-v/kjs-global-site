"""KJS Chat: "Vineet is typing…".

1. While someone types, their page sends {"type": "typing", "channel_id": N} over the live connection, at most once
   per typing_send_seconds (config/chat.ini). Nothing is saved.
2. The server checks they are in that chat and it isn't archived, then sends {type: "typing", channel_id, user_id}
   to the chat's other people. The page hides it typing_show_seconds later, or when that person's message arrives.
3. The server also keeps its own pace per person and chat (a page that sends faster is simply not passed on), so
   a broken or hostile page can't make it push more than the setting allows.
Like the hub, this works while the API runs as one process.
"""

import logging
import time

from sqlalchemy import select

from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatChannel, ChatMember
from app.services.chat_hub import hub

log = logging.getLogger(__name__)

_last: dict[tuple[int, int], float] = {}  # (user id, channel id) -> when we last passed a signal on
FORGET_AFTER = 300.0  # seconds: older entries are dropped, so the table stays small
SLACK = 0.5  # seconds: a page's timer firing a little early is still fine


def _too_soon(user_id: int, channel_id: int, now: float) -> bool:
    key = (user_id, channel_id)
    if now - _last.get(key, -1e9) < cfg().chat.typing_send_seconds - SLACK:
        return True
    _last[key] = now
    if len(_last) > 5000:  # tidy up now and then
        for k, at in list(_last.items()):
            if now - at > FORGET_AFTER:
                del _last[k]
    return False


async def typing(user_id: int, frame: dict) -> None:
    """Pass a typing signal on. Anything odd (not a number, not my chat, archived) is dropped quietly."""
    channel_id = frame.get("channel_id")
    if not isinstance(channel_id, int) or isinstance(channel_id, bool) or channel_id <= 0:
        return
    if _too_soon(user_id, channel_id, time.monotonic()):
        return
    try:
        async with AsyncSessionLocal() as db:
            archived = await db.scalar(
                select(ChatChannel.archived_at.is_not(None))
                .join(ChatMember, ChatMember.channel_id == ChatChannel.id)
                .where(ChatChannel.id == channel_id, ChatMember.user_id == user_id)
            )
            if archived is None or archived:  # not in that chat (or no such chat), or archived
                return
            members = (
                await db.scalars(select(ChatMember.user_id).where(ChatMember.channel_id == channel_id))
            ).all()
        others = [m for m in members if m != user_id]
        await hub.push(others, {"type": "typing", "channel_id": channel_id, "user_id": user_id})
    except Exception:
        log.warning("chat.typing_failed", extra={"user": user_id}, exc_info=True)
