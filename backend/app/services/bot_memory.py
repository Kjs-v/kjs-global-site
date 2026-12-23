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
    r"@\w|\b(?:passwords?|passcodes?|pwd|otps?|aadhaar|salar\w*|wages?|income|ctc|sick\w*|ill|illness\w*|fever\w*|"
    r"disease\w*|medic\w*|doctors?|hospital\w*|pregnan\w*|surger\w*|health\w*|diabet\w*|cancer|allerg\w*|depress\w*|"
    r"anxiety)\b|\bmy\s+(?:pay|pin|pan)\b(?!\s+india)|\b(?:pay|pin|pan)\s*(?:is|no|number|card|:|=)",  # "pin urgent ones" is fine
    re.IGNORECASE,
)
DATES = re.compile(r"(?<!\d)(?:\d{4}-\d\d-\d\d|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[.:]\d\d)(?!\d)")
PHONE = re.compile(r"(?:\d[\s().+-]*){10,}")
# Secrets, written with or without "is". The part in the first group stays, the rest is hidden
_IS = r"(?:(?:no|number|is)\b\W{0,3}){0,3}"
SECRETS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        # "password is tiger": whatever follows, up to the end of the sentence
        r"(\b(?:passwords?|passcodes?|pwd|otps?|pin)\s*(?:is\b|are\b|was\b|:|=))\s*(?:[^\n.;,]|[.;,](?=\S))+",
        # "password Kjs@123", not "password reset": it has a digit or a sign
        r"(\b(?:passwords?|passcodes?|pwd)\b\W{0,3})(?=\S*[\d@#$%&*_])\S{4,}",
        rf"(\b(?:pin|otps?(?:\s+code)?)\b\W{{0,3}}{_IS})\d{{4,8}}\b",  # not "PIN code 400001", an area
        r"(\bcvv\b\W{0,3})\d{3,4}\b",
        r"()\b[a-z]{5}\d{4}[a-z]\b",  # a PAN; inside a GST number it is the company's, and stays
        rf"(\b(?:aadhaar|aadhar|adhaar|cards?)\b\W{{0,3}}{_IS})\d(?:[\s-]?\d){{11,18}}\b",
        r"()(?<![\d+])\d{4}([ -])\d{4}\2\d{4}(?:\2\d{4})?(?!\d)",  # Aadhaar or card, in groups of four
    )
]


def private(note: str) -> bool:
    return bool(
        PRIVATE.search(note) or PHONE.search(DATES.sub("x", note)) or any(p.search(note) for p in SECRETS)
    )


def without_secrets(text: str) -> str:
    """Text of an earlier question as it goes to the AI again: "my PIN 4321" without the 4321."""
    for p in SECRETS:
        text = p.sub(lambda m: f"{m[1].rstrip()} (hidden)".lstrip(), text)
    return text


async def get(db: AsyncSession, user_id: int) -> tuple[str | None, list[tuple[int, str]]]:
    """(mode, notes as (number, text))"""
    row = await db.get(BotPerson, user_id)
    return (row.mode, [(n, text) for n, text in row.notes]) if row else (None, [])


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
    if private(note):
        return "I don't keep passwords, PINs, PAN or card numbers, phone numbers, emails, pay or anything about health."
    row = await _locked(db, u.id)
    if note.casefold() in (text.casefold() for _, text in row.notes):
        return f"I already remember that: {note}"
    if len(row.notes) >= cfg().bot.memory_max:
        return f"I can keep {cfg().bot.memory_max} notes. Forget one first: /memory shows them."
    number = row.next_note
    row.notes, row.next_note = [*row.notes, [number, note]], number + 1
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
            *(f"{n}. {text}" for n, text in notes),
        ]
        lines.append("To remove one: /forget and its number. All of it: /forget all.")
    else:
        lines.append("I have no notes about you.")
    return "\n".join(lines)


async def forget(db: AsyncSession, u: User, now: datetime, numbers: list[int]) -> str:
    if not numbers:  # the AI could not tell which: never a guess
        return "Which one? /memory shows the numbers. For everything, type /forget all."
    row = await _locked(db, u.id)
    gone = [text for n, text in row.notes if n in numbers]
    if not gone:
        return "I have no note with that number. /memory shows them."
    row.notes = [x for x in row.notes if x[0] not in numbers]
    await db.commit()
    return "Forgotten: " + "; ".join(gone)


async def forget_all(db: AsyncSession, u: User) -> str:
    """Only when typed: /forget all. The empty row stays, so a save at the same moment finds it."""
    row = await _locked(db, u.id)
    row.mode, row.notes = None, []
    await db.commit()
    return "Done. I forgot everything I kept about you."


class Mode(BaseModel):
    mode: Literal["do", "show"]


class Note(BaseModel):
    note: str = Field(max_length=2000, description="One short sentence in the person's words")


class NoteNumbers(BaseModel):
    numbers: list[Annotated[int, Field(ge=1, le=2_000_000_000)]] = Field(
        max_length=50, description="The notes' numbers; empty for everything, or if it is not clear which"
    )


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
    "forget": Action("Deletes notes about the person", forget, takes=NoteNumbers),
}


async def command(db: AsyncSession, u: User, now: datetime, word: str, rest: str) -> str:
    rest = rest.strip().lower()
    if word == "/preference" and rest in MODES:
        return await set_mode(db, u, now, rest)
    if word == "/forget":
        if rest == "all":
            return await forget_all(db, u)
        ok = rest.isascii() and rest.isdigit() and 0 < len(rest) < 10
        return await forget(db, u, now, [int(rest)] if ok else [])
    if word == "/preference":
        mode = (await get(db, u.id))[0]
        return (f"I {MODES[mode]}. " if mode else "You haven't chosen yet. ") + HOW
    return await listed(db, u, now)


# What the AI is told later of these: not the note itself, it may have been refused
FOR_AI = {
    "remember": "Answered: saved, or the person was told why not.",
    "forget": "Answered. Without a number, the person was asked which one.",
    "set_preference": "Saved.",
}


def for_history(name: str, values: dict) -> list:
    return [name, {"note": "(not repeated)"} if name == "remember" else values, FOR_AI[name]]


COMMANDS = ("/preference", "/memory", "/forget")
