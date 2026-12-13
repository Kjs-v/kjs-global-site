"""The leads page (plan E): website enquiries and imported records in ONE list, with filters; give many at once to
one or more people (one ticket each); download as Excel.

Rules (decided by Vineet, 11-12 Dec 2026):
- Everyone with `leads.view` reads the list (13 Dec): `leads.assign` or `leads.view_all` see every buyer and the
  imported records; others see only buyers whose visible enquiries are theirs or unassigned, and no records.
  Giving and the people list need `leads.assign` (protected); the Excel also `leads.download` (protected). No PIN yet.
- Only UNUSED rows are given: an enquiry still unassigned, open and with no outcome; a record the auto-assign could
  give (_giveable). Rows already with someone are skipped and counted, never moved.
- Split: a number per person, or evenly turn by turn when none is typed.
- Each person's share is one ticket (source "assignment"), closed by itself when nothing in it is still open with them.
- An enquiry given here and still "new" after assign.ini take_back_days working days goes back to unassigned (the
  person gets a bell the working day before), like imported records.
- One buyer = one row (decided 13 Dec): enquiries with the same phone or email are one person (leads.person_id).
  Giving that row gives all their free open enquiries to one colleague. A buyer with an open enquiry held by
  someone is "with someone" and never given again. An imported record whose phone or email matches an enquiry is
  not listed (the enquiry is the buyer). The download stays one row per enquiry.
Reading the list and the download change nothing. Giving out changes only who holds a row (never its details).
"""

