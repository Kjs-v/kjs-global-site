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
import re

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.ticket import Ticket, TicketSettings
from app.models.user import User
from app.services import audit_service

ROW_ID = 1

STARTING: dict = {
    "prefix": "KJS-",
    # Shown word -> new word (empty = no renames). Applies to labels, tabs, columns and list items alike.
    "terms": {},
    # The first status is the one a new ticket gets. done = the ticket is finished (resolved / closed): its SLA
    # clock stops and it leaves the open counts. pause = while a ticket is in it, its resolution clock is paused (the
    # time is given back when it leaves).
    "statuses": [
        {"key": "Open", "done": False, "pause": False},
        {"key": "In progress", "done": False, "pause": False},
        {"key": "On hold", "done": False, "pause": True},
        {"key": "Waiting for reply", "done": False, "pause": True},
        {"key": "Resolved", "done": True, "pause": False},
        {"key": "Closed", "done": True, "pause": False},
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


def _ids(v) -> list[int]:
    """User ids from a saved row: whole numbers in the database range only (true is not user 1)."""
    return (
        [i for i in v if isinstance(i, int) and not isinstance(i, bool) and 0 < i < 2**31]
        if isinstance(v, list)
        else []
    )


def _filled(data: dict | None) -> dict:
    """The saved settings with any key they lack taken from STARTING (a deep copy: callers may change it)."""
    out = copy.deepcopy(STARTING)
    for k, v in (data if isinstance(data, dict) else {}).items():
        if k not in out or type(v) is not type(out[k]):
            continue  # unknown key, or a value of the wrong kind (a hand-edited row): keep the starting value
        out[k] = {**out[k], **v} if isinstance(v, dict) else v
    for name in LISTS:
        out[name] = _clean_list(out[name], name == "severities")
    # Exactly the shape the save takes back (only known fields, right kinds): a hand-edited row must never leave the
    # page unable to save
    # Pause only on an unfinished status that isn't the first (as a save keeps it): a hand-edited row must never
    # leave a closed ticket paused
    out["statuses"] = [
        {
            "key": x["key"],
            "done": x.get("done") is True,
            "pause": x.get("pause") is True and x.get("done") is not True and i > 0,
        }
        for i, x in enumerate(out["statuses"])
    ]
    out["severities"] = [
        {
            "key": x["key"],
            "respond_hours": x["respond_hours"],
            "resolve_hours": x["resolve_hours"],
            "p1": x.get("p1") is True,
        }
        for x in out["severities"]
    ]
    out["types"] = [{"key": x["key"]} for x in out["types"]]
    out["projects"] = [{"key": x["key"], "subs": x.get("subs", [])} for x in out["projects"]]
    out["hidden_tabs"] = [
        t
        for t in dict.fromkeys(x for x in out["hidden_tabs"] if isinstance(x, str))
        if t in TABS and t != "Details"
    ]
    out["terms"] = {k: v for k, v in out["terms"].items() if isinstance(k, str) and isinstance(v, str)}
    out["prefix"] = out["prefix"] if out["prefix"].strip() else STARTING["prefix"]
    out["p1_alert_user_ids"] = _ids(out["p1_alert_user_ids"])
    a, start_a = out["auto_assign"], STARTING["auto_assign"]
    m = a.get("after_minutes")
    out["auto_assign"] = {
        "enabled": a.get("enabled") is True,
        "after_minutes": m
        if isinstance(m, int) and not isinstance(m, bool) and 1 <= m <= 10080
        else start_a["after_minutes"],
    }
    rep, start_r = out["report"], STARTING["report"]
    out["report"] = {"assignee_ids": _ids(rep.get("assignee_ids"))} | {
        f: rep[f] if isinstance(rep.get(f), str) else start_r[f] for f in ("kind", "project", "severity")
    }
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
        for flag in ("done", "pause", "p1"):  # only a real true counts ("false" as text is not true)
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


async def get_settings(db: AsyncSession, share: bool = False) -> dict:
    """The settings everyone's screens use (nothing secret in them), with the version a save must name.
    share=True (raising or changing a ticket): the row is held FOR SHARE until the commit, so a save that drops a
    value waits, and its in-use check then sees this ticket (no ticket left on a value that no longer exists)."""
    row = await get_row(db)
    if share:
        row = await db.scalar(
            select(TicketSettings)
            .where(TicketSettings.id == ROW_ID)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    return {"version": row.version, **_filled(row.data)}


# ---------- Saving (super admin, Settings > Ticket settings) ----------


def _bad(field: str, message: str) -> AppError:
    return AppError(422, "bad_settings", message, {field: message})


def _word(v: str, field: str) -> str:
    """A list item name or a renamed word: trimmed, not empty, not too long (tickets.ini word_max), no NUL."""
    text = " ".join(v.replace("\x00", "").split())
    if not text:
        raise _bad(field, "A name can't be empty.")
    if len(text) > cfg().tickets.word_max:
        raise _bad(field, f"Names are at most {cfg().tickets.word_max} characters.")
    return text


def _sub(v: str, field: str) -> str:
    """A sub project name: also no comma (the page edits sub projects as one comma-separated line)."""
    if "," in v:
        raise _bad(field, "A sub project name can't have a comma.")
    return _word(v, field)


def _keys(
    items: list[dict], name: str, keep: set[str], old_len: int = 0, old_subs: dict | None = None
) -> list[dict]:
    """Checks a list. A name already saved (`keep`) passes unchanged: a limit lowered later in tickets.ini, or an old
    spelling tickets still use, must never block every save (it couldn't be changed either while in use)."""
    if not items:
        raise _bad(name, "The list needs at least one item.")
    if len(items) > max(cfg().tickets.list_items_max, old_len):  # a limit lowered later only stops growth
        raise _bad(name, f"A list has at most {cfg().tickets.list_items_max} items.")
    seen: set[str] = set()
    out = []
    for x in items:
        x = {**x, "key": x["key"] if x["key"] in keep else _word(x["key"], name)}
        if x["key"].casefold() in seen:
            raise _bad(name, f"'{x['key']}' is in the list twice.")
        seen.add(x["key"].casefold())
        if "subs" in x:
            subs = [s if s in keep else _sub(s, name) for s in x["subs"]]
            if len(subs) > max(cfg().tickets.list_items_max, (old_subs or {}).get(x["key"], 0)):
                raise _bad(name, f"A project has at most {cfg().tickets.list_items_max} sub projects.")
            if len({s.casefold() for s in subs}) != len(subs):
                raise _bad(name, f"A sub project of '{x['key']}' is there twice.")
            x["subs"] = subs
        out.append(x)
    return out


async def _in_use(db: AsyncSession, old: dict, new: dict) -> dict[str, list[str]]:
    """Values tickets still use that the new settings drop (a ticket keeps its value: it can't be orphaned)."""
    live = Ticket.deleted_at.is_(None)
    gone: dict[str, list[str]] = {}
    # A status tickets use can't change Finished (their done time and open counts would be wrong) or Pauses SLA (the
    # tickets in it started their pause, or didn't, when they moved in)
    for flag, name in (("done", "finished"), ("pause", "paused")):
        was = {o["key"]: bool(o.get(flag)) for o in old["statuses"]}
        flipped = {
            x["key"] for x in new["statuses"] if x["key"] in was and bool(x.get(flag)) != was[x["key"]]
        }
        if flipped:
            used = (
                await db.scalars(select(Ticket.status).where(live, Ticket.status.in_(flipped)).distinct())
            ).all()
            if used:
                gone[name] = sorted(used)
    for name, col in (("statuses", Ticket.status), ("severities", Ticket.severity), ("types", Ticket.kind)):
        dropped = {x["key"] for x in old[name]} - {x["key"] for x in new[name]}
        if dropped:
            used = (await db.scalars(select(col).where(live, col.in_(dropped)).distinct())).all()
            if used:
                gone[name] = sorted(used)
    new_subs = {p["key"]: set(p.get("subs", [])) for p in new["projects"]}
    dropped_projects = {p["key"] for p in old["projects"]} - set(new_subs)
    if dropped_projects:
        used = (
            await db.scalars(
                select(Ticket.project).where(live, Ticket.project.in_(dropped_projects)).distinct()
            )
        ).all()
        if used:
            gone["projects"] = sorted(used)
    subs_used = []
    for p in old["projects"]:
        dropped = set(p.get("subs", [])) - new_subs.get(p["key"], set())
        if p["key"] in new_subs and dropped:
            rows = await db.scalars(
                select(Ticket.sub_project)
                .where(live, Ticket.project == p["key"], Ticket.sub_project.in_(dropped))
                .distinct()
            )
            subs_used += [f"{p['key']} / {s}" for s in rows.all()]
    if subs_used:
        gone["sub_projects"] = sorted(subs_used)
    return gone


async def _active_users(db: AsyncSession, ids: list[int]) -> list[int]:
    """The ids of people still active, in order. Someone who left is dropped quietly: a person deactivated after
    being picked must not block every later save (the page can't even show their name any more)."""
    ids = list(dict.fromkeys(ids))
    found = set((await db.scalars(select(User.id).where(User.id.in_(ids), User.status == "active"))).all())
    return [i for i in ids if i in found]


async def save_settings(db: AsyncSession, user: User, data: dict, version: int) -> dict:
    """Checks and saves the whole settings (the page sends everything). Refused: a stale version (someone saved
    meanwhile), a broken list, or dropping a value tickets still use."""
    row = await db.scalar(select(TicketSettings).where(TicketSettings.id == ROW_ID).with_for_update())
    if row is None:
        await get_row(db)
        row = await db.scalar(select(TicketSettings).where(TicketSettings.id == ROW_ID).with_for_update())
    if row.version != version:
        raise AppError(409, "settings_changed", "Someone saved the settings meanwhile. Reload and try again.")
    old = _filled(row.data)
    new = copy.deepcopy(data)

    # Starts with a letter and doesn't end with a digit: with a prefix "1", typing 12 would find ticket 2
    prefix = new["prefix"].replace("\x00", "").strip()
    if not re.fullmatch(r"[A-Za-z]([A-Za-z0-9_-]{0,10}[A-Za-z_-])?", prefix):
        raise _bad(
            "prefix",
            "The number prefix: 1 to 12 letters, digits, - or _; starts with a letter, no digit last.",
        )
    new["prefix"] = prefix
    for name in LISTS:
        keep = {x["key"] for x in old[name]} | {s for x in old[name] for s in x.get("subs", [])}
        old_subs = {x["key"]: len(x.get("subs", [])) for x in old[name]}
        new[name] = _keys(new[name], name, keep, len(old[name]), old_subs)
    if new["statuses"][0]["done"]:
        raise _bad("statuses", "The first status is the one a new ticket gets: it can't be a finished one.")
    if not any(s["done"] for s in new["statuses"]):
        raise _bad("statuses", "At least one status must mark a ticket finished.")
    if new["statuses"][0].get("pause"):
        raise _bad("statuses", "The first status is the one a new ticket gets: it can't pause the SLA.")
    for s in new["statuses"]:  # a finished status already stops the SLA clock: its pause tick means nothing
        s["pause"] = bool(s.get("pause")) and not s["done"]

    terms: dict[str, str] = {}
    for k, v in new["terms"].items():
        if old["terms"].get(k) != v:  # a rename already saved passes unchanged (a limit lowered later)
            k, v = _word(k, "terms"), _word(v, "terms")
        if any(
            k.casefold() == t.casefold() for t in terms
        ):  # two renames of one word: neither may be lost quietly
            raise _bad("terms", f"'{k}' is renamed twice.")
        if k != v:
            terms[k] = v
    if len(terms) > 200:
        raise _bad("terms", "At most 200 renamed words.")
    new["terms"] = terms
    new["hidden_tabs"] = list(dict.fromkeys(new["hidden_tabs"]))

    rep = new["report"]
    for field, name in (("kind", "types"), ("project", "projects"), ("severity", "severities")):
        keys = {x["key"] for x in new[name]}
        if rep[field] not in keys:  # spelt like the list cleans it ("  Defect" is the item "Defect")
            rep[field] = " ".join(rep[field].replace("\x00", "").split())
        if rep[field] not in keys:
            raise _bad("report", f"Report a problem: pick a {field} from the list.")
    rep["assignee_ids"] = await _active_users(db, rep["assignee_ids"])
    new["p1_alert_user_ids"] = await _active_users(db, new["p1_alert_user_ids"])

    gone = await _in_use(db, old, new)
    if gone:
        raise AppError(
            409,
            "in_use",
            "Some values you removed or changed are still on tickets. Move those tickets first, or rename the value"
            " instead.",
            gone,
        )

    audit_service.record(
        db,
        actor=user,
        action="ticket_settings.update",
        entity_type="ticket_settings",
        entity_id=ROW_ID,
        before=old,
        after=new,
    )
    row.data = new
    row.version = row.version + 1
    await db.commit()
    return await get_settings(db)
