"""KJS Bot's Confirm card: a bot message whose meta["card"] holds what would be saved. Nothing is saved before Confirm.

States: pending -> saving -> done | failed | unsure; or pending -> cancelled | replaced | expired. "saving" is committed
BEFORE the change runs, so two clicks, two tabs or a retry can never save it twice. If the server stops in between, the
card stays on "saving" and says to look at the page first."""

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.chat import ChatChannel, ChatMember, ChatMessage
from app.models.user import User
from app.services.bot_action import Card
from app.services.bot_changes import CHANGES
from app.services.bot_commands import NOT_FOR_YOU
from app.services.bot_service import message_out
from app.services.chat_service import _push

log = logging.getLogger(__name__)
CARD = "bot.card"
NOTES = {
    "saving": "Saving. If this stays, look at the page before asking again.",
    "cancelled": "Cancelled. Nothing was saved.",
    "replaced": "Replaced by the newer card below. Nothing was saved.",
    "expired": "This card is too old. Nothing was saved: ask me again.",
    "unsure": "Something went wrong. Look at the page before asking again: it may have been saved.",
}
# What the AI is told of a card in its history
FOR_AI = {
    "pending": "Card shown. Not confirmed yet, nothing saved.",
    "done": "The person pressed Confirm: saved.",
    "failed": "The person pressed Confirm, but the portal refused it: nothing saved.",
    "unsure": "Saving went wrong: unknown if it was saved.",
    "saving": "The person pressed Confirm: being saved.",
}


def for_ai(meta: dict) -> str:
    return FOR_AI.get(meta["card"]["state"], "The card was not confirmed. Nothing saved.")


def text_of(c: Card) -> str:
    return "\n".join([c.title, *(f"{label}: {value}" for label, value in c.rows)])


def meta_of(name: str, c: Card, correction: bool) -> dict:
    return {
        "kind": CARD,
        "card": {"action": name, "values": c.values, "state": "pending", "correction": correction},
    }


def _set(m: ChatMessage, state: str, note: str = "", link: str = "") -> None:
    card = m.meta["card"] | {"state": state, "note": note or NOTES.get(state, "")}
    m.meta = m.meta | {"card": card} | ({"link": link} if link else {})


def _cards(channel_id: int, action: str):
    return (
        select(ChatMessage)
        .where(
            ChatMessage.channel_id == channel_id,
            ChatMessage.sender_id.is_(None),
            ChatMessage.meta["card"]["action"].astext == action,
        )
        .order_by(ChatMessage.id.desc())
        .limit(1)
    )


async def already_saved(db: AsyncSession, channel_id: int, action: str) -> bool:
    """Was the newest card of this kind confirmed? Then "make it High" must not offer a second one."""
    last = await db.scalar(_cards(channel_id, action))
    return last is not None and last.meta["card"]["state"] in ("saving", "done", "unsure")


async def replace_older(db: AsyncSession, channel_id: int, new: ChatMessage) -> list[ChatMessage]:
    """The person corrected a card ("make it High"): the newest waiting one of this kind can't be confirmed any more.
    Only that one: others are separate requests. Only of an earlier question (two tabs: the answers can come in another
    order). In the caller's transaction."""
    if not new.meta["card"]["correction"]:
        return []
    old = await db.scalar(
        _cards(channel_id, new.meta["card"]["action"])
        .where(
            ChatMessage.id != new.id,
            ChatMessage.meta["to"].as_integer() < new.meta["to"],
            ChatMessage.meta["card"]["state"].astext == "pending",
        )
        .with_for_update()
    )
    if old is None:
        return []
    _set(old, "replaced")
    return [old]


async def _mine(db: AsyncSession, user_id: int, message_id: int) -> ChatMessage:
    """The card, locked; 404 for anything that is not a card in this person's own bot chat."""
    m = await db.scalar(
        select(ChatMessage)
        .join(ChatChannel, ChatChannel.id == ChatMessage.channel_id)
        .join(ChatMember, ChatMember.channel_id == ChatChannel.id)
        .where(
            ChatMessage.id == message_id,
            ChatMessage.sender_id.is_(None),
            ChatMessage.deleted_at.is_(None),
            ChatChannel.kind == "bot",
            ChatMember.user_id == user_id,
        )
        .with_for_update(of=ChatMessage)
        .execution_options(populate_existing=True)
    )
    if m is None or "card" not in (m.meta or {}):
        raise AppError(404, "not_found", "This card doesn't exist any more.")
    return m


async def _finish(user_id: int, message_id: int, state: str, note: str = "", link: str = "") -> dict:
    async with AsyncSessionLocal() as db:
        m = await _mine(db, user_id, message_id)
        _set(m, state, note, link)
        await db.commit()
        return await _told(db, m)


async def _told(db: AsyncSession, m: ChatMessage) -> dict:
    out = message_out(m)
    await _push(
        db, m.channel_id, {"type": "message.edited", "message": out}
    )  # other tabs, and the other view
    return out


async def decide(user_id: int, message_id: int, yes: bool, now: datetime) -> dict:
    """Confirm or Cancel. A card already decided (a second click) comes back as it is. Own sessions: the claim is
    committed before the change starts its own transaction."""
    async with AsyncSessionLocal() as db:
        m = await _mine(db, user_id, message_id)
        card = m.meta["card"]
        if card["state"] != "pending":
            return message_out(m)
        if m.created_at < now - timedelta(minutes=cfg().bot.card_minutes):
            _set(m, "expired")
        else:
            _set(m, "saving" if yes else "cancelled")
        claimed = m.meta["card"]["state"] == "saving"
        await db.commit()
        if not claimed:
            return await _told(db, m)
    try:
        async with AsyncSessionLocal() as db:
            u = await db.get(User, user_id)  # as they are now: rights may have changed since the card
            action = CHANGES.get(card["action"])
            if u is None or u.status != "active" or action is None or not action.allowed(u):
                raise AppError(403, "forbidden", NOT_FOR_YOU)
            note, link = await action.save(db, u, card["values"])
    except AppError as e:
        return await _finish(user_id, message_id, "failed", f"Not saved: {e.message}")
    except Exception:
        log.exception("bot_cards.save_failed", extra={"action": card["action"]})
        return await _finish(user_id, message_id, "unsure")
    return await _finish(user_id, message_id, "done", note, link)
