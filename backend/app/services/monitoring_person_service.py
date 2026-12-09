"""Employee Monitoring, One employee: one person's day, our own data joined with the monitoring server's.

The same rules as Team today (monitoring_team_service): admins see everyone, others the people who report to them, and of
those attendance only with attendance.manage, work and leads only with leads.view_all, tasks only with tasks.assign. Our
part never depends on the monitoring server. Chats are never shown here (backlog I16).

Screenshots: admins only, and the monitoring server asks for their linked owner / HR / IT account too. Every look is in the
activity log.
"""

import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.attendance import AttendancePunch
from app.models.breaks import Break
from app.models.lead import Lead, LeadNote
from app.models.task import Task
from app.models.user import User
from app.services import attendance_service as att
from app.services import audit_service, break_service, lead_service
from app.services import monitoring_service as svc
from app.services import monitoring_team_service as team_svc

NOTE_TEXT = {
    "call": "Call logged",
    "email": "Email logged",
    "handover": "Handed over",
    "outcome": "Outcome saved",
}
MERGE_GAP = timedelta(seconds=90)  # two spans of one app this close together are one line of the timeline


async def people(db: AsyncSession, user: User) -> dict:
    """Who this user may open (for the search box)."""
    q = (
        select(User.id, User.name, User.employee_code)
        .where(User.status == "active")
        .order_by(User.name, User.id)
    )
    if user.role != "admin":
        q = q.where(User.reporting_to == user.id)
    return {"people": [{"id": i, "name": n, "employee_code": c} for i, n, c in (await db.execute(q)).all()]}


async def target(db: AsyncSession, user: User, user_id: int) -> User:
    """The person, if this user may see them."""
    person = await db.get(User, user_id)
    if person is None or (user.role != "admin" and person.reporting_to != user.id):
        raise AppError(404, "not_found", "No such employee, or not one of the people who report to you.")
    return person


def _merge(spans: list[dict]) -> list[dict]:
    """Laptop activity as lines: the same app or site, with only short gaps, is one line. Sites are lines of their own."""
    out: list[dict] = []
    for s in sorted(spans, key=lambda x: x["started_at"]):
        label = (
            "Idle"
            if s.get("is_idle")
            else (s.get("domain") if s.get("source") == "web" else s.get("app_name")) or "Unknown"
        )
        start, end = (datetime.fromisoformat(s[k]) for k in ("started_at", "ended_at"))
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("a time without a zone")
        last = next((x for x in reversed(out) if x["source"] == s.get("source")), None)
        if last and last["label"] == label and start - last["end"] <= MERGE_GAP:
            # without the gap, and not twice: two laptops can be used at once
            last["seconds"] += max(0.0, (end - max(start, last["end"])).total_seconds())
            last["end"] = max(last["end"], end)
        else:
            out.append(
                {
                    "source": s.get("source"),
                    "label": label,
                    "start": start,
                    "end": end,
                    "seconds": (end - start).total_seconds(),
                }
            )
    return out


async def _breaks(db: AsyncSession, u: User, t0: datetime, t1: datetime, now: datetime) -> list[Break]:
    """Every break that touches this day: a night shift's break after midnight belongs to the next day's bar. One left
    open on an earlier day counts only while it is the break they are on now (else it was forgotten)."""
    rows = (
        await db.scalars(
            select(Break)
            .where(
                Break.user_id == u.id, Break.started_at < t1, Break.ended_at.is_(None) | (Break.ended_at > t0)
            )
            .order_by(Break.started_at)
        )
    ).all()
    on_now = await break_service.current(db, u.id, now) if t0 <= now < t1 else None
    return [b for b in rows if b.ended_at or b.started_at >= t0 or (on_now is not None and on_now.id == b.id)]


