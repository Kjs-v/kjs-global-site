"""When a policy gives days, and how many. Only dates and numbers: no database here.

A 12-month cycle is cut into periods (monthly, quarterly, half-yearly, yearly, or the months HR picked). Each period is
worth its part of the yearly days; upfront it is given on its first day, accrued on its last. "days": every so many days
from the cycle's first day (or the person's own) are a period; the last ones that don't fill it give nothing."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.models.leave_ledger import LeavePolicy

PERIODS = {"monthly": 12, "quarterly": 4, "half_yearly": 2, "yearly": 1}
CENT = Decimal("0.01")
DAY = timedelta(days=1)


@dataclass
class Period:
    start: date
    end: date
    days: Decimal  # what the whole period is worth (0: custom months, a stretch no credit pays for)
    cycle_end: date


def add_months(first: date, n: int) -> date:
    """`first` is the 1st of a month."""
    y, m = divmod(first.year * 12 + first.month - 1 + n, 12)
    return date(y, m + 1, 1)


def after_months(day: date, n: int) -> date:
    """The same day n months later (31 January + 1 month: the last day of February)."""
    first = add_months(day.replace(day=1), n)
    return min(first + timedelta(days=day.day - 1), add_months(first, 1) - DAY)


def cycle_of(p: LeavePolicy, day: date) -> tuple[date, date]:
    start = date(day.year if day.month >= p.cycle_start_month else day.year - 1, p.cycle_start_month, 1)
    return start, add_months(start, 12) - DAY


def _cuts(p: LeavePolicy) -> tuple[list[tuple[int, int]], int]:
    """(the stretches of the cycle in months from its start, how many credits a year)."""
    if p.credit_every != "custom":
        n = PERIODS[p.credit_every]
        step = 12 // n
        return [(i * step, (i + 1) * step) for i in range(n)], n
    at = sorted((m - p.cycle_start_month) % 12 for m in p.credit_months)
    if p.timing == "upfront":  # each month's credit pays until the next one
        return list(zip(at, [*at[1:], 12], strict=True)), len(at)
    ends = [m + 1 for m in at]
    return list(zip([0, *ends[:-1]], ends, strict=True)), len(at)


def period_at(p: LeavePolicy, day: date, since: date | None = None) -> Period:
    """The period this day is in. `since`: the first day this person may have the type ("days" counts from it)."""
    start, end = cycle_of(p, day)
    if p.credit_every == "days":
        if since and start < since <= end:
            if day < since:
                return Period(start, since - DAY, Decimal(0), end)
            start = since
        first = start + (day - start) // (p.every_days * DAY) * p.every_days * DAY
        last = first + (p.every_days - 1) * DAY
        return Period(first, last, p.credit_days, end) if last <= end else Period(first, end, Decimal(0), end)
    off = (day.month - p.cycle_start_month) % 12
    cuts, n = _cuts(p)
    for i, (a, b) in enumerate(cuts):
        if a <= off < b:
            days = _round(p.entitlement * (i + 1) / n) - _round(p.entitlement * i / n)  # adds up to the year
            return Period(add_months(start, a), add_months(start, b) - DAY, days, end)
    before = [b for _, b in cuts if b <= off]
    after = [a for a, _ in cuts if a > off]
    a, b = max(before, default=0), min(after, default=12)
    return Period(add_months(start, a), add_months(start, b) - DAY, Decimal(0), end)


def _round(d: Decimal) -> Decimal:
    return d.quantize(CENT, ROUND_HALF_UP)


def share(p: Period, first: date, last: date | None = None) -> Decimal:
    """What the period is worth from `first` on (to `last`, both counted)."""
    first, last = max(first, p.start), min(last or p.end, p.end)
    if (first, last) == (p.start, p.end):
        return p.days
    return _round(p.days * ((last - first).days + 1) / ((p.end - p.start).days + 1))
