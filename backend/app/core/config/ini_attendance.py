"""Attendance and its reminders: the shape of config/attendance.ini, config/breaks.ini and config/reminders.ini.

Kept apart from ini_models.py (on the file-size allow-list, it may not grow); Config there uses these classes.
"""

from pydantic import BaseModel, Field

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class AttendanceIni(BaseModel):
    max_shift_hours: int = Field(16, ge=8, le=24)  # longest believable shift (check-out after midnight)
    max_export_days: int = Field(366, ge=7, le=1100)  # longest date range for the Excel export


class BreaksIni(BaseModel):
    click_wait_seconds: int = Field(5, ge=2, le=60)  # between starting and ending a break (a double tap)
    remind_minutes: int = Field(
        60, ge=10, le=240
    )  # (well under max_shift_hours) a break this long: remind the person
    manager_minutes: int = Field(
        90, ge=10, le=240
    )  # a break this long: tell the manager (admins if there is none)


class RemindersIni(BaseModel):
    """Reminders sent as notifications (reminders.ini). Each one goes once per person (per day, or per deadline)."""

    # Not punched in this many minutes after the shift started (working days, not on leave)
    punch_in_on: bool = True
    punch_in_minutes: int = Field(30, ge=5, le=240)
    # Still punched in this many minutes after the shift ended
    punch_out_on: bool = True
    punch_out_minutes: int = Field(15, ge=5, le=240)
    # Punches from this long before a shift starts count for it (people who come early); an older open punch-in
    # counts as "still at work" only if it is less than attendance.ini max_shift_hours old
    early_minutes: int = Field(180, ge=30, le=480)
    # A ticket's resolve deadline is this many minutes away (to its assignees; not while on hold)
    ticket_due_on: bool = True
    ticket_due_minutes: int = Field(60, ge=10, le=1440)
    keep_days: int = Field(30, ge=7, le=365)  # the "already sent" records are deleted after this
    # Daily summary (KJS Bot B3): morning plan and evening wrap-up, working days, not on leave (bell only, no email)
    summary_morning_on: bool = True
    summary_morning_at: str = Field("09:30", pattern=HHMM)
    summary_evening_on: bool = True
    summary_evening_at: str = Field("18:30", pattern=HHMM)
