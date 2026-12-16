"""What the office TV shows (one database row), saved by the super admin in Super admin > Manage dashboard: which
pages rotate and how fast, which pop-ups appear and for how long, the "Working on now" panel and the sales targets.

They change at any time with no deploy, so they live in the database, not in config/screen.ini (that file only holds
how the screen runs: timings, checks, quiet hours).

STARTING is what a new install begins with (the agreed mock-up). It is data, not a tunable. A key missing from a
saved row (one added to the code later) is filled in from STARTING when read, so an older row keeps working.
"""

import copy

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.screen import ScreenSettings
from app.models.user import User
from app.services import audit_service, screen_data

ROW_ID = 1

STARTING: dict = {
    # The pages the TV rotates through, in this order
    "pages": {"today": True, "sales": True, "support": True},
    "rotate_seconds": 25,  # each page stays this long
    # Pop-ups over the bottom of the "Working on now" panel: a PC locked (monitoring), a P1 ticket raised, the
    # website or the portal down
    "popups": {"pc_locked": True, "p1": True, "site_down": True},
    "popup_seconds": 5,  # each pop-up stays this long
    # show = the panel at all; details = ticket titles (else the number only); breaks = people on a break are listed
    "panel": {"show": True, "details": True, "breaks": True},
    # Sales page: leads and orders won this month (0 = no target line). Support page: the on-time aims, in parts of
    # 100 (90 = 90 of 100 tickets)
    "targets": {"leads_month": 250, "orders_month": 0, "reply_on_time": 90, "solved_on_time": 90},
}

# The limits of each number (the save checks them; a hand-edited row outside them reads as the starting value)
NUMBERS = {
    "rotate_seconds": (10, 300),
    "popup_seconds": (3, 30),
    "leads_month": (0, 100_000),
    "orders_month": (0, 100_000),
    "reply_on_time": (1, 100),
    "solved_on_time": (1, 100),
}


def _number(v, name: str, start: int) -> int:
    lo, hi = NUMBERS[name]
    return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else start


def _filled(data: dict | None) -> dict:
    """The saved settings with anything missing or of the wrong kind taken from STARTING (a deep copy: callers may
    change it). Exactly the shape the save takes back, so a hand-edited row never leaves the page unable to save."""
    saved = data if isinstance(data, dict) else {}
    out = copy.deepcopy(STARTING)
    for group in ("pages", "popups", "panel"):
        got = saved.get(group) if isinstance(saved.get(group), dict) else {}
        out[group] = {k: got[k] if isinstance(got.get(k), bool) else v for k, v in out[group].items()}
    for name in ("rotate_seconds", "popup_seconds"):
        out[name] = _number(saved.get(name), name, STARTING[name])
    got = saved.get("targets") if isinstance(saved.get("targets"), dict) else {}
    out["targets"] = {k: _number(got.get(k), k, v) for k, v in STARTING["targets"].items()}
    if not any(out["pages"].values()):  # a hand-edited row with every page off: the TV would be blank
        out["pages"] = dict(STARTING["pages"])
    return out


async def get_row(db: AsyncSession) -> ScreenSettings:
    """The settings row, made with the starting values if it isn't there yet. Two first readers at once can't make
    two rows: the insert does nothing if the row appeared meanwhile."""
    row = await db.get(ScreenSettings, ROW_ID)
    if row is None:
        await db.execute(
            insert(ScreenSettings)
            .values(id=ROW_ID, data=copy.deepcopy(STARTING), version=1)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await db.flush()
        row = await db.get(ScreenSettings, ROW_ID)
    return row


async def get_settings(db: AsyncSession) -> dict:
    """The settings, with the version a save must name."""
    row = await get_row(db)
    return {"version": row.version, **_filled(row.data)}


async def save_settings(db: AsyncSession, user: User, data: dict, version: int) -> dict:
    """Saves the whole settings (the page sends everything; the route already checked the shape and the ranges).
    Refused: a stale version (someone saved meanwhile) or every page switched off (the TV would be blank)."""
    await get_row(
        db
    )  # made if missing; then read again UNDER the lock (populate_existing: never the cached copy
    # from before the lock, or a save that waited on another would check and bump that save's old version)
    row = await db.scalar(
        select(ScreenSettings)
        .where(ScreenSettings.id == ROW_ID)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row.version != version:
        raise AppError(409, "settings_changed", "Someone saved the settings meanwhile. Reload and try again.")
    if not any(data["pages"].values()):
        msg = "Keep at least one page on, or the TV would be blank."
        raise AppError(422, "bad_settings", msg, {"pages": msg})
    old, new = _filled(row.data), _filled(data)
    audit_service.record(
        db,
        actor=user,
        action="screen_settings.update",
        entity_type="screen_settings",
        entity_id=ROW_ID,
        before=old,
        after=new,
    )
    row.data = new
    row.version = row.version + 1
    row.updated_by = user.id
    await db.commit()
    screen_data.clear_cache()  # a new target shows at once, not after cache_seconds
    return await get_settings(db)
