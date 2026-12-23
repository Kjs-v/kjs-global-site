"""What the super admin sets for KJS Bot's AI (Super admin > Manage KJS Bot, permission bot.manage): on or paused, extra
instructions, the daily limits. The safety rules are not here: they are code (bot_prompt.system_prompt), and the
instructions are given to the AI as less important than them.

Read with current(), from memory: it is asked on every page load. A save changes this process at once; the others read
it again every few seconds (config_override_service.refresh_loop)."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config import settings
from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.modules import level
from app.models.bot_settings import BotSettings
from app.models.bot_usage import BotUsage
from app.models.user import User
from app.services import audit_service

ROW_ID = 1
USAGE_DAYS = 7
# None = the number of config/bot.ini
STARTING: dict = {"ai_on": True, "instructions": "", "per_person": None, "total": None}
NUMBERS = {"per_person": (1, 1000), "total": (1, 100_000)}  # as in bot.ini

_now: dict = dict(STARTING)
_read = False  # until the first read the AI waits: a paused bot must not come back on with a restart
_started = _applied = 0  # a read that began before a save must not undo it (as in protected_service)


def _filled(data) -> dict:
    """Saved values, with anything missing or odd (a hand-edited row) taken from STARTING."""
    got = data if isinstance(data, dict) else {}
    out = dict(STARTING)
    if isinstance(got.get("ai_on"), bool):
        out["ai_on"] = got["ai_on"]
    if isinstance(got.get("instructions"), str):
        out["instructions"] = got["instructions"]
    for k, (lo, hi) in NUMBERS.items():
        v = got.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi:
            out[k] = v
    return out


def use(data) -> None:
    global _now, _read
    _now, _read = _filled(data), True


def ai_on() -> bool:
    return _read and _now["ai_on"]


def current() -> dict:
    """{ai_on, instructions, per_person, total}, the limits as numbers."""
    c = cfg().bot
    return _now | {
        "per_person": _now["per_person"] or c.ai_daily_per_person,
        "total": _now["total"] or c.ai_daily_total,
    }


async def load() -> None:
    global _started, _applied
    _started += 1
    mine = _started
    async with AsyncSessionLocal() as db:
        data = await db.scalar(select(BotSettings.data).where(BotSettings.id == ROW_ID))
    if mine > _applied:
        _applied = mine
        use(data)


async def _usage(db: AsyncSession, now: datetime) -> list[dict]:
    """The last days, newest first, days without questions too. Totals only: never who asked, nor what."""
    today = local_day(now)
    q = (
        select(
            BotUsage.day,
            func.count(),
            func.sum(BotUsage.calls),
            func.sum(BotUsage.failed),
            func.sum(BotUsage.tokens),
        )
        .where(BotUsage.day > today - timedelta(days=USAGE_DAYS))
        .group_by(BotUsage.day)
    )
    rows = {day: rest for day, *rest in (await db.execute(q)).all()}
    out = []
    for i in range(USAGE_DAYS):
        day = today - timedelta(days=i)
        people, calls, failed, tokens = rows.get(day, (0, 0, 0, 0))
        out.append({"day": day, "people": people, "questions": calls, "failed": failed, "tokens": tokens})
    return out


async def page(db: AsyncSession, now: datetime) -> dict:
    """Everything the page shows; never the key, only whether there is one."""
    row = await db.get(BotSettings, ROW_ID)
    c = cfg().bot
    return {
        "version": row.version if row else 0,
        **_filled(row.data if row else None),
        "defaults": {"per_person": c.ai_daily_per_person, "total": c.ai_daily_total},
        "instructions_max": c.ai_instructions_max,
        "key_set": bool(settings.STAFF_BOT_KEY),
        "open_to": level("bot_ai"),  # on (everyone) | admin | off: config/modules.ini
        "model": settings.STAFF_BOT_MODEL,
        "usage": await _usage(db, now),
    }


async def save(db: AsyncSession, user: User, data: dict, version: int) -> None:
    """Saves everything (the route checked the shape). Refused: a stale version, or instructions that are too long."""
    global _started, _applied
    new = _filled(data | {"instructions": data["instructions"].replace("\x00", "").strip()})
    await db.execute(
        insert(BotSettings).values(id=ROW_ID, data=dict(STARTING), version=0).on_conflict_do_nothing()
    )
    row = await db.scalar(
        select(BotSettings)
        .where(BotSettings.id == ROW_ID)
        .with_for_update()
        .execution_options(populate_existing=True)  # as it is under the lock, not a copy read before it
    )
    if row.version != version:
        raise AppError(409, "settings_changed", "Someone saved the settings meanwhile. Reload and try again.")
    old, longest = _filled(row.data), cfg().bot.ai_instructions_max
    # A text saved before the limit was lowered may stay: it must never stop someone from pausing the AI
    if len(new["instructions"]) > longest and new["instructions"] != old["instructions"]:
        msg = f"Keep the instructions to {longest} characters or fewer."
        raise AppError(422, "bad_settings", msg, {"instructions": msg})
    audit_service.record(
        db,
        actor=user,
        action="bot_settings.update",
        entity_type="bot_settings",
        entity_id=ROW_ID,
        before=old,
        after=new,
    )
    row.data, row.version, row.updated_by = new, row.version + 1, user.id
    await db.commit()
    _started += 1
    _applied = _started
    use(new)
