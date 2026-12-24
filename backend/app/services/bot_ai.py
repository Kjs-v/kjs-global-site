"""KJS Bot understands plain sentences (module `bot_ai`, settings config/bot.ini ai_..., key STAFF_BOT_KEY).

1. The AI only picks an action from ACTIONS, and it is told only the ones this person may use. Our code runs it, with
   the person's rights read again at that moment. An action it invents, or one not in the person's list, is refused.
2. What goes to the AI: the question, the last few questions it took, and its own replies to them. Never the
   answers of actions or the copies of notifications (they name leads and colleagues): those are shown to the person
   straight from our data.
3. No key, switched off, over a limit, slow or down: the /commands still work, and the person is told so.
4. Counted in bot_usage before the call, so a limit also holds for calls that fail."""

import json
import logging
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.clock import local_day
from app.core.config import settings
from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.core.modules import visible
from app.models.bot_usage import BotUsage
from app.models.chat import ChatMessage
from app.models.user import User
from app.services import (
    bot_cards,
    bot_changes,
    bot_commands,
    bot_lookups,
    bot_memory,
    bot_secrets,
    bot_settings_service,
    llm,
    people_service,
)
from app.services.bot_action import Action, Ask
from app.services.bot_changes import CHANGES
from app.services.bot_memory import MEMORY
from app.services.bot_pages import OPEN_PAGE, Linked
from app.services.bot_prompt import system_prompt

log = logging.getLogger(__name__)
ANSWER = "bot.answer"  # from our data: never sent to the AI
AI_TEXT = "bot.ai"  # the AI's own words, or a fixed sentence of ours: no data in it
REFUSED = "bot.refused"  # the question was not taken (too long, over a limit): it is never sent to the AI later either
TEXT_MAX = 1500  # characters of an AI reply that are shown
DOWN = "I can't answer that right now. Try again in a minute, or type /help for the commands."
PART_DOWN = "I couldn't get one part of this. Try again in a minute, or open its page."
NOT_SURE = "I didn't get that. Try other words, or type /help for the commands."


# The person's own things need only their area. Those without values are offered together, as SHOW.
ACTIONS: dict[str, Action] = {
    "my_day": Action(
        "the person's day: shift times, punch-in time, hours worked today, tickets due by tonight, new leads",
        bot_commands._today,
    ),
    "my_tickets": Action(
        "the open tickets (their tasks and to-dos) assigned to the person, with deadlines, late ones marked",
        bot_commands._tickets,
        area="tickets",
    ),
    "my_new_leads": Action(
        "the new sales leads assigned to the person", bot_commands._leads, permission="leads.view"
    ),
    "my_leave": Action(
        "the person's own leave: days taken this year, requests waiting for approval, the next approved leave",
        bot_commands._leaves,
        area="attendance",
    ),
    "my_leave_balance": Action(
        "how many leave days the person has left, per type", bot_lookups.leave_left, area="leave"
    ),
    "my_hours_this_week": Action(
        "hours the person worked this week, day by day", bot_commands._hours, area="attendance"
    ),
    "holidays": Action("the next office holidays", bot_lookups.holidays, area="attendance"),
    "leave_to_approve": Action(
        "leave requests of others that wait for this person's approval",
        bot_lookups.leave_to_decide,
        area="attendance",
    ),
    "who_is_away": Action(
        "who is on leave, on a half day or not in today",
        bot_lookups.who_is_away,
        area="people",
        may=people_service.can_open,
    ),
    "ticket_details": Action(
        "Tickets by their numbers: status, severity, who has it, when it is due",
        bot_lookups.tickets,
        area="tickets",
        takes=bot_lookups.TicketNumbers,
    ),
    "open_page": OPEN_PAGE,  # for what it can not do itself
    **MEMORY,  # what the bot keeps about the person: saved at once, no card
    **CHANGES,  # these only prepare a card: bot_changes.py, bot_cards.py
}
SHOW = (
    "show"  # one function for all lookups without values: "my tickets and my leave" is then one call, not two
)
AT_ONCE = 10  # answers in one reply: all lookups there are, but no endless list of an AI gone wrong


def ready(u: User) -> bool:
    """May this person use the AI, is it set up, and not paused? The page asks too (auth.py), for its hints."""
    return bool(settings.STAFF_BOT_KEY) and visible(u, "bot_ai") and bot_settings_service.ai_on()


