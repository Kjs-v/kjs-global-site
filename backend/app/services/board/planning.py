"""Planning maths (pure functions, unit tested): working days, step dates, how much time a step used,
the board's state, and the plan's fingerprint."""

import hashlib
import json
from datetime import date, timedelta

from app.core.clock import local_day
from app.core.errors import AppError
from app.models.order_board import BoardStep, OrderBoard
from app.services.calendar_service import CalendarService


def working_days(start: date, count_at_least: int, until: date, holidays: set[date]) -> list[date]:
    """Working days from `start`, through `until`, and longer if we need `count_at_least` of them."""
    out, d = [], start
    while d <= until or len(out) < count_at_least:
        if CalendarService.is_working_day(d, holidays):
            out.append(d)
        d += timedelta(days=1)
    return out


def plan_steps(
    start: date, deadline: date, mode: str, sizes: list[int], holidays: set[date]
) -> tuple[list[tuple[date, date]], bool]:
    """sizes = percents (percent mode) or working days (days mode). Returns ([(start, end)], plan_late)."""
    if deadline < start:
        raise AppError(422, "bad_dates", "The deadline is before the start.")
    available = CalendarService.working_days_between(start, deadline, holidays)
    if available == 0:
        raise AppError(422, "bad_dates", "There are no working days between start and deadline.")
    if not sizes or any(s <= 0 for s in sizes):
        raise AppError(422, "bad_steps", "Every step needs a size above 0.")
    if mode == "percent":
        if sum(sizes) != 100:
            raise AppError(422, "bad_steps", f"Step percentages must add up to 100 (now {sum(sizes)}).")
        if len(sizes) > available:
            raise AppError(422, "bad_steps", f"{len(sizes)} steps don't fit in {available} working days.")
        counts = [max(1, int(available * s / 100 + 0.5)) for s in sizes]  # normal rounding (2.5 -> 3)
        while sum(counts) > available:  # rounding pushed us over: take from the biggest step
            counts[counts.index(max(counts))] -= 1
        counts[-1] += available - sum(counts)  # rounding left days: give them to the last step
    else:
        counts = list(sizes)
    days = working_days(start, sum(counts), deadline, holidays)
    plan, i = [], 0
    for c in counts:
        plan.append((days[i], days[i + c - 1]))
        i += c
    return plan, plan[-1][1] > deadline


def used_pct(step: BoardStep, today: date, holidays: set[date]) -> int:
    """How much of the step's planned working time has passed (can go over 100)."""
    if step.status == "done":
        return 100
    if today < step.planned_start:
        return 0
    planned = max(1, CalendarService.working_days_between(step.planned_start, step.planned_end, holidays))
    # Only days that are over count as used: today is still available (a 1-day step is 0% on its
    # day, not already "out of time").
    elapsed = CalendarService.working_days_between(step.planned_start, today - timedelta(days=1), holidays)
    if today > step.planned_end:  # past the end: count calendar overrun too, so it keeps growing
        elapsed = max(elapsed, planned + (today - step.planned_end).days - 1)
    return round(elapsed / planned * 100)


def board_state(board: OrderBoard, steps: list[BoardStep], today: date, holidays: set[date]) -> str:
    if board.status == "finished":
        return "finished"
    if today > local_day(board.deadline_at):
        return "late_board"
    active = [used_pct(s, today, holidays) for s in steps if s.status == "active"]
    if any(p >= 100 for p in active):
        return "late_board"
    if any(p >= 85 for p in active):
        return "at_risk"
    return "on_track"


def _plan_version(b: OrderBoard, steps: list[BoardStep]) -> str:
    """A short fingerprint of the plan as it is now. The editor sends back the one it started from;
    if the plan changed in between, the save is refused instead of silently undoing someone's change."""
    plan = [
        b.start_at.isoformat(),
        b.deadline_at.isoformat(),
        b.split_mode,
        [[s.id, s.position, s.name, s.percent, s.days, s.status] for s in steps],
    ]
    return hashlib.sha1(json.dumps(plan).encode()).hexdigest()[:12]
