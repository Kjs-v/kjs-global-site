"""KJS Chat. Any logged-in staff member; every route checks that you are in the chat (else 404).
Rules live in app/services/chat_service.py."""

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, StrictBool, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, origin_allowed, ws_user
from app.core.errors import AppError
from app.core.modules import area, visible_by_id
from app.models.user import User
from app.services import (
    bot_cards,
    bot_service,
    chat_hub,
    chat_messages,
    chat_people,
    chat_reactions,
    chat_service,
    chat_sidebar,
    chat_typing,
)
from app.services.auth import profile as profile_service

log = logging.getLogger(__name__)
router = APIRouter()
# The live connection, on its own router: the "chat" area switch (config/modules.ini) is a route
# dependency that needs a Request, which a WebSocket isn't, so chat_socket checks the area itself.
ws_router = APIRouter()


class ChannelIn(BaseModel):
    kind: Literal["channel", "group"] = "channel"  # DMs are opened with POST /chat/dm/{user_id}
    name: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=500)
    is_private: bool = False
    member_ids: list[int] = Field(default_factory=list, max_length=200)


class ChannelPatch(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    archived: bool | None = None


class MessageIn(BaseModel):
    body: str = Field(default="", max_length=20000)  # plain text; never shown as HTML. Empty only with files
    mention_ids: list[int] = Field(default_factory=list, max_length=50)
    file_ids: list[int] = Field(
        default_factory=list, max_length=20
    )  # sending only (chat_files.py); edits ignore it

    @field_validator("body")
    @classmethod
    def body_max(cls, v: str) -> str:
        limit = cfg().chat.body_max  # config/chat.ini, read now so a change applies live
        if len(v) > limit:
            raise ValueError(f"A message can be at most {limit} characters.")
        return v


class ReadIn(BaseModel):
    message_id: int | None = None  # empty = everything up to the newest


class MembersIn(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=200)


class ReactionIn(BaseModel):
    emoji: str = Field(min_length=1, max_length=chat_reactions.EMOJI_MAX)


@router.get("/channels")
async def my_channels(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await chat_sidebar.with_last_message(db, await chat_service.my_channels(db, user))


@router.get("/people/{user_id}")
async def person(user_id: int, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """A colleague's work details for the profile panel (chat_people.py says exactly which)."""
    return await chat_people.profile(db, user_id)


@router.get("/photos")
async def photos(_: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """{user id: photo file id} for the round icons. Every staff member may already open profile photos."""
    return {"photos": await profile_service.photo_ids(db)}


@router.get("/presence")
async def presence(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Who is online, on a break or offline, among the people who share a chat with me (chat_sidebar.py)."""
    return await chat_sidebar.presence(db, user)


@router.post("/channels", status_code=201)
async def create_channel(
    data: ChannelIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await chat_service.create_channel(
        db,
        user,
        kind=data.kind,
        name=data.name,
        description=data.description,
        is_private=data.is_private,
        member_ids=data.member_ids,
    )


@router.get("/channels/{channel_id}")
async def get_channel(
    channel_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await chat_service.get_channel(db, user, channel_id)


@router.patch("/channels/{channel_id}")
async def update_channel(
    channel_id: int,
    data: ChannelPatch,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    # Leaving a field out = don't change it; null counts as left out.
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    return await chat_service.update_channel(db, user, channel_id, changes)


@router.post("/dm/{user_id}")
async def open_dm(user_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await chat_service.open_dm(db, user, user_id)


@router.post("/bot", dependencies=area("bot"))
async def open_bot(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """My own KJS Bot chat, made the first time (the bot button on every portal page)."""
    return await bot_service.open_chat(db, user)


class CardIn(BaseModel):
    confirm: StrictBool  # false = Cancel
    # "Show me": the page fills in the real form; nothing is saved here. Any text the page makes up for its click: it
    # comes back in the card, so only the tab whose click counted opens the form (a retry sends the same one)
    show: str = Field("", max_length=40, pattern=r"^[\w.-]*$")


@router.post("/bot/cards/{message_id}", dependencies=area("bot"))
async def decide_card(
    message_id: Annotated[int, Path(ge=1, le=2**31 - 1)],
    data: CardIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Confirm or Cancel on a KJS Bot card (its own database sessions: bot_cards.py). Returns the message as it is now."""
    user_id = user.id
    await (
        db.commit()
    )  # this connection goes back: decide() opens its own, and many clicks must not wait for each other
    return await bot_cards.decide(
        user_id, message_id, data.confirm, datetime.now(timezone.utc), show=data.show
    )


@router.post("/channels/{channel_id}/members")
async def add_members(
    channel_id: int, data: MembersIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await chat_service.add_members(db, user, channel_id, data.user_ids)


@router.delete("/channels/{channel_id}/members/{user_id}", status_code=204)
async def remove_member(
    channel_id: int, user_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    """Remove someone (owner only), or leave the chat (user_id = your own id)."""
    await chat_service.remove_member(db, user, channel_id, user_id)


# ---------- Messages ----------
@router.get("/unread")
async def unread_total(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """The number on the sidebar's Chat entry (muted chats don't count)."""
    return {"total": await chat_service.unread_total(db, user)}


@router.get("/channels/{channel_id}/messages")
async def list_messages(
    channel_id: int,
    before: int | None = None,
    after: int | None = None,
    limit: int | None = Query(default=None, ge=1),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    page_max = cfg().chat.page_max  # config/chat.ini, read now (a Query bound would be fixed at start)
    if limit is None:  # not sent: 50, or less when chat.ini page_max is lower
        limit = min(50, page_max)
    elif limit > page_max:
        if after is None:
            raise AppError(422, "limit_too_big", f"Ask for at most {page_max} messages at a time.")
        # Catch-up after a dropped connection: a tab opened before page_max was lowered still asks for the
        # old number. Cap it (has_more tells the page to ask again) instead of losing the missed messages.
        limit = page_max
    page = await chat_messages.list_messages(db, user, channel_id, before=before, after=after, limit=limit)
    return page | {"messages": await chat_reactions.attach(db, page["messages"])}


@router.post("/channels/{channel_id}/messages", status_code=201)
async def send_message(
    channel_id: int, data: MessageIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await chat_messages.send_message(db, user, channel_id, data.body, data.mention_ids, data.file_ids)


@router.patch("/messages/{message_id}")
async def edit_message(
    message_id: int, data: MessageIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await chat_messages.edit_message(db, user, message_id, data.body, data.mention_ids)


@router.delete("/messages/{message_id}", status_code=204)
async def delete_message(
    message_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    await chat_messages.delete_message(db, user, message_id)


@router.post("/messages/{message_id}/reactions")
async def add_reaction(
    message_id: int, data: ReactionIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    """Add my emoji to a message (anyone in the chat). Adding it twice changes nothing."""
    return {"reactions": await chat_reactions.add(db, user, message_id, data.emoji)}


@router.delete("/messages/{message_id}/reactions")
async def remove_reaction(
    message_id: int,
    emoji: str = Query(min_length=1, max_length=chat_reactions.EMOJI_MAX),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Take my emoji off a message."""
    return {"reactions": await chat_reactions.remove(db, user, message_id, emoji)}


def _frame(msg: dict) -> dict | None:
    """A text frame from the page as JSON, or None (binary, too long, not JSON, not an object)."""
    text = msg.get("text")
    if not isinstance(text, str) or len(text) > 200:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


@router.post("/channels/{channel_id}/read", status_code=204)
async def mark_read(
    channel_id: int,
    data: ReadIn | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await chat_messages.mark_read(db, user, channel_id, data.message_id if data else None)


# ---------- Live push (day 3) ----------
@ws_router.websocket("/ws")
async def chat_socket(websocket: WebSocket):
    """One per open tab. Only pushes events (see chat_hub.py); sending uses the normal POST routes.
    1. Wrong Origin (another website): refused before it opens (the browser sees 403).
    2. Not logged in: opened, then closed with 4401 so the page knows to log in, not reconnect.
    3. Every PING_SECONDS, by the clock: check the session again (logout, expiry, disabled), then send
       a ping. By the clock, not "after PING_SECONDS of silence": otherwise a client that keeps sending
       something would never be re-checked and would keep getting messages after logout (PR #55 review).
    4. The page sends only typing signals ({"type": "typing", "channel_id": N}, chat_typing.py); messages use POST.
       More than MAX_TYPING_FRAMES typing signals, or MAX_FRAMES other frames, between two checks = something is
       wrong: closed."""
    if not origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=1008)
        return
    token = websocket.cookies.get(settings.SESSION_COOKIE_NAME)
    user_id = await ws_user(token)
    await websocket.accept()
    if user_id is None:
        await websocket.close(code=chat_hub.CLOSE_LOGGED_OUT)
        return
    if not await visible_by_id(user_id, "chat"):  # Chat switched off for this person (config/modules.ini)
        await websocket.close(code=chat_hub.CLOSE_MODULE_OFF)
        return

    first_tab = not chat_hub.hub.online(user_id)
    chat_hub.hub.add(user_id, websocket)
    if first_tab:
        await chat_sidebar.announce(user_id)  # the green dot, for the people I chat with
    try:
        await websocket.send_json({"type": "hello", "user_id": user_id})
        next_check = time.monotonic() + chat_hub.PING_SECONDS
        frames = 0  # unknown frames sent by the browser since the last check
        typing_frames = 0
        while True:
            left = next_check - time.monotonic()
            if left <= 0:
                if await ws_user(token) != user_id:
                    await websocket.close(code=chat_hub.CLOSE_LOGGED_OUT)
                    return
                if not await visible_by_id(user_id, "chat"):  # switched off while open
                    await websocket.close(code=chat_hub.CLOSE_MODULE_OFF)
                    return
                await websocket.send_json({"type": "ping"})
                next_check = time.monotonic() + chat_hub.PING_SECONDS
                frames = typing_frames = 0
                continue
            try:
                # receive(), not receive_text(): binary or odd frames must not crash the handler. Typing
                # signals are passed on; anything else only counts toward MAX_FRAMES.
                msg = await asyncio.wait_for(websocket.receive(), timeout=left)
            except asyncio.TimeoutError:
                continue  # time for the check (top of the loop)
            if msg["type"] == "websocket.disconnect":
                return
            frame = _frame(msg)
            if frame is not None and frame.get("type") == "typing":
                typing_frames += 1
                if typing_frames > chat_hub.MAX_TYPING_FRAMES:
                    log.warning("chat.socket_flood", extra={"user": user_id, "what": "typing"})
                    await websocket.close(code=1008)
                    return
                await chat_typing.typing(user_id, frame)
                continue
            frames += 1
            if frames > chat_hub.MAX_FRAMES:
                log.warning("chat.socket_flood", extra={"user": user_id})
                await websocket.close(code=1008)  # policy violation
                return
    except WebSocketDisconnect:
        pass
    except RuntimeError as e:
        # The hub already closed it (kick, or a failed push) while this loop was waiting: nothing to do.
        log.info("chat.socket_already_closed", extra={"user": user_id, "error": str(e)[:120]})
    finally:
        chat_hub.hub.remove(user_id, websocket)
        # My last tab closed: the grey dot. Not awaited (see announce_later): this handler may be cancelled now.
        if not chat_hub.hub.online(user_id):
            chat_sidebar.announce_later(user_id)