def actions_for(u: User) -> dict[str, Action]:
    return {name: a for name, a in ACTIONS.items() if a.allowed(u)}


def _params(a: Action, words: dict[str, list[str]]) -> dict:
    out = a.takes.model_json_schema()
    for p in (out, *out["properties"].values()):
        p.pop("title", None)  # only repeats the name, and every question pays for it
    for name, allowed in words.items():  # the portal's own lists (severities, leave types...)
        if allowed:
            p = out["properties"][name]
            p["enum"] = (
                [*allowed, ""] if p.get("default") == "" else allowed
            )  # optional: empty must be allowed
    return out


def tools_for(offered: dict[str, Action], words: dict[str, dict[str, list[str]]] | None = None) -> list[dict]:
    """The functions as the AI gets them. words: per action, the allowed words of a value."""
    plain = {n: a for n, a in offered.items() if a.takes is None}
    out = [
        {"name": n, "description": a.description, "parameters": _params(a, (words or {}).get(n, {}))}
        for n, a in offered.items()
        if a.takes
    ]
    if plain:
        what = {"type": "array", "items": {"type": "string", "enum": list(plain)}, "minItems": 1}
        about = "Shows the person one or more of: " + "; ".join(
            f"{n} = {a.description}" for n, a in plain.items()
        )
        params = {"type": "object", "properties": {"what": what}, "required": ["what"]}
        out.insert(0, {"name": SHOW, "description": about, "parameters": params})
    return out


def _no_nul(v):
    """Postgres can't store a NUL character, and these values are kept in the message."""
    if isinstance(v, str):
        return v.replace("\x00", "")
    if isinstance(v, dict):
        return {k: _no_nul(x) for k, x in v.items()}
    return [_no_nul(x) for x in v] if isinstance(v, list) else v


def _wanted(calls: list[tuple[str, dict]], offered: dict[str, Action]) -> list[tuple[str, dict]]:
    """[(action, its checked values)]: what the AI chose, without repeats and without anything not offered or with
    values that don't fit."""
    flat: list[tuple[str, dict]] = []
    for name, args in calls:
        args = _no_nul(args)
        what = args.get("what")
        flat += [(w, {}) for w in what] if name == SHOW and isinstance(what, list) else [(name, args)]
    out: list[tuple[str, dict]] = []
    for name, args in flat:
        action = offered.get(name) if isinstance(name, str) else None
        if action is None:
            log.warning("bot_ai.unknown_action", extra={"action": str(name)[:60]})
            continue
        try:
            values = action.takes.model_validate(args).model_dump(mode="json") if action.takes else {}
        except ValidationError:
            log.warning("bot_ai.bad_values", extra={"action": name})
            continue
        if (name, values) not in out:
            out.append((name, values))
    return out[:AT_ONCE]


async def _count(user_id: int, now: datetime) -> str | None:
    """Counts one question; the reason in words if a daily limit is reached (then nothing is counted).
    Its own short session, so the count stays whatever happens next."""
    c, day = bot_settings_service.current(), local_day(now)
    async with AsyncSessionLocal() as db:
        total = await db.scalar(select(func.coalesce(func.sum(BotUsage.calls), 0)).where(BotUsage.day == day))
        if total >= c["total"]:
            log.warning("bot_ai.total_limit", extra={"limit": c["total"]})
            return "The bot has reached its limit for today. The commands still work: type /help."
        # One statement: two questions at the same moment can't both take the last place
        counted = await db.scalar(
            pg_insert(BotUsage)
            .values(day=day, user_id=user_id, calls=1)
            .on_conflict_do_update(
                index_elements=[BotUsage.day, BotUsage.user_id],
                set_={"calls": BotUsage.calls + 1},
                where=BotUsage.calls < c["per_person"],
            )
            .returning(BotUsage.calls)
        )
        await db.commit()
    if counted is None:
        return f"You have asked {c['per_person']} questions today, the daily limit. The commands still work: type /help."
    return None


async def _note(user_id: int, now: datetime, **add: int) -> None:
    """Adds to today's row (failed, tokens). Only for the usage figures: a failure here never costs the answer."""
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(BotUsage)
                .where(BotUsage.day == local_day(now), BotUsage.user_id == user_id)
                .values({getattr(BotUsage, k): getattr(BotUsage, k) + v for k, v in add.items()})
            )
            await db.commit()
    except Exception:
        log.exception("bot_ai.usage_failed")


