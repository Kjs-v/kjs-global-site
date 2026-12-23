"""What KJS Bot keeps about a person: "do it for me" or "show me", and short notes on how they work.

1. The person changes it by telling the bot (the actions below), or with /preference, /memory and /forget (also when
   the AI is off). These save at once, without a card: they change nothing in the portal, and each can be undone.
2. The notes go to the AI with every question, so what must not go there is refused here as well as in its rules:
   passwords, phone numbers, emails, health.
3. Notes stay after the chat is deleted (bot.ini keep_days), until the person has them forgotten."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.models.bot_person import BotPerson
from app.models.user import User
from app.services.bot_action import Action

NOTE_MAX = 200  # characters
MODES = {
    "do": "do it for you: I prepare a card and you press Confirm",
    "show": "show you how: I fill in the real form step by step and you send it",
}
HOW = 'To change it: "/preference do" or "/preference show", or just tell me.'
PRIVATE = re.compile(
    r"@\w|(?:\d[\s().-]*){6,}|\b(password|passcode|otp|pin|aadhaar|pan|salary|sick|ill|illness|fever|disease|medical|"
    r"medicine|doctor|hospital|pregnant|pregnancy|surgery|health)\b",
    re.IGNORECASE,
)


async def get(db: AsyncSession, user_id: int) -> tuple[str | None, list[str]]:
    """(mode, notes)"""
    row = await db.get(BotPerson, user_id)
    return (row.mode, list(row.notes)) if row else (None, [])


async def _locked(db: AsyncSession, user_id: int) -> BotPerson:
    """The person's row, made if needed, locked: two tabs can't lose each other's note."""
    await db.execute(pg_insert(BotPerson).values(user_id=user_id).on_conflict_do_nothing())
    return await db.scalar(
        select(BotPerson)
        .where(BotPerson.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def picked(db: AsyncSession, user_id: int, mode: str) -> None:
    """The button pressed on the first card is the answer to "do it, or show you how?". In the caller's transaction;
    a choice made meanwhile stays."""
    row = await _locked(db, user_id)
    row.mode = row.mode or mode


async def set_mode(db: AsyncSession, u: User, now: datetime, mode: str) -> str:
    row = await _locked(db, u.id)
    row.mode = mode
    await db.commit()
    return f"Saved. From now on I {MODES[mode]}. {HOW}"


async def remember(db: AsyncSession, u: User, now: datetime, note: str) -> str:
    note = " ".join(note.replace("\x00", "").split())
    if not note:
        return "What should I remember?"
    if len(note) > NOTE_MAX:
        return f"Keep it under {NOTE_MAX} characters and I'll remember it."
    if PRIVATE.search(note):
        return "I don't keep passwords, phone numbers, emails, pay or anything about health."
    row = await _locked(db, u.id)
    if note.casefold() in (n.casefold() for n in row.notes):
        return f"I already remember that: {note}"
    if len(row.notes) >= cfg().bot.memory_max:
        return f"I can keep {cfg().bot.memory_max} notes. Forget one first: /memory shows them."
    row.notes = [*row.notes, note]
    number = len(row.notes)
    await db.commit()
    return f"I'll remember: {note}\nTo undo: /forget {number}"


async def listed(db: AsyncSession, u: User, now: datetime) -> str:
    mode, notes = await get(db, u.id)
    lines = [
        f"You like me to {MODES[mode]}."
        if mode
        else "You haven't chosen yet: do it for you, or show you how."
    ]
    if notes:
        lines += [
            "What I remember about you (only you can see this):",
            *(f"{i}. {n}" for i, n in enumerate(notes, 1)),
        ]
        lines.append("To remove one: /forget 1. All of it: /forget all.")
    else:
        lines.append("I have no notes about you.")
    return "\n".join(lines)


async def forget(db: AsyncSession, u: User, now: datetime, number: int) -> str:
    """number 0: everything, the preference too."""
    row = await _locked(db, u.id)
    if number == 0:
        await db.delete(row)
        await db.commit()
        return "Done. I forgot everything I kept about you."
    if not 1 <= number <= len(row.notes):
        return "I have no note with that number. /memory shows them."
    gone = row.notes[number - 1]
    row.notes = [n for i, n in enumerate(row.notes, 1) if i != number]
    await db.commit()
    return f"Forgotten: {gone}"


class Mode(BaseModel):
    mode: Literal["do", "show"]


class Note(BaseModel):
    note: str = Field(max_length=2000, description="One short sentence in the person's words")


class NoteNumber(BaseModel):
    number: Annotated[int, Field(ge=0, le=1000, description="The note's number; 0 only for everything")]


MEMORY: dict[str, Action] = {
    "my_notes": Action("what you remember about the person, and their do-it or show-me choice", listed),
    "set_preference": Action(
        "Saves how the person wants changes done from now on: do = you prepare it and they confirm, show = they are "
        "shown the form step by step. Not for a single time",
        set_mode,
        takes=Mode,
    ),
    "remember": Action(
        "Saves a note about how this person works or likes your answers, when they ask you to remember it or say it is "
        "always so. Only about themselves: for anything about a colleague, a customer, health, leave or passwords "
        "do not call it, say you only keep notes about how they work",
        remember,
        takes=Note,
    ),
    "forget": Action("Deletes one of the notes about the person, or all", forget, takes=NoteNumber),
}


async def command(db: AsyncSession, u: User, now: datetime, word: str, rest: str) -> str:
    rest = rest.strip().lower()
    if word == "/preference" and rest in MODES:
        return await set_mode(db, u, now, rest)
    if word == "/forget":
        if rest == "all":
            return await forget(db, u, now, 0)
        ok = rest.isascii() and rest.isdigit() and 0 < len(rest) < 5 and int(rest) > 0
        return await forget(db, u, now, int(rest)) if ok else "Say which: /forget 1, or /forget all."
    if word == "/preference":
        mode = (await get(db, u.id))[0]
        return (f"I {MODES[mode]}. " if mode else "You haven't chosen yet. ") + HOW
    return await listed(db, u, now)


COMMANDS = ("/preference", "/memory", "/forget")
