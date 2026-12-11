"""The super admin's ticket settings (one database row): renamed words, the lists, SLA hours, tabs, number prefix,
auto-assign, P1 alerts and where Report a problem tickets go.

They are changed from Settings > Ticket settings at any time, with no deploy, so they live in the database, not in
config/*.ini. config/tickets.ini only holds the safe limits (how long a word may be, how many items a list may have).

STARTING below is what a new install begins with (the same as the agreed prototype). It is data, not a tunable: the
super admin changes it on the settings page. A key missing from a saved row (one added to the code later) is filled
in from STARTING when read, so an older row keeps working.

List items have a `key` that never changes (tickets store it). The super admin renames what a key *shows as* with
`terms` (word -> new word), which also renames any other word on the ticket screens.
"""

import copy

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ticket import TicketSettings

ROW_ID = 1

STARTING: dict = {
    "prefix": "KJS-",
    # Shown word -> new word (empty = no renames). Applies to labels, tabs, columns and list items alike.
    "terms": {},
    # The first status is the one a new ticket gets. done = the ticket is finished (resolved / closed): its SLA
    # clock stops and it leaves the open counts.
    "statuses": [
        {"key": "New", "done": False},
        {"key": "Open", "done": False},
        {"key": "In progress", "done": False},
        {"key": "On hold", "done": False},
        {"key": "Waiting for reply", "done": False},
        {"key": "Resolved", "done": True},
        {"key": "Closed", "done": True},
    ],
    # SLA hours count every hour (nights and Sundays too). p1 = opening one alerts admins and the super admin at
    # once, and auto-assign also runs at night and on Sundays for it.
    "severities": [
        {"key": "Critical", "respond_hours": 0.5, "resolve_hours": 4, "p1": True},
        {"key": "High", "respond_hours": 2, "resolve_hours": 9, "p1": False},
        {"key": "Medium", "respond_hours": 4, "resolve_hours": 27, "p1": False},
        {"key": "Low", "respond_hours": 9, "resolve_hours": 45, "p1": False},
    ],
    "types": [{"key": k} for k in ("Incident", "Task", "Service request", "Bug", "Change")],
    "projects": [
        {"key": "EMP_PORTAL", "subs": ["Leads", "Attendance", "Chat"]},
        {"key": "WEBSITE", "subs": ["Catalogue", "Forms"]},
        {"key": "KOKO", "subs": ["Answers"]},
        {"key": "ORDER_BOARDS", "subs": ["Alerts"]},
        {"key": "FACTORY_IT", "subs": ["Laptops", "Network"]},
        {"key": "HR_DESK", "subs": ["Payroll", "Leave"]},
    ],
    # Tabs of the ticket panel the super admin has hidden (Details can't be hidden)
    "hidden_tabs": [],
    # Unassigned this long -> the person with the fewest open tickets. Outside office hours only P1 tickets.
    "auto_assign": {"enabled": True, "after_minutes": 30},
    # Who gets the P1 alert besides every admin and super admin (extra people, by user id)
    "p1_alert_user_ids": [],
    # Report a problem: the ticket it raises
    "report": {"assignee_ids": [], "kind": "Bug", "project": "EMP_PORTAL", "severity": "Medium"},
}

TABS = ("Details", "Comments", "Files", "Links", "Sub-tickets", "Activity")


def _filled(data: dict | None) -> dict:
    """The saved settings with any key they lack taken from STARTING (a deep copy: callers may change it)."""
    out = copy.deepcopy(STARTING)
    for k, v in (data if isinstance(data, dict) else {}).items():
        if k not in out or type(v) is not type(out[k]):
            continue  # unknown key, or a value of the wrong kind (a hand-edited row): keep the starting value
        out[k] = {**out[k], **v} if isinstance(v, dict) else v
    for name in LISTS:
        out[name] = _clean_list(out[name], name == "severities")
    return out


LISTS = ("statuses", "severities", "types", "projects")
KEY_MAX = 60  # tickets.status/severity/kind/project/sub_project are String(60)


def _hours_or_none(v) -> float | None:
    """SLA hours: a positive number, or None (no SLA) for anything else."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if 0 < v < 100_000 else None


def _clean_list(items: list, hours: bool) -> list[dict]:
    """Only entries with a text key, each key once; severities get valid hours or None."""
    out, seen = [], set()
    for x in items:
        if (
            not isinstance(x, dict)
            or not isinstance(x.get("key"), str)
            or not x["key"].strip()
            or x["key"] in seen
            or len(x["key"]) > KEY_MAX
            or "\x00" in x["key"]
        ):
            continue
        seen.add(x["key"])
        x = dict(x)
        for flag in ("done", "p1"):  # only a real true counts ("false" as text is not true)
            if flag in x:
                x[flag] = x[flag] is True
        if "subs" in x:  # sub projects: texts only
            subs = x["subs"] if isinstance(x["subs"], list) else []
            x["subs"] = list(
                dict.fromkeys(
                    s
                    for s in subs
                    if isinstance(s, str) and s.strip() and len(s) <= KEY_MAX and "\x00" not in s
                )
            )
        if hours:
            x["respond_hours"] = _hours_or_none(x.get("respond_hours"))
            x["resolve_hours"] = _hours_or_none(x.get("resolve_hours"))
        out.append(x)
    return out


async def get_row(db: AsyncSession) -> TicketSettings:
    """The settings row, made with the starting values if it isn't there yet (a new install, or the tests empty the
    tables). Two first readers at once can't make two rows: the insert does nothing if the row appeared meanwhile."""
    row = await db.get(TicketSettings, ROW_ID)
    if row is None:
        await db.execute(
            insert(TicketSettings)
            .values(id=ROW_ID, data=copy.deepcopy(STARTING), version=1)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await db.flush()
        row = await db.get(TicketSettings, ROW_ID)
    return row


async def get_settings(db: AsyncSession) -> dict:
    """The settings everyone's screens use (nothing secret in them), with the version a save must name."""
    row = await get_row(db)
    return {"version": row.version, **_filled(row.data)}