async def _history(chat_id: int, user_id: int, now: datetime) -> list[dict]:
    """The last questions the AI took, each with what came back, oldest first. Found through the replies (meta "to"),
    so a line it never took is never sent: typed before the AI was on, a /command, too long, or over a limit.
    An answer from our data goes only as "shown to the person"."""
    c = cfg().bot
    if not c.ai_history:
        return []
    async with AsyncSessionLocal() as db:
        replies = (
            await db.execute(
                select(ChatMessage.body, ChatMessage.meta)
                .where(
                    ChatMessage.channel_id == chat_id,
                    ChatMessage.sender_id.is_(None),
                    ChatMessage.created_at > now - timedelta(minutes=c.ai_history_minutes),
                    ChatMessage.meta["to"].astext.is_not(None),
                    ChatMessage.meta["kind"].astext != REFUSED,
                )
                .order_by(ChatMessage.id.desc())
                .limit(c.ai_history)
            )
        ).all()
        asked = {
            m.id: m.body
            for m in await db.scalars(
                select(ChatMessage).where(
                    ChatMessage.id.in_([meta["to"] for _, meta in replies]),
                    ChatMessage.sender_id == user_id,
                    ChatMessage.deleted_at.is_(None),
                )
            )
        }
    calls = [args for _, meta in replies for _, args, *_ in meta.get("calls", [])]
    known = bot_secrets.known_in([*asked.values(), *(body for body, _ in replies)], calls)
    out: list[dict] = []
    for body, meta in reversed(replies):
        if meta["to"] not in asked or (
            meta["kind"] != AI_TEXT and "calls" not in meta
        ):  # deleted, or an older reply
            continue
        out.append({"role": "user", "content": bot_secrets.without_secrets(asked[meta["to"]], known)})
        if meta["kind"] == AI_TEXT:
            out.append({"role": "assistant", "content": bot_secrets.without_secrets(body, known)})
            continue
        # The actions and their values come from the person's own words; what came back is only described
        for i, (name, args, *said) in enumerate(meta["calls"]):
            call_id = f"call_{meta['to']}_{i}"
            fn = {"name": name, "arguments": json.dumps(bot_secrets.hide(args, known))}
            result = said[0] if said else bot_cards.for_ai(meta) if "card" in meta else "Shown to the person."
            out.append(
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"id": call_id, "type": "function", "function": fn}],
                }
            )
            out.append({"role": "tool", "tool_call_id": call_id, "content": result})
    return out


async def reply(user_id: int, chat_id: int, message_id: int, text: str, now: datetime) -> tuple[str, dict]:
    """(the answer, its meta) to a plain sentence already saved as message_id. Never raises: the question is saved, so
    the person always gets an answer. Uses its own sessions: none is held open while waiting for the AI."""
    try:
        out, meta = await _reply(user_id, chat_id, text, now)
    except llm.LLMUnavailable:
        await _note(user_id, now, failed=1)
        out, meta = DOWN, {"kind": AI_TEXT}
    except Exception:
        log.exception("bot_ai.failed")
        out, meta = DOWN, {"kind": AI_TEXT}
    return out, meta | {"to": message_id}


