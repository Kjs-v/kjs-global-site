"""Holidays from an Excel / CSV file. Step 1 reads and checks every row (nothing saved); step 2 saves the good rows
together, all or none. Dates are read day first: 05/06/2026 is 5 June."""

import asyncio
import re
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.calendar import Holiday
from app.models.user import User
from app.services import calendar_service
from app.services.leave import changes
from app.services.sheet_file import read_table

NAME_MIN, NAME_MAX = 2, 100  # the same as adding one by hand (HolidayIn)
HEADER_WITHIN = (
    10  # the column names may sit under a title ("Holiday list 2027"): looked for in the first rows
)
# "day" is not here: in most holiday lists that column says "Friday"
DATE_NAMES = ("date", "holiday date")
NAME_NAMES = ("name", "holiday name", "holiday", "holidays", "occasion", "festival")
FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d-%m-%y",
    "%d-%b-%Y",
    "%d-%b-%y",
    "%d-%B-%Y",
    "%d-%B-%y",
    "%b-%d-%Y",
    "%B-%d-%Y",
)
WEEKDAY = re.compile(r"^(mon|tue|wed|thu|fri|sat|sun)[a-z]*[\s,.-]+", re.I)


def read_day(text: str) -> date | None:
    """A date as people write it: 05/06/2026, 5-6-26, 5 Jun 2026, Fri, 5th June 2026. None = not a real date."""
    t = WEEKDAY.sub("", text.strip())
    t = re.sub(r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$", "", t)  # "2027-01-01 00:00:00"
    t = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", t, flags=re.I)
    t = re.sub(r"[\s/.,-]+", "-", t).strip("-")
    for f in FORMATS:
        try:
            return datetime.strptime(t, f).date()
        except ValueError:
            continue
    return None


def _column(headers: list[str], names: tuple[str, ...]) -> int | None:
    return next((headers.index(n) for n in names if n in headers), None)


def read_rows(filename: str, data: bytes) -> list[tuple[str, str]]:
    """[(date text, name)] of every filled row under the column names."""
    c = cfg().holidays
    table, unsure = read_table(filename, data, c.import_max_rows + HEADER_WITHIN, c.import_max_mb)
    for n, row in enumerate(table[:HEADER_WITHIN]):
        headers = [" ".join(h.lower().split()) for h in row]
        d, name = _column(headers, DATE_NAMES), _column(headers, NAME_NAMES)
        if d is not None and name is not None:
            body = table[n + 1 :]
            break
    else:
        raise AppError(422, "bad_file", "The file needs two columns named Date and Name.")
    if unsure or len(body) > c.import_max_rows:  # never cut silently
        raise AppError(422, "too_many_rows", f"This file has more than {c.import_max_rows} rows.")

    def cell(row: list[str], i: int) -> str:
        return " ".join(row[i].split()) if i < len(row) else ""

    rows = [(cell(r, d), cell(r, name)) for r in body]
    rows = [r for r in rows if any(r)]
    if not rows:
        raise AppError(422, "empty", "This file has no holidays under the column names.")
    return rows


async def _taken(db: AsyncSession, days: set[date]) -> set[date]:
    return set((await db.scalars(select(Holiday.day).where(Holiday.day.in_(days)))).all())


async def preview(db: AsyncSession, filename: str, data: bytes) -> list[dict]:
    """Every row with what will happen to it. `skip` = why it will not be added ("" = it will)."""
    read = await asyncio.to_thread(read_rows, filename, data)  # openpyxl is slow and blocking
    rows = [(text, read_day(text), name) for text, name in read]
    taken = await _taken(db, {d for _, d, _ in rows if d})
    today, seen, out = today_local(), set(), []
    for text, day, name in rows:
        if not text:
            skip = "Date is missing"
        elif not day:
            skip = "Not a real date"
        elif day in taken:
            skip = "Already added"
        elif not name:
            skip = "Name is missing"
        elif not NAME_MIN <= len(name) <= NAME_MAX:
            skip = f"Name must be {NAME_MIN} to {NAME_MAX} letters"
        elif day in seen:
            skip = "Same date twice in this file"
        else:
            skip = ""
            seen.add(day)
        out.append({"text": text, "day": day, "name": name, "skip": skip, "past": bool(day and day < today)})
    return out


async def save(db: AsyncSession, actor: User, rows: list[tuple[date, str]]) -> dict:
    """All of them or none. A date added by someone else since the preview is skipped, never overwritten."""
    taken = await _taken(db, {d for d, _ in rows})
    await changes.lock_for_holidays(db, [d for d, _ in rows if d not in taken])
    added = 0
    try:
        for day, name in sorted(rows):
            if day in taken:
                continue
            taken.add(day)
            await calendar_service.put_holiday(db, actor, day, name)
            added += 1
        await db.commit()
    except IntegrityError as e:  # the same date saved by someone else in this very moment
        await db.rollback()
        raise AppError(
            409,
            "duplicate",
            "Someone just added one of these dates. Nothing was saved: choose the file again.",
        ) from e
    return {"added": added, "skipped": len(rows) - added}