import asyncio
import io
import zlib
from datetime import date, datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import (
    Integer,
    String,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    not_,
    null,
    or_,
    select,
    text,
    true,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.jobs.runner import job
from app.models.assignment import AssignmentItem
from app.models.batch import Batch, BuyerRecord
from app.models.catalog import Category
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.models.ticket import Ticket
from app.models.user import User
from app.services import audit_service, lead_person_service, notification_service, ticket_service
from app.services.assign_service import _giveable
from app.services.attendance_service import local_day, to_utc, tz
from app.services.calendar_service import CalendarService, holiday_set

STATES = ("unassigned", "assigned", "closed")
KINDS = ("lead", "record")
KEYS = (
    "lead",
    "record",
    "person",
)  # person:<person_id> = every open enquiry of one buyer (one row on the page)
SOURCES = ("website", "koko", "internal")  # website = every form (enquiry_form, price_sheet...)
PERSON = lead_person_service.PERSON


# ---------- The one list ----------
def sees_all(user: User) -> bool:
    perms = effective_permissions(user)
    return "leads.assign" in perms or "leads.view_all" in perms


def _mine(user: User):
    """The enquiries this person may see (None = all): like the other lead lists, their own + unassigned ones."""
    if sees_all(user):
        return None
    return or_(Lead.assigned_to == user.id, Lead.assigned_to.is_(None))


def _like(v: str) -> str:
    return "%" + v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _same_text(col, v: str):
    return func.lower(func.trim(col)) == v.strip().lower()


MAX_ID = 2**31 - 1


def _lead_free() -> tuple:
    """An enquiry that may be given: nobody has it, still open, no outcome. One place for the list's
    "unassigned" and for assign(), so the two never disagree."""
    return (Lead.assigned_to.is_(None), Lead.status != "closed", Lead.outcome == "")


def _leads_q(f: dict):
    q = select(
        literal("lead", String).label("kind"),
        Lead.id.label("id"),
        Lead.name.label("name"),
        Lead.company.label("company"),
        Lead.email.label("email"),
        Lead.phone.label("phone"),
        Lead.country.label("country"),
        func.coalesce(Category.slug, "").label("category"),
        Lead.status.label("status"),
        Lead.outcome.label("result"),
        Lead.assigned_to.label("person_id"),
        Lead.created_at.label("created_at"),
    ).outerjoin(Category, Category.id == Lead.category_id)
    open_ = Lead.status != "closed"
    if f.get("state") == "unassigned":
        q = q.where(*_lead_free())
    elif f.get("state") == "assigned":
        q = q.where(Lead.assigned_to.is_not(None), open_)
    elif f.get("state") == "closed":
        q = q.where(Lead.status == "closed")
    if f.get("result") is not None:
        q = q.where(Lead.outcome == f["result"])
    if f.get("category"):
        q = q.where(Category.slug == f["category"])
    if f.get("country"):
        q = q.where(_same_text(Lead.country, f["country"]))
    if f.get("person"):
        q = q.where(Lead.assigned_to == f["person"])
    if f.get("q"):
        like = _like(f["q"].strip())
        q = q.where(
            or_(*(c.ilike(like, escape="\\") for c in (Lead.name, Lead.company, Lead.email, Lead.phone)))
        )
    if f.get("ids") is not None:
        q = q.where(Lead.id.in_(f["ids"]))
    q = _source(q, f)
    return _dates(q, Lead.created_at, f)


def _source(q, f: dict):
    if f.get("source") == "website":
        return q.where(Lead.source.not_in(("koko", "internal")))
    if f.get("source") in ("koko", "internal"):
        return q.where(Lead.source == f["source"])
    return q


def _no_matching_lead():
    """An imported record whose phone (6+ digits) or email is also on an enquiry: the enquiry is the buyer, so the
    record is not listed again."""
    rd = func.regexp_replace(BuyerRecord.phone, "[^0-9]", "", "g")
    ld = func.regexp_replace(Lead.phone, "[^0-9]", "", "g")
    same = or_(
        and_(func.length(rd) >= 6, ld == rd),
        and_(BuyerRecord.email != "", func.lower(Lead.email) == func.lower(BuyerRecord.email)),
    )
    return not_(exists(select(Lead.id).where(same)))


_ACTIVE = (
    select(User.id).where(User.status == "active").scalar_subquery()
)  # holders who can still work a buyer


def _people_q(f: dict, user: User):
    """One row per buyer (person). A buyer is listed when any of their enquiries matches the filters (state aside);
    the state is the buyer's: with someone (an open enquiry is held), closed (nothing open), else unassigned (and
    givable when one is free). The row shows the newest enquiry; `n` = how many enquiries the buyer sent."""
    mine = _mine(user)
    matching = _leads_q({**f, "state": None, "person": None}).with_only_columns(PERSON).distinct()
    if mine is not None:
        matching = matching.where(mine)
    if f.get("person"):
        matching = matching.where(Lead.assigned_to == f["person"])
    open_ = Lead.status != "closed"
    agg = (
        select(
            PERSON.label("pid"),
            # What the row shows (count, date) only from enquiries this person may see; the state from all of them
            (func.count().filter(mine) if mine is not None else func.count()).label("n"),
            func.count().filter(open_).label("open_n"),
            func.count().filter(and_(Lead.assigned_to.in_(_ACTIVE), open_)).label("held_n"),
            func.count().filter(and_(*_lead_free())).label("free_n"),
            (func.max(Lead.created_at).filter(mine) if mine is not None else func.max(Lead.created_at)).label(
                "last_at"
            ),
        )
        .group_by(
            PERSON
        )  # every enquiry of the buyer: staff see the buyer's real state (with Priya), never "unassigned"
        .subquery()
    )
    if f.get("state") == "unassigned":
        state = and_(agg.c.held_n == 0, agg.c.free_n > 0)
    elif f.get("state") == "assigned":
        state = agg.c.held_n > 0
    elif f.get("state") == "closed":
        state = agg.c.open_n == 0
    else:
        state = true()
    newest = (
        select(Lead.id).where(PERSON == agg.c.pid).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(1)
    )
    if mine is not None:
        newest = newest.where(mine)
    # Who has the buyer: the newest open enquiry with someone, else (all closed) the newest one that had someone
    holder = (
        select(Lead.assigned_to)
        .where(PERSON == agg.c.pid, Lead.assigned_to.is_not(None))
        .order_by((Lead.status == "closed").asc(), Lead.created_at.desc(), Lead.id.desc())
        .limit(1)
    )
    head = aliased(Lead)
    return (
        select(
            literal("lead", String).label("kind"),
            head.id.label("id"),
            head.name.label("name"),
            head.company.label("company"),
            head.email.label("email"),
            head.phone.label("phone"),
            head.country.label("country"),
            func.coalesce(Category.slug, "").label("category"),
            case((agg.c.open_n == 0, "closed"), (head.status == "closed", "new"), else_=head.status).label(
                "status"
            ),
            head.outcome.label("result"),
            holder.scalar_subquery().label("person_id"),
            agg.c.last_at.label("created_at"),
            agg.c.pid.label("pid"),
            agg.c.n.label("n"),
            head.source.label("source"),
        )
        .select_from(agg)
        .join(head, head.id == newest.scalar_subquery())
        .outerjoin(Category, Category.id == head.category_id)
        .where(agg.c.pid.in_(matching), state)
    )


def _records_q(f: dict):
    q = select(
        literal("record", String).label("kind"),
        BuyerRecord.id.label("id"),
        func.coalesce(func.nullif(func.trim(BuyerRecord.contact_name), ""), BuyerRecord.company).label(
            "name"
        ),
        BuyerRecord.company.label("company"),
        BuyerRecord.email.label("email"),
        BuyerRecord.phone.label("phone"),
        BuyerRecord.country.label("country"),
        BuyerRecord.category.label("category"),
        BuyerRecord.status.label("status"),
        BuyerRecord.result.label("result"),
        Batch.user_id.label("person_id"),
        BuyerRecord.created_at.label("created_at"),
    ).outerjoin(Batch, Batch.id == BuyerRecord.batch_id)
    if f.get("state") == "unassigned":
        q = q.where(*_giveable())
    elif f.get("state") == "assigned":
        q = q.where(BuyerRecord.status.in_(("assigned", "call_back")))
    elif f.get("state") == "closed":
        q = q.where(BuyerRecord.status.in_(("done", "skipped")))
    if f.get("result") is not None:
        q = q.where(BuyerRecord.result == f["result"])
    if f.get("category"):
        q = q.where(BuyerRecord.category == f["category"])
    if f.get("country"):
        q = q.where(_same_text(BuyerRecord.country, f["country"]))
    if f.get("person"):
        q = q.where(Batch.user_id == f["person"])
    if f.get("q"):
        like = _like(f["q"].strip())
        cols = (BuyerRecord.contact_name, BuyerRecord.company, BuyerRecord.email, BuyerRecord.phone)
        q = q.where(or_(*(c.ilike(like, escape="\\") for c in cols)))
    if f.get("ids") is not None:
        q = q.where(BuyerRecord.id.in_(f["ids"]))
    return _dates(q, BuyerRecord.created_at, f)


def _dates(q, col, f: dict):
    if f.get("date_from"):
        q = q.where(col >= to_utc(f["date_from"], "00:00"))
    if f.get("date_to"):
        q = q.where(col < to_utc(f["date_to"] + timedelta(days=1), "00:00"))
    return q


def _check(f: dict) -> None:
    if f.get("source") and f["source"] not in SOURCES:
        raise AppError(422, "bad_filter", "Pick a source from the list.", {"field": "source"})
    if f.get("state") and f["state"] not in STATES:
        raise AppError(422, "bad_filter", "Pick a state from the list.", {"field": "state"})
    if f.get("kind") and f["kind"] not in KINDS:
        raise AppError(422, "bad_filter", "Pick lead or record.", {"field": "kind"})


def _union(user: User, f: dict):
    """Both kinds as one query (records only for someone who may see Auto-assign: its module can be off)."""
    parts = []
    if f.get("kind") in (None, "", "lead"):
        parts.append(_leads_q(f))
    if f.get("kind") in (None, "", "record") and visible(user, "batches") and not f.get("source"):
        parts.append(_records_q(f))
    if not parts:
        return None
    return (union_all(*parts) if len(parts) > 1 else parts[0]).subquery()


def _people_union(user: User, f: dict):
    """The page's list: one row per buyer, then the imported records (one row each), as one query."""
    parts = []
    if f.get("kind") in (None, "", "lead"):
        parts.append(_people_q(f, user))
    if (
        f.get("kind") in (None, "", "record")
        and visible(user, "batches")
        and not f.get("source")
        and sees_all(user)
    ):
        parts.append(
            _records_q(f)
            .where(_no_matching_lead())
            .add_columns(  # the download keeps every record
                cast(null(), Integer).label("pid"),
                literal(1, Integer).label("n"),
                literal("", String).label("source"),
            )
        )
    if not parts:
        return None
    return (union_all(*parts) if len(parts) > 1 else parts[0]).subquery()


async def listing(db: AsyncSession, user: User, f: dict, offset: int = 0) -> dict:
    _check(f)
    u = _people_union(user, f)
    if u is None:
        return {"rows": [], "total": 0}
    total = await db.scalar(select(func.count()).select_from(u))
    newest = f.get("order", "new") != "old"
    q = (
        select(u, User.name.label("person"))
        .outerjoin(User, User.id == u.c.person_id)
        .order_by(u.c.created_at.desc() if newest else u.c.created_at.asc(), u.c.kind, u.c.id)
        .offset(offset)
        .limit(cfg().leads.hub_page_size)
    )
    return {"rows": [_row(r) for r in (await db.execute(q)).mappings().all()], "total": total}


def _row(r) -> dict:
    return {
        # A buyer's row gives all their open enquiries (person:<id>); `id` is their newest enquiry (opens the lead)
        "key": f"person:{r['pid']}" if r["kind"] == "lead" else f"record:{r['id']}",
        "enquiries": r["n"],
        "source": r["source"],
        **{
            k: r[k]
            for k in ("kind", "id", "name", "company", "email", "phone", "country", "category", "status")
        },
        "result": r["result"],
        "person_id": r["person_id"],
        "person": r["person"],
        "created_at": r["created_at"],
    }


async def countries(db: AsyncSession, user: User) -> list[str]:
    """The country values as typed (free text: "UAE" and "United Arab Emirates" are two), for the filter."""
    mine = _mine(user)
    cols = [select(func.trim(Lead.country).label("c")).where(mine if mine is not None else true())]
    if visible(user, "batches") and sees_all(user):  # staff never see the imported records
        cols.append(select(func.trim(BuyerRecord.country).label("c")))
    u = union_all(*cols).subquery()
    rows = await db.scalars(select(u.c.c).where(u.c.c != "").group_by(u.c.c).order_by(u.c.c).limit(500))
    return list(rows)


async def people(db: AsyncSession) -> list[dict]:
    """Who leads can be given to: active, can work on leads; whether they can also take imported records (My
    batches) and whether they are on leave today (the page greys them out; assign() refuses them anyway)."""
    today = local_day(datetime.now(timezone.utc))
    away = set(
        await db.scalars(
            select(LeaveRequest.user_id).where(
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= today,
                LeaveRequest.end_date >= today,
            )
        )
    )
    users = (await db.scalars(select(User).where(User.status == "active").order_by(User.name))).all()
    return [
        {"id": u.id, "name": u.name, "records": visible(u, "batches"), "on_leave": u.id in away}
        for u in users
        if "leads.view" in effective_permissions(u)
    ]


# ---------- Giving out ----------
def _parse_keys(keys: list[str]) -> list[tuple[str, int]]:
    out, seen = [], set()
    for k in keys:
        kind, _, n = k.partition(":")
        if kind not in KEYS or not (n.isascii() and n.isdigit()) or not 0 < int(n) <= MAX_ID:
            raise AppError(422, "bad_key", "Some rows were not understood: reload the page.", {"key": k[:40]})
        if (kind, int(n)) not in seen:
            seen.add((kind, int(n)))
            out.append((kind, int(n)))
    return out


def _shares(free: int, people: list[dict]) -> list[int]:
    """How many each person gets: the typed numbers in order (the last ones get fewer if rows run out), else even
    turn by turn (the first people get one more when it doesn't divide)."""
    if all(p.get("count") is None for p in people):
        return [free // len(people) + (1 if i < free % len(people) else 0) for i in range(len(people))]
    out, left = [], free
    for p in people:
        n = min(p.get("count") or 0, left)
        out.append(n)
        left -= n
    return out


async def assign(db: AsyncSession, actor: User, keys: list[str], people: list[dict]) -> dict:
    items = _parse_keys(keys)
    if not items:
        raise AppError(422, "nothing_picked", "Pick the leads to give first.")
    most = cfg().leads.assign_max
    if len(items) > most:
        raise AppError(422, "too_many", f"At most {most} at a time.", {"max": most})
    ids = [p["user_id"] for p in people]
    if not ids or len(set(ids)) != len(ids):
        raise AppError(422, "bad_people", "Pick each person once.")
    if any(p.get("count") is not None and p["count"] < 0 for p in people):
        raise AppError(422, "bad_people", "A number can't be below zero.")
    if any(k == "record" for k, _ in items) and not visible(actor, "batches"):
        raise AppError(403, "forbidden", "Imported records are switched off for you.")
    # Same lock as the auto-assign run: a record is never given by both at once
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"auto_assign")})
    # The people first (shared lock, id order), then the rows: disabling someone waits for this, or this for it,
    # so nothing lands on a just-disabled account (the same order as lead_service.assign)
    targets = {
        u.id: u
        for u in (
            await db.scalars(
                select(User)
                .where(User.id.in_(ids))
                .order_by(User.id)
                .with_for_update(read=True)
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    today = local_day(datetime.now(timezone.utc))
    away = set(
        await db.scalars(
            select(LeaveRequest.user_id).where(
                LeaveRequest.user_id.in_(ids),
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= today,
                LeaveRequest.end_date >= today,
            )
        )
    )
    for uid in ids:
        u = targets.get(uid)
        if u is None or u.status != "active":
            raise AppError(422, "bad_user", "Pick active colleagues only.", {"user_id": uid})
        if "leads.view" not in effective_permissions(u):
            raise AppError(422, "bad_user", f"{u.name} can't work on leads.", {"user_id": uid})
        if uid in away:
            raise AppError(422, "on_leave", f"{u.name} is on leave today.", {"user_id": uid})
        if any(k == "record" for k, _ in items) and not visible(u, "batches"):
            # Records go into their batch: someone who can't open My batches would hold them (and be blocked
            # from new batches) for nothing
            raise AppError(
                422,
                "no_batches",
                f"{u.name} can't open My batches: give them enquiries only.",
                {"user_id": uid},
            )
    # One buyer = one person: an enquiry key (old tabs) stands for its buyer too. A buyer is given whole (every free
    # open enquiry, to one colleague) and only when none of their open enquiries is with someone.
    lead_ids = [n for k, n in items if k == "lead"]
    pid_of = (
        dict((await db.execute(select(Lead.id, PERSON).where(Lead.id.in_(lead_ids)))).all())
        if lead_ids
        else {}
    )
    order: list[int] = []  # buyers in the order picked, once each
    for k, n in items:
        p = pid_of.get(n) if k == "lead" else n if k == "person" else None
        if p is not None and p not in order:
            order.append(p)
    # Lock every enquiry of those buyers (id order: two admins at once never deadlock)
    locked = (
        (
            await db.scalars(
                select(Lead)
                .where(PERSON.in_(order))
                .order_by(Lead.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).all()
        if order
        else []
    )
    by_person: dict[int, list[Lead]] = {}
    for x in locked:
        by_person.setdefault(x.person_id or x.id, []).append(x)
    held_by = {x.assigned_to for x in locked if x.assigned_to is not None}
    active = (
        set(await db.scalars(select(User.id).where(User.id.in_(held_by), User.status == "active")))
        if held_by
        else set()
    )
    people_free: dict[int, list[Lead]] = {}
    for p in order:
        group = by_person.get(p, [])
        if any(x.assigned_to in active and x.status != "closed" for x in group):
            continue  # the buyer is with someone: skipped, never moved
        free_ones = [x for x in group if x.assigned_to is None and x.status != "closed" and x.outcome == ""]
        if free_ones:
            people_free[p] = free_ones
    rec_ids = sorted(n for k, n in items if k == "record")
    recs = (
        {
            x.id: x
            for x in (
                await db.scalars(
                    # Free ones only: a record in someone's batch is never locked here (its batch is locked first by
                    # update_record and take_back: locking it here too could deadlock)
                    select(BuyerRecord)
                    .where(BuyerRecord.id.in_(rec_ids), *_giveable())
                    .order_by(BuyerRecord.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).all()
        }
        if rec_ids
        else {}
    )
    # Only what the locked queries found free, in the order the admin picked (newest first, oldest first...)
    free: list[tuple[str, object]] = []
    done: set[int] = set()
    for k, n in items:
        if k == "record":
            if (r := recs.get(n)) is not None:
                free.append(("record", r))
            continue
        p = pid_of.get(n) if k == "lead" else n
        if p in people_free and p not in done:
            done.add(p)
            free.append(("person", people_free[p]))
    shares = _shares(len(free), people)
    now = datetime.now(timezone.utc)
    given, pos = [], 0
    for p, share in zip(people, shares):
        mine = free[pos : pos + share]
        pos += share
        if not mine:
            continue
        u = targets[p["user_id"]]
        batch = None
        for kind, x in mine:
            if kind == "person":
                for e in x:
                    e.assigned_to, e.handed_at, e.handed_warned_on = u.id, now, None
                    db.add(
                        LeadNote(
                            lead_id=e.id, user_id=actor.id, kind="handover", text=f"Assigned to {u.name}"
                        )
                    )
            else:
                if batch is None:
                    # Into their open batch (one at a time per person), else a new one for today
                    batch = await db.scalar(
                        select(Batch).where(Batch.user_id == u.id, Batch.status == "open").with_for_update()
                    )
                    if batch is None:
                        batch = Batch(user_id=u.id, day=today, size=0, status="open")
                        db.add(batch)
                        await db.flush()
                x.status, x.batch_id, x.assigned_at = "assigned", batch.id, now
                batch.size += 1
        n_leads = sum(len(x) for k, x in mine if k == "person")  # enquiries (a buyer may have sent several)
        n_recs = sum(1 for k, _ in mine if k == "record")
        what = ", ".join(
            x for x in (f"{n_leads} enquiries" if n_leads else "", f"{n_recs} records" if n_recs else "") if x
        )
        t = await ticket_service.work_ticket(
            db,
            actor,
            title=f"{len(mine)} leads from {actor.name}, {today:%d %b}",
            description=(
                f"{what} given to {u.name} from the leads page. Work them on My leads / My batches. This ticket closes"
                " by itself when none of them is still open with you."
            ),
            assignee_ids=[u.id],
            source="assignment",
            page_path="/employee/dashboard",
        )
        if t:
            for kind, x in mine:
                for e in x if kind == "person" else [x]:
                    db.add(
                        AssignmentItem(
                            ticket_id=t["id"],
                            user_id=u.id,
                            lead_id=e.id if kind == "person" else None,
                            record_id=e.id if kind == "record" else None,
                        )
                    )
        notification_service.notify(
            db,
            [u.id],
            "lead.assigned",
            f"{len(mine)} leads given to you",
            f"From {actor.name}: {what}.",
            "/employee/dashboard",
        )
        given.append(
            {"user_id": u.id, "name": u.name, "leads": n_leads, "records": n_recs, "ticket_id": t and t["id"]}
        )
    audit_service.record(
        db,
        actor=actor,
        action="leads.bulk_assigned",
        entity_type="lead",
        after={
            "given": [{k: g[k] for k in ("user_id", "leads", "records", "ticket_id")} for g in given],
            "leads": [e.id for k, x in free[:pos] if k == "person" for e in x],
            "records": [x.id for k, x in free[:pos] if k == "record"],
            "skipped": len(items) - len(free),
        },
    )
    await db.commit()
    return {"given": given, "skipped": len(items) - len(free), "not_given": len(free) - pos}


# ---------- Closing assignment tickets ----------
async def close_finished(db: AsyncSession, actor: User | None, ticket_ids: list[int] | None = None) -> int:
    """Assignment tickets with nothing still open with their person get closed. An enquiry is open while it is
    with them and not closed; a record while it is with them and not worked. ticket_ids=None: every open one."""
    # Per ticket: is any of its items still open with its person? (an alias: the outer query reads the same table)
    it = aliased(AssignmentItem)
    open_lead = select(Lead.id).where(
        Lead.id == it.lead_id, Lead.assigned_to == it.user_id, Lead.status != "closed"
    )
    open_rec = (
        select(BuyerRecord.id)
        .join(Batch, Batch.id == BuyerRecord.batch_id)
        .where(BuyerRecord.id == it.record_id, BuyerRecord.status == "assigned", Batch.user_id == it.user_id)
    )
    still = select(it.ticket_id).where(or_(open_lead.exists(), open_rec.exists())).correlate_except(it)
    q = (
        select(AssignmentItem.ticket_id)
        .join(Ticket, Ticket.id == AssignmentItem.ticket_id)
        .where(Ticket.done_at.is_(None), Ticket.deleted_at.is_(None), AssignmentItem.ticket_id.not_in(still))
        .distinct()
    )
    if ticket_ids is not None:
        if not ticket_ids:
            return 0
        q = q.where(AssignmentItem.ticket_id.in_(ticket_ids))
    n = 0
    for tid in sorted(await db.scalars(q)):
        n += await ticket_service.close_work(db, actor, tid, "None of its leads is still open.")
    return n


async def tickets_of(
    db: AsyncSession, *, lead_id: int | None = None, record_id: int | None = None
) -> list[int]:
    col, v = (AssignmentItem.lead_id, lead_id) if lead_id else (AssignmentItem.record_id, record_id)
    return list(await db.scalars(select(AssignmentItem.ticket_id).where(col == v)))


# ---------- Take-back of enquiries given from here ----------
@job("leads_take_back")
async def leads_take_back(db: AsyncSession) -> dict:
    """Enquiries given from the leads page with no reply in time go back to the list; their tickets close."""
    return await take_back_leads(db, datetime.now(timezone.utc))


async def take_back_leads(db: AsyncSession, now: datetime) -> dict:
    """Enquiries given from the leads page and still "new" after take_back_days working days go back to unassigned
    (visible to everyone with leads.view again); the working day before, one bell a day. The caller commits.
    By buyer (one buyer = one person): a buyer's open enquiries with that colleague go back together, and only when
    every one of them is still "new" (one answered = the colleague is working the buyer: nothing goes back). The
    clock is the latest give. Then buyers split between a colleague and the free list are joined (old data)."""
    today, days = local_day(now), cfg().assign.take_back_days
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    given = (
        await db.execute(
            select(PERSON, Lead.assigned_to, func.max(Lead.handed_at))
            .where(Lead.handed_at.is_not(None), Lead.status == "new", Lead.assigned_to.is_not(None))
            .group_by(PERSON, Lead.assigned_to)
            .order_by(PERSON)
        )
    ).all()
    back: dict[int, list[int]] = {}
    warn: dict[int, int] = {}
    away_of: dict[int, set] = {}
    for pid, uid, handed in given:
        # Every open enquiry of this buyer with this colleague, locked (being saved right now: checked next run)
        mine_q = (
            select(Lead)
            .where(PERSON == pid, Lead.assigned_to == uid, Lead.status != "closed")
            .order_by(Lead.id)
        )
        group = (await db.scalars(mine_q.with_for_update(skip_locked=True))).all()
        total = await db.scalar(select(func.count()).select_from(mine_q.subquery()))
        if len(group) != total or not group or any(x.status != "new" or x.handed_at is None for x in group):
            # one is being saved, the colleague answered the buyer, or one was never on the clock (their own typed-in
            # lead, a hand-over): nothing goes back
            continue
        if uid not in away_of:
            away_of[uid] = await _away(db, uid, today, holidays)
        due = CalendarService.add_working_days(local_day(handed), days, away_of[uid])
        if today >= due:
            for x in group:
                db.add(
                    LeadNote(
                        lead_id=x.id,
                        user_id=uid,
                        kind="handover",
                        text=f"Taken back: no reply in {days} working days",
                    )
                )
                x.assigned_to, x.handed_at, x.handed_warned_on = None, None, None
                back.setdefault(uid, []).append(x.id)
        elif (
            today not in away_of[uid]
            and CalendarService.add_working_days(today, 1, away_of[uid]) >= due
            and any(x.handed_warned_on != today for x in group)
        ):
            for x in group:
                x.handed_warned_on = today
            warn[uid] = warn.get(uid, 0) + len(group)
    for uid, n in warn.items():
        notification_service.notify(
            db,
            [uid],
            "lead.take_back_soon",
            f"{n} leads will be taken back tomorrow",
            "Reply to each one today, or they go back to the list for others.",
            "/employee/dashboard",
        )
    for uid, ids in back.items():
        notification_service.notify(
            db,
            [uid],
            "lead.taken_back",
            f"{len(ids)} leads taken back",
            f"No reply after {days} working days, so they are open to others again.",
            "/employee/dashboard",
        )
        audit_service.record(
            db,
            actor=None,
            action="leads.taken_back",
            entity_type="lead",
            after={"leads": ids, "user_id": uid, "days": days},
        )
    await db.flush()
    joined = 0
    for pid in await lead_person_service.split_people(db):
        _, moved = await lead_person_service.join_holder(db, pid)
        joined += len(moved)
    closed = await close_finished(db, None)
    return {
        "leads_back": sum(len(v) for v in back.values()),
        "leads_warned": sum(warn.values()),
        "leads_joined": joined,
        "tickets_closed": closed,
    }


async def _away(db: AsyncSession, user_id: int, today: date, holidays: set) -> set:
    away = set(holidays)
    for lv in (
        await db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.user_id == user_id,
                LeaveRequest.status == "approved",
                LeaveRequest.end_date >= today - timedelta(days=60),
            )
        )
    ).all():
        d = lv.start_date
        while d <= lv.end_date:
            away.add(d)
            d += timedelta(days=1)
    return away


# ---------- Excel ----------
HEADS = [
    "Kind",
    "Name",
    "Company",
    "Email",
    "Phone",
    "Country",
    "Category",
    "Status",
    "Result",
    "Person",
    "Created",
]


async def excel(db: AsyncSession, user: User, f: dict) -> bytes:
    _check(f)
    u = _union(user, f)
    if u is None:
        return await asyncio.to_thread(_book, [])
    n = await db.scalar(select(func.count()).select_from(u))
    most = cfg().leads.download_max_rows
    if n > most:
        raise AppError(
            422, "too_many", f"{n} rows match: narrow the filters to {most} or fewer.", {"max": most}
        )
    rows = (
        (
            await db.execute(
                select(u, User.name.label("person"))
                .outerjoin(User, User.id == u.c.person_id)
                .order_by(u.c.created_at.desc())
            )
        )
        .mappings()
        .all()
    )
    out = [
        [
            "Enquiry" if r["kind"] == "lead" else "Imported record",
            r["name"],
            r["company"],
            r["email"],
            r["phone"],
            r["country"],
            r["category"],
            (r["status"] or "").replace("_", " "),
            r["result"],
            r["person"] or "",
            r["created_at"].astimezone(tz()).strftime("%Y-%m-%d %H:%M"),
        ]
        for r in rows
    ]
    return await asyncio.to_thread(_book, out)  # openpyxl is slow and blocking: never on the event loop


def _text(ws, v):
    """Plain text as is; text Excel would read as a formula ("=", "+", "-", "@" first) in a cell marked text."""
    v = ILLEGAL_CHARACTERS_RE.sub("", str(v or ""))
    if v[:1] not in ("=", "+", "-", "@"):
        return v
    c = WriteOnlyCell(ws, value=v)
    c.data_type = "s"  # text only, never a formula
    return c


def _book(rows: list[list]) -> bytes:
    """Streamed (write-only): each row is written once, never read back, so 20 000 rows take seconds and little
    memory (a normal sheet re-scans every cell per row)."""
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Leads")
    for i, h in enumerate(HEADS, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, len(h) + 4)
    ws.freeze_panes = "A2"
    font = Font(bold=True, color="FFFFFF")
    fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    heads = []
    for h in HEADS:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = font, fill
        heads.append(c)
    ws.append(heads)
    for row in rows:
        ws.append([_text(ws, v) for v in row])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