async def _crm_events(
    db: AsyncSession,
    u: User,
    t0: datetime,
    t1: datetime,
    now: datetime,
    attendance: bool,
    work: bool,
    tasks: bool,
) -> list[dict]:
    items: list[dict] = []
    if work:
        for n, name in (
            await db.execute(
                select(LeadNote, Lead.name)
                .join(Lead, Lead.id == LeadNote.lead_id)
                .where(LeadNote.user_id == u.id, LeadNote.created_at >= t0, LeadNote.created_at < t1)
            )
        ).all():
            text = f"{NOTE_TEXT.get(n.kind, 'Note added')} on {name}"
            items.append(
                {"at": n.created_at, "from": "crm", "text": f"{text}: {n.text[:200]}" if n.text else text}
            )
    if tasks:
        for t in (
            await db.scalars(
                select(Task).where(
                    Task.assignee_id == u.id,
                    Task.status == "done",
                    Task.completed_at >= t0,
                    Task.completed_at < t1,
                )
            )
        ).all():
            items.append({"at": t.completed_at, "from": "crm", "text": f"Task finished: {t.title}"})
    if attendance:
        for p in (
            await db.scalars(
                select(AttendancePunch).where(
                    AttendancePunch.user_id == u.id,
                    AttendancePunch.punched_at >= t0,
                    AttendancePunch.punched_at < t1,
                )
            )
        ).all():
            items.append(
                {
                    "at": p.punched_at,
                    "from": "attendance",
                    "text": "Checked in" if p.punch_type == "in" else "Checked out",
                }
            )
        for b in await _breaks(db, u, t0, t1, now):
            if b.started_at >= t0:
                items.append({"at": b.started_at, "from": "attendance", "text": "Break started"})
            if b.ended_at and b.ended_at < t1:
                items.append({"at": b.ended_at, "from": "attendance", "text": "Back from break"})
    return items


LATE_FIRST = {"overdue": 0, "due_soon": 1}


async def _leads_and_tasks(
    db: AsyncSession,
    u: User,
    t0: datetime,
    t1: datetime,
    now: datetime,
    size: int,
    work: bool,
    see_tasks: bool,
) -> dict:
    """Cut to `size` rows each: late leads and the longest untouched first, then tasks finished that day first."""
    holidays = await att.holiday_set(db, now.year - 1, now.year + 1)
    leads = (
        (await db.scalars(select(Lead).where(Lead.assigned_to == u.id, Lead.status != "closed"))).all()
        if work
        else []
    )
    tasks = (
        (
            await db.scalars(
                select(Task)
                .where(
                    Task.assignee_id == u.id,
                    (Task.status != "done") | ((Task.completed_at >= t0) & (Task.completed_at < t1)),
                )
                .order_by(Task.status != "done", Task.due_at.is_(None), Task.due_at, Task.id)
                .limit(size + 1)
            )
        ).all()
        if see_tasks
        else []
    )
    rows = []
    for lead in leads:
        s = lead_service.sla(lead, now, holidays)
        rows.append(
            {
                "id": lead.id,
                "name": lead.name,
                "status": lead.status,
                "sla": s["sla_state"],
                "sla_label": s["sla_label"],
                "updated_at": lead.updated_at,
            }
        )
    rows.sort(key=lambda r: (LATE_FIRST.get(r["sla"], 2), r["updated_at"]))
    return {
        "more_leads": len(rows) > size,
        "more_tasks": len(tasks) > size,
        "leads": rows[:size],
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "due_at": t.due_at,
                "completed_at": t.completed_at,
            }
            for t in tasks[:size]
        ],
    }


def _unknown_person(e: AppError, u: User) -> bool:
    """The monitoring server's own "I don't know this person" (no laptop ever), not a 404 from a proxy or an old version."""
    return e.code == "monitoring_not_found" and e.message == f"employee {u.id} not found"


def _checked(data: dict) -> dict:
    """The monitoring server's answer, if it has the shape the page draws (else ValueError: shown as "not answering")."""
    live = data["live"]
    if not (
        isinstance(data["spans"], list)
        and isinstance(data["locks"], list)
        and isinstance(data["alerts"], list)
        and isinstance(data["kept"]["screenshots_days"], int)
        and (live is None or isinstance(live["devices"], list))
        and (data["day"] is None or isinstance(data["day"], dict))
    ):
        raise ValueError("unexpected answer")
    return data


