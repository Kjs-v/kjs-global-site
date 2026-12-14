"""KJS Chat: emoji reactions on messages (migration 0062).

1. Anyone in the chat may react to any message in it (not a deleted one, not in an archived chat). Not in the
   chat = 404, the same as a message that doesn't exist.
2. Adding an emoji you already added, or removing one you didn't, changes nothing and sends no event.
3. Shown as [{emoji, user_ids}], oldest emoji first; the page turns user ids into names and "mine".
4. A `reaction` event {channel_id, message_id, reactions} goes to everyone in the chat after the commit.
"""

import unicodedata

from sqlalchemy import and_, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.rate_limit import chat_reaction_limiter
from app.models.chat import ChatChannel, ChatMember, ChatMessage, ChatReaction
from app.models.user import User
from app.services.chat_hub import hub

EMOJI_MAX = 16  # characters: the column size (a family or a flag is several characters)


def _hidden(c: str) -> bool:
    """An invisible or control character (zero-width space, right-to-left override...): it would show as an empty
    or garbled chip. Allowed: the zero-width joiner (families) and the tag characters (the England flag)."""
    if c == "\u200d" or 0xE0020 <= ord(c) <= 0xE007F:
        return False
    return unicodedata.category(c) in {"Cc", "Cf", "Co", "Cs", "Zl", "Zp", "Zs"}


def clean_emoji(raw: str) -> str:
    """One emoji (or an emoji sequence: skin tone, flag, family). No letters, digits or spaces, so it can't carry
    text; at least one character from the emoji ranges. Refused with 422 otherwise."""
    e = raw.strip()
    ok = (
        0 < len(e) <= EMOJI_MAX
        and not any(c.isspace() or c.isalnum() or ord(c) < 0xA9 or _hidden(c) for c in e)
        and any(ord(c) >= 0x2000 for c in e)
        and any(unicodedata.category(c) == "So" for c in e)  # at least one real symbol, not only joiners
    )
    if not ok:
        raise AppError(422, "bad_emoji", "Pick an emoji.")
    return e


async def _message_in_my_chat(
    db: AsyncSession, user: User, message_id: int
) -> tuple[ChatMessage, ChatChannel]:
    row = (
        await db.execute(
            select(ChatMessage, ChatChannel)
            .join(ChatChannel, ChatChannel.id == ChatMessage.channel_id)
            .join(ChatMember, and_(ChatMember.channel_id == ChatChannel.id, ChatMember.user_id == user.id))
            .where(ChatMessage.id == message_id)
        )
    ).first()
    if row is None:
        raise AppError(404, "not_found", "Message not found.")
    m, ch = row[0], row[1]
    if ch.archived_at is not None:
        raise AppError(409, "archived", "This chat is archived. It can be read but not changed.")
    if m.deleted_at is not None:
        raise AppError(409, "deleted", "This message was deleted.")
    return m, ch


async def of_messages(db: AsyncSession, message_ids: list[int]) -> dict[int, list[dict]]:
    """message id -> [{emoji, user_ids}], each emoji in the order it was first added. One query."""
    out: dict[int, list[dict]] = {}
    if not message_ids:
        return out
    rows = await db.execute(
        select(ChatReaction.message_id, ChatReaction.emoji, ChatReaction.user_id)
        .where(ChatReaction.message_id.in_(message_ids))
        .order_by(ChatReaction.id)
    )
    for mid, emoji, uid in rows.all():
        groups = out.setdefault(mid, [])
        group = next((g for g in groups if g["emoji"] == emoji), None)
        if group is None:
            groups.append({"emoji": emoji, "user_ids": [uid]})
        else:
            group["user_ids"].append(uid)
    return out


async def attach(db: AsyncSession, messages: list[dict]) -> list[dict]:
    """Add `reactions` to messages from chat_service (a deleted message shows none)."""
    found = await of_messages(db, [m["id"] for m in messages if not m["deleted"]])
    return [m | {"reactions": found.get(m["id"], [])} for m in messages]


async def _push(db: AsyncSession, ch: ChatChannel, message_id: int) -> list[dict]:
    reactions = (await of_messages(db, [message_id])).get(message_id, [])
    members = (await db.scalars(select(ChatMember.user_id).where(ChatMember.channel_id == ch.id))).all()
    await hub.push(
        members, {"type": "reaction", "channel_id": ch.id, "message_id": message_id, "reactions": reactions}
    )
    return reactions


async def add(db: AsyncSession, user: User, message_id: int, raw_emoji: str) -> list[dict]:
    emoji = clean_emoji(raw_emoji)
    m, ch = await _message_in_my_chat(db, user, message_id)
    chat_reaction_limiter.check(f"user:{user.id}", "You're reacting too fast. Wait a moment and try again.")
    kinds = set(
        (await db.scalars(select(ChatReaction.emoji).where(ChatReaction.message_id == m.id).distinct())).all()
    )
    if emoji not in kinds and len(kinds) >= cfg().chat.reaction_kinds_max:
        raise AppError(
            409, "too_many_reactions", "This message has as many different reactions as it can take."
        )
    added = await db.execute(
        insert(ChatReaction)
        .values(message_id=m.id, user_id=user.id, emoji=emoji)
        .on_conflict_do_nothing(constraint="uq_chat_reactions_message_user_emoji")  # two clicks at once
        .returning(ChatReaction.id)
    )
    changed = added.first() is not None
    await db.commit()
    if changed:
        return await _push(db, ch, m.id)
    return (await of_messages(db, [m.id])).get(m.id, [])


async def remove(db: AsyncSession, user: User, message_id: int, raw_emoji: str) -> list[dict]:
    emoji = clean_emoji(raw_emoji)
    m, ch = await _message_in_my_chat(db, user, message_id)
    chat_reaction_limiter.check(f"user:{user.id}", "You're reacting too fast. Wait a moment and try again.")
    gone = await db.execute(
        delete(ChatReaction)
        .where(ChatReaction.message_id == m.id, ChatReaction.user_id == user.id, ChatReaction.emoji == emoji)
        .returning(ChatReaction.id)
    )
    changed = gone.first() is not None
    await db.commit()
    if changed:
        return await _push(db, ch, m.id)
    return (await of_messages(db, [m.id])).get(m.id, [])