async def _reply(user_id: int, chat_id: int, text: str, now: datetime) -> tuple[str, dict]:
    c = cfg().bot
    if len(text) > c.ai_question_max:
        return f"That is too long for me. Keep it under {c.ai_question_max} characters.", {"kind": REFUSED}
    if refused := await _count(user_id, now):
        return refused, {"kind": REFUSED}
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        offered = actions_for(u)
        words = {n: await a.words(db, u) for n, a in offered.items() if a.words}
        notes = (await bot_memory.get(db, user_id))[1]
        await db.commit()  # the ticket settings row, if this was the first time it was read
    picked = await llm.pick(
        system_prompt(now, [n for n, a in offered.items() if a.prepare], notes),
        [*await _history(chat_id, user_id, now), {"role": "user", "content": text}],
        tools_for(offered, words),
        key=settings.STAFF_BOT_KEY,
        model=settings.STAFF_BOT_MODEL,
        max_tokens=c.ai_max_tokens,
        timeout_seconds=c.ai_timeout_seconds,
    )
    await _note(user_id, now, tokens=picked.tokens)
    if not picked.calls:
        said = await bot_secrets.for_person(chat_id, picked.text.replace("\x00", ""))
        return said[:TEXT_MAX] or NOT_SURE, {"kind": AI_TEXT}
    wanted = _wanted(picked.calls, offered)
    if not wanted:
        return NOT_SURE, {"kind": AI_TEXT}
    change = next(((n, v) for n, v in wanted if offered[n].prepare), None)
    if change:
        # "From now on show me, and raise a ticket": the choice first, so the card already follows it
        first = [w for w in wanted if w[0] in bot_memory.FOR_AI]
        parts, calls, _ = await _look(user_id, first, offered, now)
        text, meta = await _prepare(user_id, chat_id, *change, more=len(wanted) > len(first) + 1)
        if "calls" in meta:
            meta["calls"] = calls + meta["calls"]
        return "\n\n".join([*parts, text]), meta
    parts, calls, broken = await _look(user_id, wanted, offered, now)
    if len(broken) == len(wanted):
        return DOWN, {"kind": AI_TEXT}
    links = list(dict.fromkeys(p.link for p in parts if isinstance(p, Linked)))
    if len(links) > 1:
        parts.append("The link opens the first one. Ask me for the other page after this.")
    return "\n\n".join(dict.fromkeys(parts)), {"kind": ANSWER, "calls": calls} | (
        {"link": links[0]} if links else {}
    )


async def _look(
    user_id: int, wanted: list, offered: dict[str, Action], now: datetime
) -> tuple[list, list, list]:
    """Runs what needs no card: (the answers, the calls for the history, those that broke)."""
    parts, shown, calls = [], [], []
    broken: list[str] = []
    for name, values in wanted:
        try:
            async with AsyncSessionLocal() as db:
                # The person as they are now: rights may have changed while the AI answered
                u = await db.get(User, user_id)
                ok = u is not None and u.status == "active" and offered[name].allowed(u)
                parts.append(
                    await offered[name].run(db, u, now, **values) if ok else bot_commands.NOT_FOR_YOU
                )
        except Exception:  # one that breaks never costs the others
            log.exception("bot_ai.lookup_failed", extra={"action": name})
            parts.append(PART_DOWN)
            broken.append(name)
            failed = "Failed: the person was told to try again."
            calls.append([name, values, failed] if values else [SHOW, {"what": [name]}, failed])
            continue
        if name in bot_memory.FOR_AI:
            calls.append(bot_memory.for_history(name, values))
        elif offered[name].takes is None:
            shown.append(name)
        else:
            calls.append([name, values])
    if shown:
        calls.insert(0, [SHOW, {"what": shown}])
    return parts, calls, broken


async def _prepare(user_id: int, chat_id: int, name: str, values: dict, more: bool) -> tuple[str, dict]:
    """A change: its card, or a question when something is missing. Nothing is saved here."""
    async with AsyncSessionLocal() as db:
        u = await db.get(User, user_id)
        if u is None or u.status != "active" or not ACTIONS[name].allowed(u):
            return bot_commands.NOT_FOR_YOU, {"kind": AI_TEXT}
        # The AI saw a label where the person typed a password: back to their own text
        if (own := await bot_secrets.unhide(db, chat_id, values)) is None:
            return bot_cards.TYPE_AGAIN, {
                "kind": ANSWER,
                "calls": [[name, values, "Asked to type it again."]],
            }
        values = own
        again = ACTIONS[name].again
        check = values["correction"] and not (again and again(values))
        used = await bot_cards.already_used(db, chat_id, name) if check else None
        got = used or await bot_changes.prepared(db, u, name, values)
        mode = (await bot_memory.get(db, user_id))[0]
    rest = "\n\nOne thing at a time: ask me for the rest after this." if more else ""
    if isinstance(got, Ask):
        return got.text + rest, {"kind": ANSWER, "calls": [[name, values, got.hint]]}
    meta = bot_cards.meta_of(name, got, values["correction"], mode) | {"calls": [[name, values]]}
    asks = f"\n\n{bot_cards.WHICH}" if meta["card"].get("prefer") == "ask" else ""
    return bot_cards.text_of(got) + asks + rest, meta