async def person(db: AsyncSession, user: User, user_id: int, day: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = att.local_day(now)
    if day > today:
        raise AppError(422, "future_day", "Pick today or an earlier day.")
    u = await target(db, user, user_id)
    perms = svc.perms(user)
    see_attendance = "attendance.manage" in perms and visible(user, "attendance")
    see_work = "leads.view_all" in perms
    see_tasks = "tasks.assign" in perms  # the same permission as the Tasks page: a to-do may be private
    t0, t1 = att.to_utc(day, "00:00"), att.to_utc(day + timedelta(days=1), "00:00")
    size = cfg().monitoring_link.person_list_size

    attendance = (await team_svc._attendance(db, [u], day, now))[u.id] if see_attendance else None
    work = (await team_svc._work(db, [u.id], day, day == today, now))[u.id] if see_work else None
    week = await att.week(db, u.id, day, now) if see_attendance else None
    lists = (
        await _leads_and_tasks(db, u, t0, t1, now, size, see_work, see_tasks)
        if see_work or see_tasks
        else None
    )
    events = await _crm_events(db, u, t0, t1, now, see_attendance, see_work, see_tasks)
    breaks = []
    if see_attendance:
        on_now = await break_service.current(db, u.id, now)
        for b in await _breaks(db, u, t0, t1, now):
            open_now = b.ended_at is None and on_now is not None and on_now.id == b.id
            breaks.append({"start": b.started_at, "end": b.ended_at or (now if open_now else None)})
    manager = await db.scalar(select(User.name).where(User.id == u.reporting_to)) if u.reporting_to else None

    await svc._let_go(db)
    link, laptop, lines, spans = "ok", None, [], []
    try:
        laptop = _checked(
            await svc.call(
                "GET",
                "/api/crm/person-day",
                params={"employee_id": str(u.id), "date": day.isoformat()},
                timeout=cfg().monitoring_link.team_timeout_seconds,
            )
        )
        spans = laptop.pop("spans")
        lines = _merge(spans)
    except AppError as e:
        link = (
            "ok" if _unknown_person(e, u) else "not_set_up" if e.code == "monitoring_not_set_up" else "down"
        )
        laptop = None
    except (ValueError, TypeError, KeyError, AttributeError):
        link, laptop, lines, spans = "down", None, [], []

    live = (laptop or {}).get("live") or {}
    has_laptop = bool(live.get("devices"))
    now_state = team_svc._now_state(
        attendance, {"status": live.get("status"), "online": bool(live.get("online"))} if has_laptop else None
    )
    timeline = sorted(
        events
        + [
            {
                "at": x["start"],
                "from": "laptop",
                "minutes": max(1, round((x["end"] - x["start"]).total_seconds() / 60)),
                "seconds": round(x["seconds"]),
                "source": x["source"],
                "text": x["label"],
            }
            for x in lines
        ],
        key=lambda i: i["at"],
        reverse=True,
    )
    return {
        "user": {
            "id": u.id,
            "name": u.name,
            "department": u.branch,
            "job_title": u.job_title,
            "manager": manager,
            "status": u.status,
        },
        "day": day,
        "today": day == today,
        "now": now_state if day == today else None,
        "link": link,
        "sees": {
            "attendance": see_attendance,
            "work": see_work,
            "tasks": see_tasks,
            "screenshots": user.role == "admin",
        },
        "attendance": attendance,
        "work": work,
        "week": week,
        "breaks": breaks,
        "lists": lists,
        "laptop": laptop,
        "bar": [
            {
                "start": s["started_at"],
                "end": s["ended_at"],
                "source": s.get("source"),
                "kind": "idle" if s.get("is_idle") else s.get("category") or "neutral",
            }
            for s in spans
        ],
        "timeline": timeline,
        "timeline_page_size": cfg().monitoring_link.timeline_page_size,
    }


# ---------- Screenshots ----------
def _admin_only(user: User) -> None:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can see screenshots.")


async def screenshots(db: AsyncSession, user: User, user_id: int, day: date) -> dict:
    _admin_only(user)
    u = await target(db, user, user_id)
    audit_service.record(
        db,
        actor=user,
        action="monitoring.screenshots_viewed",
        entity_type="user",
        entity_id=u.id,
        after={"day": day.isoformat()},
    )
    await db.commit()  # recorded before they are shown
    try:
        return await svc.call(
            "GET",
            "/api/crm/screenshots",
            params={"employee_id": str(u.id), "date": day.isoformat()},
            actor=user,
            timeout=cfg().monitoring_link.team_timeout_seconds,
        )
    except AppError as e:
        if _unknown_person(e, u):
            return {"screenshots": []}
        if e.code == "monitoring_forbidden":
            raise AppError(
                403, "not_linked", "Your admin account is not linked to a monitoring account yet."
            ) from e
        if e.code == "monitoring_not_found":
            raise AppError(
                503,
                "monitoring_unreachable",
                "The monitoring server is not answering. Try again in a minute.",
            ) from e
        raise


# ---------- Open apps and tabs ----------
def _checked_items(data: dict) -> dict:
    """The monitoring server's list, if it has the shape the page draws (else ValueError). Times are written again, in the
    one way every browser reads."""
    if not isinstance(data["items"], list) or not isinstance(data["kept_days"], int):
        raise ValueError("unexpected answer")
    items = []
    for i in data["items"]:
        row = {k: i.get(k) for k in ("kind", "app_name", "title", "domain", "url", "system", "sound_sec")}
        if (
            row["kind"] not in ("window", "tab", "program")
            or not isinstance(row["sound_sec"], int)
            or not all(
                row[k] is None or isinstance(row[k], str) for k in ("app_name", "title", "domain", "url")
            )
        ):
            raise ValueError("unexpected answer")
        for k in ("started_at", "ended_at"):
            at = datetime.fromisoformat(i[k])
            if at.tzinfo is None:
                raise ValueError("a time without a zone")
            row[k] = at.astimezone(timezone.utc).isoformat()
        items.append({**row, "system": bool(row["system"])})
    return {"items": items, "cut": bool(data["cut"]), "kept_days": data["kept_days"]}


async def open_items(
    db: AsyncSession, user: User, user_id: int, day: date, kind: str | None, q: str | None, system: bool
) -> dict:
    """Everything that was open that day (never counted as work). The same rules as screenshots: titles can be private."""
    if user.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can see open apps and tabs.")
    u = await target(db, user, user_id)
    q = (q or "").replace("\x00", "").strip()  # Postgres has no NUL
    asked = {
        "day": day.isoformat(),
        **({"kind": kind} if kind else {}),
        **({"search": q} if q else {}),
        **({"system": True} if system else {}),
    }
    audit_service.record(
        db, actor=user, action="monitoring.open_items_viewed", entity_type="user", entity_id=u.id, after=asked
    )
    await db.commit()  # recorded before they are shown
    params = {"employee_id": str(u.id), "date": day.isoformat()}
    if kind:
        params["kind"] = kind
    if q:
        params["q"] = q
    if system:
        params["system"] = "true"
    try:
        return _checked_items(
            await svc.call(
                "GET",
                "/api/crm/open-items",
                params=params,
                actor=user,
                timeout=cfg().monitoring_link.team_timeout_seconds,
            )
        )
    except AppError as e:
        if _unknown_person(e, u):
            return {"items": [], "cut": False, "kept_days": 0}
        if e.code == "monitoring_forbidden":
            raise AppError(
                403, "not_linked", "Your admin account is not linked to a monitoring account yet."
            ) from e
        if e.code == "monitoring_not_found":
            raise AppError(
                503, "monitoring_unreachable", "The monitoring server has no list of open apps yet."
            ) from e
        raise
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
        raise AppError(
            503, "monitoring_unreachable", "The monitoring server is not answering. Try again in a minute."
        ) from e


async def screenshot(db: AsyncSession, user: User, user_id: int, shot: str, kind: str) -> bytes:
    _admin_only(user)
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", shot) or kind not in ("thumb", "full"):
        raise AppError(404, "not_found", "No such picture.")
    u = await target(db, user, user_id)
    if kind == "full":
        audit_service.record(
            db,
            actor=user,
            action="monitoring.screenshot_opened",
            entity_type="user",
            entity_id=u.id,
            after={"screenshot": shot},
        )
    await db.commit()
    return await svc.call_bytes(
        f"/api/crm/screenshots/{shot}/{kind}", params={"employee_id": str(u.id)}, actor=user
    )
