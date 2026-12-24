"""Two more things KJS Bot can prepare: asking to fix a missed punch (everyone), adding an office holiday (HR)."""

import re
from datetime import date

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm, today_local
from app.models.attendance import Attendance
from app.models.calendar import Holiday
from app.models.user import User
from app.services import calendar_service
from app.services.attendance import regularization
from app.services.bot_action import Action, Ask, Card
from app.services.bot_parts import Change

HHMM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")  # as the attendance page sends it


class FixPunch(Change):
    day: date | None = Field(None, description="The day of the missed punch; leave out if not said")
    check_in: str = Field("", max_length=20, description="24-hour HH:MM; empty if not said, never a guess")
    check_out: str = Field("", max_length=20, description="24-hour HH:MM; empty if not said")
    reason: str = Field("", max_length=5000, description="Why, in the person's words; empty if not said")


async def prepare_punch(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    if not v["day"]:
        return Ask("Which day was it?", "Asked which day.")
    day = date.fromisoformat(v["day"])
    if day > today_local():
        return Ask("That day is still to come. Which day was it?", "Asked which day: it is in the future.")
    came, left = v["check_in"].strip(), v["check_out"].strip()
    row = await db.scalar(select(Attendance).where(Attendance.user_id == u.id, Attendance.day == day))
    was_in, was_out = (hm(row.check_in_at), hm(row.check_out_at)) if row else (None, None)
    if was_in and was_out and not (came or left):
        return Ask(
            f"That day is recorded as {was_in} to {was_out}. What should it be?",
            "Both times are recorded: asked which time is wrong and what it should be.",
        )
    came = came or was_in or ""  # only the check-out was missed: the real check-in stays
    if not came:
        return Ask("When did you check in that day?", "Asked for the check-in time: it is always needed.")
    for t in (came, left):
        if t and not HHMM.fullmatch(t):
            return Ask("Tell me the time like 09:30 or 18:15.", "Asked for the time as HH:MM.")
    if not left and not was_out and day < today_local():  # else the day would count 0 hours
        return Ask(
            "When did you leave that day? If you don't know, use the Attendance page.",
            "Asked for the check-out time: none is recorded.",
        )
    if left and left <= came:
        return Ask("Check-out must be after check-in. What are the times?", "Asked for the times again.")
    reason = v["reason"].replace("\x00", "").strip()
    if len(reason) < 3:
        return Ask("Why was the punch missed?", "Asked for the reason.")
    if len(reason) > 500:
        return Ask("Keep the reason under 500 characters.", "Asked for a shorter reason.")
    rows = [
        ("Day", f"{day:%A %d %b %Y}"),
        ("Check in", came + (f" (recorded: {was_in})" if was_in and was_in != came else "")),
        (
            "Check out",
            (left or was_out or "none yet")
            + (f" (recorded: {was_out})" if left and was_out and was_out != left else ""),
        ),
        ("Reason", reason),
        ("Then", "Someone who approves attendance decides."),
    ]
    values = {"day": day.isoformat(), "check_in": came, "check_out": left, "reason": reason}
    return Card("Ask to fix this punch?", rows, values)


async def save_punch(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    day = date.fromisoformat(v["day"])
    await regularization.request_regularization(
        db, u, day, v["check_in"], v["check_out"] or None, v["reason"]
    )
    return "Sent for approval.", "/employee/attendance"


class AddHoliday(Change):
    day: date | None = Field(None, description="Leave out if not said")
    name: str = Field("", max_length=300, description="Empty if not said")


async def prepare_holiday(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    name = " ".join(v["name"].replace("\x00", "").split())
    if not v["day"]:
        return Ask("Which day is the holiday?", "Asked which day.")
    if not 2 <= len(name) <= 100:
        return Ask("What is the holiday called? (2 to 100 characters)", "Asked for its name.")
    day = date.fromisoformat(v["day"])
    old = await db.scalar(select(Holiday).where(Holiday.day == day))
    if old:
        return Ask(f"{day:%d %b %Y} is a holiday already: {old.name}.", "That day is a holiday already.")
    rows = [
        ("Day", f"{day:%A %d %b %Y}"),
        ("Name", name),
        ("For", "The whole office. Approved leave on that day is given back."),
    ]
    if day < today_local():
        rows.append(("Note", "This day is in the past."))
    return Card("Add this holiday?", rows, {"day": day.isoformat(), "name": name})


async def save_holiday(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    await calendar_service.add_holiday(db, u, date.fromisoformat(v["day"]), v["name"])
    return "Holiday added.", "/admin/holidays"


OFFICE: dict[str, Action] = {
    "fix_punch": Action(
        "Prepares asking to correct the person's own missed or wrong punch of a day",
        area="attendance",
        takes=FixPunch,
        prepare=prepare_punch,
        save=save_punch,
    ),
    "add_holiday": Action(
        "Prepares adding an office holiday for everyone",
        permission="calendar.edit",
        takes=AddHoliday,
        prepare=prepare_holiday,
        save=save_holiday,
    ),
}
