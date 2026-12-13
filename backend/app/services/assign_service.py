"""Auto-assign: import buyer records (Excel/CSV), then hand them out in batches.

Rules (config/assign.ini):
- Only to staff who are active, checked in today, have "receiving tasks" on, and have at
  least one category (backlog D10).
- One open batch per person at a time; at most max_batches_per_day per day.
- A batch is up to batch_size records from the person's categories, oldest first.
- Fair: people with fewer batches today go first.
- Fresh records (never given out) go first; records taken back come after, and never to the person they came from.
- Take-back: a record with no outcome after take_back_days working days goes back to the pool. Its person gets a
  bell the working day before. A batch with nothing left to work becomes "returned", so its person can get a new one.
- Call back: a record marked "call back" gets a date and status call_back. It stays with its person (its batch no
  longer waits for it); that day they get a bell, and with no outcome take_back_days working days later it goes
  back to the pool like any other.
- The `auto_assign` job runs between work_start and work_end; "Run now" works any time.
Records are locked with FOR UPDATE SKIP LOCKED, so two runs can never give one record twice.
"""

import asyncio
import csv
import io
import logging
import re
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone

from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import and_, case, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import modules
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.outcomes import KEYS as OUTCOME_KEYS
from app.core.outcomes import WASTE
from app.jobs.runner import job
from app.models.attendance import Attendance
from app.models.batch import Batch, BuyerRecord, RecordList
from app.models.catalog import Category
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.user import User
from app.schemas.lead import InternalLeadIn
from app.services import audit_service, lead_service, notification_service, ticket_service
from app.services.attendance_service import local_day, to_utc, tz
from app.services.calendar_service import CalendarService, holiday_set

log = logging.getLogger(__name__)
MAX_COLS = 30  # most rows: config/assign.ini import_max_rows
SCAN_LIMIT = 200_000  # lines looked at, empty ones included; past this the file is refused, never cut
MAX_UNZIPPED_MB = 60  # an .xlsx is a zip: a small file can unpack to gigabytes ("zip bomb")
COLUMNS = {  # our field -> header names people actually use
    "company": ("company", "company name", "business", "buyer", "name"),
    "contact_name": ("contact", "contact name", "person", "contact person"),
    "email": ("email", "e-mail", "mail"),
    "phone": ("phone", "mobile", "whatsapp", "tel", "telephone"),
    "country": ("country",),
    "website": ("website", "url", "site", "web"),
    "category": ("category", "product category"),
    "notes": ("notes", "remarks", "comment", "comments"),
}
LIMITS = {
    "company": 200,
    "contact_name": 120,
    "email": 255,
    "phone": 40,
    "country": 80,
    "website": 255,
    "category": 60,
}


# ---------- Import ----------
def _non_empty(rows, max_rows: int) -> list[list[str]]:
    """The header + data rows, skipping empty ones (Excel often carries empty formatted rows, also between
    real ones). Stops one row past max_rows (the caller refuses the file). Reaching SCAN_LIMIT lines first
    means we can't know every row is there: refused, never a partial import."""
    out: list[list[str]] = []
    for n, row in enumerate(rows):
        if n >= SCAN_LIMIT:
            raise AppError(
                422,
                "too_many_rows",
                f"This file has more than {SCAN_LIMIT} lines (empty ones "
                "included). Please delete the empty rows or split the file.",
            )
        if any(row):
            out.append(row)
            if len(out) > max_rows + 1:  # header + one row too many
                break
    return out


def read_rows(filename: str, data: bytes) -> list[dict]:
    """Excel (.xlsx) or CSV -> list of {field: text}. The first row must be the headers."""
    max_rows = cfg().assign.import_max_rows  # config/assign.ini
    name = filename.lower()
    if name.endswith(".xlsx"):
        try:
            unzipped = sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist())
        except zipfile.BadZipFile as e:
            raise AppError(422, "bad_file", "Could not read this Excel file.") from e
        if unzipped > MAX_UNZIPPED_MB * 1024 * 1024:
            raise AppError(422, "bad_file", "This Excel file is too big. Please split it into smaller files.")
        try:
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            table = _non_empty(
                (
                    [("" if c is None else str(c)).strip() for c in row]
                    for row in ws.iter_rows(max_col=MAX_COLS, values_only=True)
                ),
                max_rows,
            )
        except AppError:
            raise
        except Exception as e:  # openpyxl raises many types for a bad file
            raise AppError(422, "bad_file", "Could not read this Excel file.") from e
    elif name.endswith(".csv"):
        try:
            reader = csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
            table = _non_empty(([c.strip() for c in row[:MAX_COLS]] for row in reader), max_rows)
        except csv.Error as e:
            raise AppError(422, "bad_file", "Could not read this CSV file.") from e
    else:
        raise AppError(422, "bad_file", "Please upload an .xlsx or .csv file.")
    if not table:
        return []
    if len(table) - 1 > max_rows:
        # Never cut silently: the manager would think every buyer was imported.
        raise AppError(
            422,
            "too_many_rows",
            f"This file has more than {max_rows} rows. Please split it into files of up to {max_rows} rows.",
        )
    headers = [h.lower() for h in table[0]]
    index = {
        field: next((headers.index(a) for a in aliases if a in headers), None)
        for field, aliases in COLUMNS.items()
    }
    if index["company"] is None:
        raise AppError(422, "bad_file", "The first row needs a 'Company' column.", {"found": table[0]})
    rows = []
    for raw in table[1 : max_rows + 1]:
        row = {f: (raw[i] if i is not None and i < len(raw) else "") for f, i in index.items()}
        rows.append({k: v[: LIMITS[k]] if k in LIMITS else v for k, v in row.items()})
    return rows


def _buyer_keys(
    company: str, email: str | None, phone: str | None
) -> tuple[tuple[str, str], tuple[str, str] | None]:
    """(its own key, its phone key). The same buyer: same company and email; with no email, same company and
    phone (CR17.i: "Metro Cash & Carry" in five cities with phones only were four "already imported"). Phones
    compare by their last 10 digits, so "+91 40 1111 1111" and "040-1111-1111" are one number."""
    company, email = company.strip().lower(), (email or "").strip().lower()
    digits = re.sub(r"\D", "", phone or "")[-10:]
    by_phone = (company, "phone:" + digits) if digits else None
    return ((company, email) if email else (company, "phone:" + digits)), by_phone


WORKED = ("done", "skipped", "call_back")  # a batch with any of these was worked (a call back is a call made)


def _giveable() -> tuple:
    """A record that may be handed out: new, not waste, its no-reply tries not used up. One place for run(), the
    preview and the overview's "unassigned" count, so they never disagree."""
    return (
        BuyerRecord.status == "new",
        BuyerRecord.lead_id.is_(None),  # made a lead: it belongs to the leads flow now
        BuyerRecord.result.not_in(WASTE),  # never sent again, whatever happened to its status
        BuyerRecord.no_reply_count < cfg().assign.no_reply_tries,  # its tries are used up
    )


def _phone(phone: str | None) -> tuple[str, bool]:
    """(its digits in one form, is it written without a country code). No "(0)" (only when written so: +380 keeps
    its 0), no "00" in front, no trunk 0 of a local number (098765 43210). "" when too short to compare."""
    d = re.sub(r"\D", "", (phone or "").replace("(0)", ""))
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]  # a local number with its trunk 0
    return (d if len(d) >= 6 else ""), len(d) == 10


def _same_phone(a: str, a_country: str, b: str, b_country: str) -> bool:
    """The same number: the same digits; or one is written without a country code and the last 10 digits are the
    same. "+91 98765 43210" and "+1 98765 43210" (both with a code) stay two people. (Country names are free text,
    "IN" / "India", so they are not compared: two different numbers sharing their last 10 digits is very rare.)"""
    (da, la), (db_, lb) = _phone(a), _phone(b)
    if not da or not db_:
        return False
    return da == db_ or bool((la or lb) and da[-10:] == db_[-10:])


async def import_records(
    db: AsyncSession, user: User, filename: str, data: bytes, default_category: str
) -> dict:
    cats = {c.slug: c.slug for c in (await db.scalars(select(Category))).all()}
    cats |= {c.name.lower(): c.slug for c in (await db.scalars(select(Category))).all()}
    rows = await asyncio.to_thread(read_rows, filename, data)  # parsing is slow: keep the server responsive
    # One import at a time from here (after the slow parse): two uploads of the same file at once would both
    # see "nothing imported yet" (CR17.ii). Held until this transaction ends.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('buyer_import'))"))
    lst = RecordList(name=filename[:200], rows=0, uploaded_by=user.id)
    db.add(lst)
    await db.flush()
    # Same company + email already imported (now or in an earlier file) = the same buyer: skip it,
    # so re-uploading a list never makes two people call the same company.
    companies = {r["company"].strip().lower() for r in rows if r["company"]}
    seen = set()
    # The phones of buyers saved WITH an email: a row with no email and one of these phones is that buyer
    # again. Only for rows with no email: another person at the same company (another email) on the same
    # office line is a new buyer.
    phones_of_email_buyers = set()
    for chunk in [sorted(companies)[i : i + 1000] for i in range(0, len(companies), 1000)]:
        for c, e, p in (
            await db.execute(
                select(BuyerRecord.company, BuyerRecord.email, BuyerRecord.phone).where(
                    func.lower(BuyerRecord.company).in_(chunk)
                )
            )
        ).all():
            key, by_phone = _buyer_keys(c, e, p)
            seen.add(key)
            if (e or "").strip() and by_phone is not None:
                phones_of_email_buyers.add(by_phone)
    # Already a lead (website, Koko, added by staff): the same email (any case), or the same phone (_same_phone). They are being worked there: never a second call from this list. Only the leads matching
    # this file are read (by its emails and the last 10 digits of its phones), not every lead.
    file_emails = sorted({(r["email"] or "").strip().lower() for r in rows if (r["email"] or "").strip()})
    file_tails = sorted({k[-10:] for r in rows if (k := _phone(r["phone"])[0])})
    # The same steps as _phone for the last 10 digits ("(0)" out, then digits only): both sides always agree
    lead_digits = func.regexp_replace(
        func.regexp_replace(func.replace(Lead.phone, "(0)", ""), r"\D", "", "g"), "^00", ""
    )  # (a trunk 0 never changes the last 10 digits)
    lead_keys = set()
    lead_phones: dict[str, list[tuple[str, str]]] = {}  # last 10 digits -> (phone, email) of matching leads
    for i in range(0, max(len(file_emails), len(file_tails), 1), 1000):
        em, tl = file_emails[i : i + 1000], file_tails[i : i + 1000]
        conds = ([func.lower(func.trim(Lead.email)).in_(em)] if em else []) + (
            [func.right(lead_digits, 10).in_(tl)] if tl else []
        )
        if not conds:
            continue
        # A lead closed as spam or wrong number doesn't count: its details may not be the real buyer's. Any other
        # lead (open, or closed with a real outcome: won, not interested...) means: don't call them from a list.
        junk = and_(Lead.status == "closed", Lead.outcome.in_(("spam", "wrong_number")))
        query = select(Lead.email, Lead.phone, Lead.country).where(or_(*conds), ~junk)
        for e, p, ctry in (await db.execute(query)).all():
            if e:
                lead_keys.add("e:" + e.strip().lower())
            if k := _phone(p)[0]:
                lead_phones.setdefault(k[-10:], []).append((p, (e or "").strip().lower()))
    added, skipped = 0, []
    for n, r in enumerate(rows, start=2):  # row 1 = headers
        cat = cats.get((r["category"] or default_category).strip().lower())
        if not r["company"]:
            skipped.append({"row": n, "reason": "no company"})
            continue
        if not cat:
            skipped.append({"row": n, "reason": f"unknown category '{r['category'] or default_category}'"})
            continue
        row_phone = _phone(r["phone"])[0]
        row_email = (r["email"] or "").strip().lower()
        # Another email on the same line (a company's switchboard) is another person, as the import's own rule
        same_phone = bool(row_phone) and any(
            _same_phone(r["phone"], "", p, "") and not (row_email and le and row_email != le)
            for p, le in lead_phones.get(row_phone[-10:], [])
        )
        if (
            "e:" + (r["email"] or "").strip().lower() in lead_keys and (r["email"] or "").strip()
        ) or same_phone:
            # Said like this on purpose: the importer may not see other people's leads
            skipped.append({"row": n, "reason": "already in the system"})
            continue
        key, by_phone = _buyer_keys(r["company"], r["email"], r["phone"])
        # Also already imported: the same company and phone saved earlier with no email (this file adds one)
        no_email = not (r["email"] or "").strip()
        if (
            key in seen
            or (by_phone is not None and by_phone in seen)
            or (no_email and key in phones_of_email_buyers)
        ):
            skipped.append({"row": n, "reason": "already imported"})
            continue
        seen.add(key)
        if not no_email and by_phone is not None:
            phones_of_email_buyers.add(
                by_phone
            )  # a later row of this file without an email is this buyer too
        db.add(
            BuyerRecord(
                list_id=lst.id,
                category=cat,
                company=r["company"],
                contact_name=r["contact_name"],
                email=r["email"],
                phone=r["phone"],
                country=r["country"],
                website=r["website"],
                notes=r["notes"],
                status="new",
                outcome="",
            )
        )
        added += 1
    lst.rows = added
    audit_service.record(
        db,
        actor=user,
        action="records.imported",
        entity_type="record_list",
        entity_id=lst.id,
        after={"file": filename, "added": added, "skipped": len(skipped)},
    )
    await db.commit()
    return {"list_id": lst.id, "added": added, "skipped": skipped[:50], "skipped_count": len(skipped)}


# ---------- Who can get a batch ----------
async def _eligible(db: AsyncSession, now: datetime) -> list[tuple[User, int]]:
    """(user, batches already given today) for everyone who may get a batch right now."""
    today = local_day(now)
    checked_in = select(Attendance.user_id).where(
        Attendance.day == today, Attendance.check_in_at.is_not(None), Attendance.check_out_at.is_(None)
    )
    has_open = select(Batch.user_id).where(Batch.status == "open")
    # Leave approved for today (also half a day, or approved after they checked in): no batch
    on_leave = select(LeaveRequest.user_id).where(
        LeaveRequest.status == "approved", LeaveRequest.start_date <= today, LeaveRequest.end_date >= today
    )
    users = (
        await db.scalars(
            select(User)
            .where(
                User.status == "active",
                User.is_available.is_(True),
                User.id.in_(checked_in),
                User.id.not_in(has_open),
                User.id.not_in(on_leave),
            )
            .order_by(User.id)
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count())
                .where(Batch.day == today, Batch.status != "returned")  # given back: not a batch worked today
                .group_by(Batch.user_id)
            )
        ).all()
    )
    limit = cfg().assign.max_batches_per_day
    # batches = admin (testing): only admins get batches; an employee couldn't open one, and their open batch
    # would then block new ones (R55)
    out = [
        (u, counts.get(u.id, 0))
        for u in users
        if u.categories and counts.get(u.id, 0) < limit and modules.visible(u, "batches")
    ]
    return sorted(out, key=lambda x: (x[1], x[0].id))  # fewest batches today first


async def _run_list(
    db: AsyncSession, now: datetime, one_run: list[dict] | None
) -> list[tuple[User, int, list[str], int]]:
    """(user, batches today, categories, how many) for a run. one_run=None: the saved list (_eligible, everyone's own
    categories, batch_size). one_run: the admin's changes for THIS run only (plan E): people ticked or added, their
    categories and numbers; nothing is saved. Someone added still must be active, not on leave today, without an open
    batch, under max_batches_per_day and able to open My batches (else left out); checked in / receiving tasks are
    the admin's call for someone ADDED (added=True) only: people from the saved list still need both, as they may
    have checked out since the preview."""
    if one_run is None:
        size = cfg().assign.batch_size
        return [(u, n, list(u.categories), size) for u, n in await _eligible(db, now)]
    today = local_day(now)
    ids = [x["user_id"] for x in one_run]
    if len(set(ids)) != len(ids):
        raise AppError(422, "bad_people", "Each person once.")
    known = {c for c in await db.scalars(select(Category.slug))}
    users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_(ids)))).all()}
    has_open = set(
        await db.scalars(select(Batch.user_id).where(Batch.status == "open", Batch.user_id.in_(ids)))
    )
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
    counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count())
                .where(Batch.day == today, Batch.status != "returned", Batch.user_id.in_(ids))
                .group_by(Batch.user_id)
            )
        ).all()
    )
    at_work = set(
        await db.scalars(
            select(Attendance.user_id).where(
                Attendance.user_id.in_(ids),
                Attendance.day == today,
                Attendance.check_in_at.is_not(None),
                Attendance.check_out_at.is_(None),
            )
        )
    )
    limit, out = cfg().assign.max_batches_per_day, []
    for x in one_run:
        u = users.get(x["user_id"])
        # Someone switched off, or categories deleted, since the preview: left out (the others still run)
        cats = [c for c in dict.fromkeys(x["categories"]) if c in known]
        if u is None or u.status != "active" or not cats:
            continue
        if (
            not modules.visible(u, "batches")  # couldn't open it
            or u.id in away
            or u.id in has_open
            or counts.get(u.id, 0) >= limit
            or (
                not x.get("added") and not (u.is_available and u.id in at_work)
            )  # from the list: still at work?
        ):
            continue  # can't get a batch right now: left out, like the saved list does
        out.append((u, counts.get(u.id, 0), cats, x["size"]))
    return sorted(out, key=lambda e: (e[1], e[0].id))


async def preview(
    db: AsyncSession, now: datetime | None = None, one_run: list[dict] | None = None
) -> list[dict]:
    """Who would get how many records if we ran now (nothing is saved)."""
    now = now or datetime.now(timezone.utc)
    free = dict(
        (
            await db.execute(
                select(BuyerRecord.category, func.count()).where(*_giveable()).group_by(BuyerRecord.category)
            )
        ).all()
    )
    plan = []
    for user, done_today, cats, size in await _run_list(db, now, one_run):
        take = 0
        for cat in cats:
            n = min(size - take, free.get(cat, 0))
            free[cat] = free.get(cat, 0) - n
            take += n
        plan.append(
            {
                "user_id": user.id,
                "name": user.name,
                "categories": cats,
                "size": size,
                "batches_today": done_today,
                "would_get": take,
            }
        )
    return plan


async def run(
    db: AsyncSession,
    actor: User | None = None,
    now: datetime | None = None,
    one_run: list[dict] | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    # Same lock as the auto_assign job: "Run now" waits for a running job (and a double click
    # waits for the first click), so nobody gets two open batches.
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"auto_assign")})
    taken = await take_back(db, now)
    # Tries used up (e.g. assign.ini no_reply_tries was lowered): close them as no reply, never left out of sight
    await db.execute(
        update(BuyerRecord)
        .where(BuyerRecord.status == "new", BuyerRecord.no_reply_count >= cfg().assign.no_reply_tries)
        .values(status="done", result="no_reply", done_at=now)
    )
    given = []
    people = await _run_list(db, now, one_run)
    day_start = to_utc(local_day(now), "00:00")
    for user, _, cats, size in people:
        # A taken-back record goes back to the person it came from only as a last resort: nobody else in this run
        # works its category, and it came back before today (not the same moment it was taken from them).
        others = {c for u, _, cs, _ in people if u.id != user.id for c in cs}
        solo = [c for c in cats if c not in others]
        records = (
            await db.scalars(
                select(BuyerRecord)
                .where(
                    *_giveable(),
                    BuyerRecord.category.in_(cats),
                    or_(
                        BuyerRecord.returned_from.is_(None),
                        BuyerRecord.returned_from != user.id,
                        and_(BuyerRecord.category.in_(solo), BuyerRecord.returned_at < day_start),
                    ),
                )
                # Fresh first, then taken-back ones (the person's own last)
                .order_by(
                    func.coalesce(BuyerRecord.returned_from == user.id, False),
                    BuyerRecord.returned_at.asc().nulls_first(),
                    BuyerRecord.id,
                )
                .limit(size)
                .with_for_update(skip_locked=True)
            )
        ).all()
        if not records:
            continue
        batch = Batch(user_id=user.id, day=local_day(now), size=len(records), status="open")
        db.add(batch)
        await db.flush()
        for r in records:
            r.status, r.batch_id, r.assigned_at = "assigned", batch.id, now
        # Every assignment is a ticket (plan D): no customer details in it, everyone can read tickets
        t = await ticket_service.work_ticket(
            db,
            actor,  # None = the auto_assign job (the system)
            title=f"Batch of {len(records)} records, {local_day(now):%d %b}",
            description=(
                f"{len(records)} buyer records ({', '.join(sorted({r.category for r in records}))}) given to "
                f"{user.name}. Work them on My batches. This ticket closes by itself when every record has a result."
            ),
            assignee_ids=[user.id],
            source="batch",
            page_path="/employee/batches",
        )
        batch.ticket_id = t["id"] if t else None  # None: the super admin's ticket lists are empty
        notification_service.notify(
            db,
            [user.id],
            "batch.assigned",
            f"New batch: {len(records)} records",
            "Work through them and mark each one done.",
            "/employee/batches",
        )
        await notification_service.copy_to_admins(
            db,
            "batch.assigned",
            f"{user.name} got a batch of {len(records)} records",
            "",
            "/admin/auto-assign",
            actor=actor.id if actor else None,
            told=[user.id],
        )
        given.append({"user_id": user.id, "name": user.name, "records": len(records)})
    if given:
        audit_service.record(
            db,
            actor=actor,
            action="batches.assigned",
            entity_type="batch",
            # one_run: the changes made for this run only (the saved list stayed as it was)
            after={"given": given, "by": "run_now" if actor else "job"}
            | ({"one_run": one_run} if one_run is not None else {}),
        )
    await db.commit()
    return {"batches": len(given), "given": given, **taken}


async def _away_days(db: AsyncSession, user_id: int, since: date, holidays: set) -> set:
    """Holidays plus this person's approved leave from `since` on: days a take-back clock does not count."""
    away = set(holidays)
    for lv in (
        await db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.user_id == user_id,
                LeaveRequest.status == "approved",
                LeaveRequest.end_date >= since,
            )
        )
    ).all():
        d = lv.start_date
        while d <= lv.end_date:
            away.add(d)
            d += timedelta(days=1)
    return away


async def _call_backs(db: AsyncSession, now: datetime, holidays: set) -> dict:
    """Call-backs due today: one bell per person (once per record, never on their leave or a holiday: it waits for
    their next working day). take_back_days working days after that bell (or after the last note written since), one
    still not finished goes back to the pool, its note kept in the notes; the working day before, a warning bell.
    Records are locked one by one (SKIP LOCKED: one being saved right now is checked next run). The caller commits."""
    today, days = local_day(now), cfg().assign.take_back_days
    rows = (
        await db.execute(
            select(BuyerRecord, Batch.user_id)
            .join(Batch, Batch.id == BuyerRecord.batch_id)
            .where(BuyerRecord.status == "call_back", BuyerRecord.call_back_on <= today)
            .order_by(BuyerRecord.id)
            .with_for_update(of=BuyerRecord, skip_locked=True)
        )
    ).all()
    ring: dict[int, int] = {}
    warn: dict[int, int] = {}
    back: dict[int, list[int]] = {}
    away_of: dict[int, set] = {}
    for r, user_id in rows:
        if user_id not in away_of:
            away_of[user_id] = await _away_days(db, user_id, today - timedelta(days=400), holidays)
        away = away_of[user_id]
        # Counted from the bell (or the last note after it), never before it rang (the job may not have run that day)
        due = (
            CalendarService.add_working_days(r.call_back_rang_on, days, away) if r.call_back_rang_on else None
        )
        if due and today >= due:
            r.notes = (
                (r.notes + "\n" if r.notes else "")
                + f"Earlier: call back {r.call_back_on:%d %b}, not done"
                + (f" - {r.outcome}" if r.outcome else "")
            )
            r.status, r.batch_id, r.assigned_at, r.result, r.outcome = "new", None, None, "", ""
            r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
            r.returned_at, r.returned_from = now, user_id
            back.setdefault(user_id, []).append(r.id)
        elif today in away:
            continue  # on leave or a holiday: the bell waits for their next working day
        elif r.call_back_rang_on is None:
            r.call_back_rang_on = today
            ring[user_id] = ring.get(user_id, 0) + 1
        elif CalendarService.add_working_days(today, 1, away) >= due and r.call_back_warned_on != today:
            r.call_back_warned_on = today  # like other records: a bell the working day before
            warn[user_id] = warn.get(user_id, 0) + 1
    for user_id, n in ring.items():
        notification_service.notify(
            db,
            [user_id],
            "record.call_back_due",
            f"{n} call back{'s' if n > 1 else ''} due today",
            "You asked to call these back today.",
            "/employee/batches",
        )
    for user_id, n in warn.items():
        notification_service.notify(
            db,
            [user_id],
            "batch.take_back_soon",
            f"{n} call back{'s' if n > 1 else ''} will be taken back tomorrow",
            "Add an outcome to each one today, or they go to someone else.",
            "/employee/batches",
        )
    for user_id, ids in back.items():
        notification_service.notify(
            db,
            [user_id],
            "batch.taken_back",
            f"{len(ids)} call backs taken back",
            f"No outcome {days} working days after the call-back date, so they go to someone else.",
            "/employee/batches",
        )
        audit_service.record(
            db,
            actor=None,
            action="call_back.taken_back",
            entity_type="buyer_record",
            after={"records": ids, "user_id": user_id, "days": days},
        )
    return {
        "call_backs_due": sum(ring.values()),
        "call_backs_warned": sum(warn.values()),
        "call_backs_back": sum(len(v) for v in back.values()),
    }


async def take_back(db: AsyncSession, now: datetime) -> dict:
    """Records with no outcome after take_back_days working days go back to the pool (for someone else); the
    working day before, their person gets one bell a day. Runs inside run() (same advisory lock as auto-assign).
    Each batch is locked first, like update_record does: a "done" click and a take-back can't cross. The caller
    commits."""
    today = local_day(now)
    days = cfg().assign.take_back_days
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    batch_ids = (await db.scalars(select(Batch.id).where(Batch.status == "open"))).all()
    back = warned = 0
    for batch_id in batch_ids:
        batch = await db.scalar(
            select(Batch)
            .where(Batch.id == batch_id, Batch.status == "open")
            .with_for_update(skip_locked=True)  # being worked right now: checked again next run
            .execution_options(populate_existing=True)
        )
        if batch is None:
            continue
        recs = (
            await db.scalars(
                select(BuyerRecord).where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
            )
        ).all()
        # Every record still "assigned" can come back, also one with only a note ("call back Friday"): else a batch
        # whose last records have notes never ends and its person never gets a new one. A note restarts the clock
        # (the record's last save), and the note goes with it into the notes for the next person.
        open_recs = list(recs)
        # The person's approved leave doesn't count: the clock stops while they are away
        away = await _away_days(db, batch.user_id, batch.day, holidays)
        tomorrow = CalendarService.add_working_days(today, 1, away)  # their next working day
        due_now, due_tomorrow = [], 0
        for r in open_recs:
            given = local_day(r.assigned_at or batch.created_at)
            if (r.outcome or "").strip() and r.updated_at:
                given = max(given, local_day(r.updated_at))  # noted: counted from the last save
            due = CalendarService.add_working_days(given, days, away)
            if today >= due:
                due_now.append(r)
            elif tomorrow >= due:
                due_tomorrow += 1
        for r in due_now:
            if (r.outcome or "").strip():  # kept for the next person, never lost; they start clean
                r.notes = (r.notes + "\n" if r.notes else "") + f"Earlier note: {r.outcome.strip()}"
                r.outcome = ""
            r.status, r.batch_id, r.assigned_at = "new", None, None
            r.returned_at, r.returned_from = now, batch.user_id
        if due_now:
            back += len(due_now)
            if len(due_now) == len(recs):
                # Nothing left to work: the person can get a new batch. "done" if they finished some of it,
                # "returned" if none of it was worked (so the history reads right)
                worked = await db.scalar(
                    select(func.count())
                    .select_from(BuyerRecord)
                    .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status.in_(WORKED))
                )
                batch.status = "done" if worked or batch.no_replies else "returned"
                await _batch_over(
                    db, batch, None, f"Records with no outcome after {days} working days were taken back."
                )
            notification_service.notify(
                db,
                [batch.user_id],
                "batch.taken_back",
                f"{len(due_now)} records taken back",
                f"They had no outcome after {days} working days, so they go to someone else.",
                "/employee/batches",
            )
            audit_service.record(
                db,
                actor=None,
                action="batch.taken_back",
                entity_type="batch",
                entity_id=batch.id,
                after={"records": [r.id for r in due_now], "user_id": batch.user_id, "days": days},
            )
        if due_tomorrow and batch.warned_on != today and today not in away:  # not while on leave
            batch.warned_on = today
            warned += 1
            notification_service.notify(
                db,
                [batch.user_id],
                "batch.take_back_soon",
                f"{due_tomorrow} records will be taken back tomorrow",
                "Add an outcome to each one today, or they go to someone else.",
                "/employee/batches",
            )
    return {"taken_back": back, "warned": warned, **await _call_backs(db, now, holidays)}


def in_assign_hours(now: datetime) -> bool:
    c = cfg().assign
    local = now.astimezone(tz())
    return local.weekday() != 6 and c.work_start <= local.strftime("%H:%M") < c.work_end


@job("auto_assign", module="batches")
async def auto_assign(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    if not in_assign_hours(now):
        return {"skipped": "outside assign hours"}
    return await run(db, None, now)


async def _batch_over(db: AsyncSession, batch: Batch, actor: User | None, why: str) -> None:
    """The batch is finished (or taken back): its ticket closes too. Call after setting batch.status."""
    if batch.ticket_id and batch.status != "open":
        await ticket_service.close_work(db, actor, batch.ticket_id, why)


# ---------- Working a batch ----------
def record_out(r: BuyerRecord) -> dict:
    return {
        "id": r.id,
        "category": r.category,
        "company": r.company,
        "contact_name": r.contact_name,
        "email": r.email,
        "phone": r.phone,
        "country": r.country,
        "website": r.website,
        "notes": r.notes,
        "status": r.status,
        "outcome": r.outcome,
        "result": r.result,
        "call_back_on": r.call_back_on,
        "lead_id": r.lead_id,
        "done_at": r.done_at,
    }


async def my_batches(db: AsyncSession, user: User) -> list[dict]:
    batches = (
        await db.scalars(
            select(Batch)
            .where(Batch.user_id == user.id)
            .order_by(Batch.status != "open", Batch.id.desc())
            .limit(10)
        )
    ).all()
    out = []
    for b in batches:
        recs = (
            await db.scalars(select(BuyerRecord).where(BuyerRecord.batch_id == b.id).order_by(BuyerRecord.id))
        ).all()
        done = sum(1 for r in recs if r.status in WORKED) + b.no_replies  # no-reply calls count too
        out.append(
            {
                "id": b.id,
                "day": b.day,
                "status": b.status,
                "size": b.size,
                "done": done,
                "records": [
                    record_out(r) for r in recs
                ],  # a finished batch's too: "Make a lead" stays possible
            }
        )
    return out


async def return_open_batch(db: AsyncSession, user_id: int) -> int:
    """Give back the unfinished buyers of this person's open batch (they left, or were disabled). The
    batch becomes "returned" (not "done": half of it was never worked on). Returns how many came back.
    The caller commits."""
    # The open batch is locked first, then records: the same order as update_record and take_back (no deadlock)
    batch = await db.scalar(
        select(Batch).where(Batch.user_id == user_id, Batch.status == "open").with_for_update()
    )
    # Their call-backs (in any of their batches) go back too: nobody would call them
    mine = select(Batch.id).where(Batch.user_id == user_id).scalar_subquery()
    called = (
        await db.execute(
            update(BuyerRecord)
            .where(BuyerRecord.batch_id.in_(mine), BuyerRecord.status == "call_back")
            .values(
                notes=case(
                    (BuyerRecord.outcome != "", BuyerRecord.notes + "\nEarlier note: " + BuyerRecord.outcome),
                    else_=BuyerRecord.notes,
                ),
                outcome="",
                result="",
                status="new",
                batch_id=None,
                assigned_at=None,
                call_back_on=None,
                call_back_rang_on=None,
                call_back_warned_on=None,
                returned_at=datetime.now(timezone.utc),
                returned_from=user_id,
            )
        )
    ).rowcount
    if batch is None:
        return called
    # A waste result (spam, wrong number...) is finished, never sent to anyone again
    await db.execute(
        update(BuyerRecord)
        .where(
            BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned", BuyerRecord.result.in_(WASTE)
        )
        .values(status="skipped", done_at=datetime.now(timezone.utc))
    )
    back = (
        await db.execute(
            update(BuyerRecord)
            .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
            .values(
                # The last person's call-back and note were theirs: the note is kept in the notes, the next person
                # starts clean (else their take-back would never come)
                notes=case(
                    (BuyerRecord.outcome != "", BuyerRecord.notes + "\nEarlier note: " + BuyerRecord.outcome),
                    else_=BuyerRecord.notes,
                ),
                outcome="",
                result="",
                status="new",
                batch_id=None,
                assigned_at=None,
                returned_at=datetime.now(timezone.utc),
                returned_from=user_id,
            )
        )
    ).rowcount
    batch.status = "returned"
    await _batch_over(db, batch, None, "Its person left or was disabled: the records went back to the pool.")
    return back + called


async def my_call_backs(db: AsyncSession, user: User) -> list[dict]:
    """This person's call-backs, soonest first; due = its day has come."""
    today = local_day(datetime.now(timezone.utc))
    recs = (
        await db.scalars(
            select(BuyerRecord)
            .join(Batch, Batch.id == BuyerRecord.batch_id)
            .where(Batch.user_id == user.id, BuyerRecord.status == "call_back")
            .order_by(BuyerRecord.call_back_on, BuyerRecord.id)
            .limit(500)
        )
    ).all()
    return [{**record_out(r), "due": r.call_back_on <= today} for r in recs]


def _status_for(result: str) -> str:
    """The status a result gives its record: call back waits for its day, waste is skipped, the rest is done."""
    return "call_back" if result == "call_back" else "skipped" if result in WASTE else "done"


async def update_record(
    db: AsyncSession,
    user: User,
    record_id: int,
    status: str,
    outcome: str,
    result: str | None = None,
    call_back_on: date | None = None,
) -> dict:
    if result is not None and result != "" and result not in OUTCOME_KEYS:
        raise AppError(422, "bad_result", "Pick a result from the list.", {"value": result})
    r = await db.get(BuyerRecord, record_id)
    # Lock the batch: two quick "done" clicks on its last two records must not both see "1 left"
    batch = await db.get(Batch, r.batch_id, with_for_update=True) if r and r.batch_id else None
    if r is None or batch is None or batch.user_id != user.id:
        raise AppError(404, "not_found", "Record not found.")
    # Read it again under the batch lock: a take-back may have just moved it to the pool (or to someone else)
    r = await db.scalar(
        select(BuyerRecord)
        .where(BuyerRecord.id == record_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if r.batch_id != batch.id:
        raise AppError(
            409, "taken_back", "This record was taken back (no outcome in time) and is no longer yours."
        )
    if r.lead_id:
        # Made a lead: only its note can change. No undo, no new result or day (it would go back to the pool or the
        # call-back flow); the status the form sends is ignored, so a note-only save never touches the result.
        if result not in (None, r.result) or (result is None and status != r.status):
            raise AppError(
                409,
                "already_lead",
                "This record is a lead now: work it from the lead.",
                {"lead_id": r.lead_id},
            )
        before = r.outcome
        r.outcome = outcome.strip()
        audit_service.record(
            db,
            actor=user,
            action="buyer_record.updated",
            entity_type="buyer_record",
            entity_id=r.id,
            before={"outcome": before},
            after={"outcome": r.outcome},
        )
        await db.commit()
        return {"record": record_out(r), "batch_status": batch.status, "left": None}
    if result == "call_back" and not (r.status == "call_back" and call_back_on == r.call_back_on):
        # A new day (the one already set may be today: a note-only save keeps it)
        today, most = local_day(datetime.now(timezone.utc)), cfg().assign.call_back_max_days
        if call_back_on is None or not today < call_back_on <= today + timedelta(days=most):
            raise AppError(
                422,
                "call_back_date",
                f"Pick the day to call back: from tomorrow up to {most} days ahead.",
                {"max_days": most},
            )
        # Its bell rings only on a working day (the auto-assign run skips Sundays and holidays)
        if call_back_on.weekday() == 6 or call_back_on in await holiday_set(
            db, call_back_on.year, call_back_on.year
        ):
            raise AppError(422, "call_back_holiday", "That day is a Sunday or a holiday: pick a working day.")
    was_open = batch.status == "open"
    if not was_open and (r.status != "call_back" or (status == "assigned" and not result)):
        # A finished batch stays finished; reopening it would also block this person from new batches. Only a
        # call-back in it can still be worked (any result, or a new day), never put back to "to do".
        raise AppError(409, "batch_closed", "This batch is already finished.")
    if (
        r.result == "no_reply"
        and r.no_reply_count >= cfg().assign.no_reply_tries
        and (status != "done" or (result is not None and result != "no_reply"))
    ):
        # Closed after its last no-reply try: only its note can change (not its status, not its result)
        raise AppError(
            409, "no_reply_closed", "Nobody answered on any of its tries: it stays closed as no reply."
        )
    day = lambda d: d.isoformat() if d else None  # noqa: E731 (the audit row is JSON)
    before = {
        "status": r.status,
        "outcome": r.outcome,
        "result": r.result,
        "call_back_on": day(r.call_back_on),
    }
    if result:
        # The status follows the result, so the two never disagree and the record never keeps the batch open:
        # call back = waits for its day, waste (spam, wrong number...) = skipped, the rest = done.
        status = _status_for(result)
    elif result is None and r.result and status != _status_for(r.result):
        result = ""  # the status changed away from what its result says (reopened...): the old result goes
    if status == "assigned" and r.status != "assigned":
        r.assigned_at = datetime.now(
            timezone.utc
        )  # back to "to do" (undo): a fresh take-back clock, never an old one
    r.status, r.outcome = status, outcome.strip()
    if result is not None:
        r.result = result
    if status == "call_back":
        if (
            result == "call_back" and call_back_on != r.call_back_on
        ):  # a new day: its bell rings again that day
            r.call_back_on, r.call_back_rang_on, r.call_back_warned_on = call_back_on, None, None
        # A note alone never restarts the take-back clock (else a record could be kept for good): to keep working
        # it, pick a new call-back day (at most call_back_max_days ahead each time)
    else:
        if before["status"] == "call_back" and status == "assigned":
            r.assigned_at = datetime.now(
                timezone.utc
            )  # back to "to do": a fresh take-back clock, never an old one
        r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
    r.done_at = datetime.now(timezone.utc) if status in ("done", "skipped") else None
    if result == "no_reply" and r.no_reply_count + 1 < cfg().assign.no_reply_tries:
        # Nobody answered: another person tries later. It goes back to the pool (behind fresh records, not to this
        # person); the try is counted and kept in its notes. The last allowed try closes it as no reply (done).
        r.no_reply_count += 1
        now = datetime.now(timezone.utc)
        r.notes = (
            (r.notes + "\n" if r.notes else "")
            + f"Earlier: no reply ({local_day(now):%d %b})"
            + (f" - {r.outcome}" if r.outcome else "")
        )
        r.status, r.batch_id, r.assigned_at, r.result, r.outcome, r.done_at = "new", None, None, "", "", None
        r.returned_at, r.returned_from = now, batch.user_id
        batch.no_replies += 1  # it left the batch, but the call was made: it counts as worked here
    elif result == "no_reply" and before["result"] != "no_reply":
        r.no_reply_count += 1  # the last allowed try: closed as no reply (done), never given out again
    await db.flush()
    left = await db.scalar(
        select(func.count())
        .select_from(BuyerRecord)
        .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
    )
    if not was_open:
        pass  # a call-back of a finished batch: the batch stays as it is
    elif left:
        batch.status = "open"
    else:
        # Nothing left to work: "done" if any of it was worked (call-backs too), or emptied by "no reply" calls
        # (the calls were made, so it counts for the day); "returned" only if nothing was done at all
        worked = await db.scalar(
            select(func.count())
            .select_from(BuyerRecord)
            .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status.in_(WORKED))
        )
        batch.status = "done" if worked or batch.no_replies else "returned"
        await _batch_over(db, batch, user, "Every record has a result.")
    from app.services import leads_hub_service  # here: it imports this module

    await leads_hub_service.close_finished(db, user, await leads_hub_service.tickets_of(db, record_id=r.id))
    audit_service.record(
        db,
        actor=user,
        action="buyer_record.updated",
        entity_type="buyer_record",
        entity_id=r.id,
        before=before,
        after={
            "status": r.status,
            "outcome": r.outcome,
            "result": result or r.result,
            "no_replies": r.no_reply_count,
            "call_back_on": day(r.call_back_on),
        },
    )
    await db.commit()
    return {"record": record_out(r), "batch_status": batch.status, "left": left}


# ---------- Admin overview ----------
async def overview(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    today = local_day(now)
    staff = (await db.scalars(select(User).where(User.status == "active").order_by(User.name))).all()
    checked_in = set(
        (
            await db.scalars(
                select(Attendance.user_id).where(
                    Attendance.day == today,
                    Attendance.check_in_at.is_not(None),
                    Attendance.check_out_at.is_(None),
                )
            )
        ).all()
    )
    today_counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count()).where(Batch.day == today).group_by(Batch.user_id)
            )
        ).all()
    )
    open_batches = {
        b.user_id: b for b in (await db.scalars(select(Batch).where(Batch.status == "open"))).all()
    }
    progress = dict(
        (
            await db.execute(
                select(BuyerRecord.batch_id, func.count())
                .where(
                    BuyerRecord.status.in_(WORKED),
                    BuyerRecord.batch_id.in_([b.id for b in open_batches.values()]),
                )
                .group_by(BuyerRecord.batch_id)
            )
        ).all()
    )
    free = dict(
        (
            await db.execute(
                select(BuyerRecord.category, func.count()).where(*_giveable()).group_by(BuyerRecord.category)
            )
        ).all()
    )
    lists = (await db.scalars(select(RecordList).order_by(RecordList.id.desc()).limit(10))).all()
    c = cfg().assign
    return {
        "settings": c.model_dump(),
        "in_hours": in_assign_hours(now),
        "unassigned": free,
        "staff": [
            {
                "user_id": u.id,
                "name": u.name,
                "categories": u.categories,
                "is_available": u.is_available,
                "checked_in": u.id in checked_in,
                "batches_today": today_counts.get(u.id, 0),
                "open_batch": (
                    {
                        "size": open_batches[u.id].size,
                        "done": progress.get(open_batches[u.id].id, 0) + open_batches[u.id].no_replies,
                    }
                    if u.id in open_batches
                    else None
                ),
            }
            for u in staff
        ],
        "lists": [{"id": x.id, "name": x.name, "rows": x.rows, "created_at": x.created_at} for x in lists],
    }


async def set_categories(db: AsyncSession, actor: User, user_id: int, categories: list[str]) -> None:
    valid = set((await db.scalars(select(Category.slug))).all())
    if set(categories) - valid:
        raise AppError(422, "bad_category", "Unknown category.", {"unknown": sorted(set(categories) - valid)})
    u = await db.get(User, user_id)
    if u is None:
        raise AppError(404, "not_found", "User not found.")
    before = list(u.categories or [])
    u.categories = sorted(set(categories))
    audit_service.record(
        db,
        actor=actor,
        action="user.categories",
        entity_type="user",
        entity_id=u.id,
        before={"categories": before},
        after={"categories": u.categories},
    )
    await db.commit()


# ---------- Make a lead ----------
async def make_lead(db: AsyncSession, user: User, record_id: int) -> dict:
    """A worked record (a real result, not waste) becomes an internal lead of the person who worked it, so it joins
    the leads flow. Once only: the record keeps the lead's id."""
    r = await db.get(BuyerRecord, record_id)
    batch = await db.get(Batch, r.batch_id, with_for_update=True) if r and r.batch_id else None
    if r is None or batch is None or batch.user_id != user.id:
        raise AppError(404, "not_found", "Record not found.")
    r = await db.scalar(
        select(BuyerRecord)
        .where(BuyerRecord.id == record_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if r.batch_id != batch.id:
        raise AppError(409, "taken_back", "This record was taken back and is no longer yours.")
    if r.lead_id:
        raise AppError(409, "already_lead", "This record is already a lead.", {"lead_id": r.lead_id})
    if r.status not in ("done", "call_back") or not r.result or r.result in WASTE or r.result == "no_reply":
        # No reply: nobody spoke to the buyer, so there is no conversation to stand for consent
        raise AppError(
            409,
            "not_worked",
            "Give it a result first (someone answered; not spam, wrong number and the like).",
        )
    if not r.phone.strip():  # every lead needs a phone (the lead form's rule)
        raise AppError(422, "no_contact", "This record has no phone: add one on the New lead form instead.")
    # The same checks as every other lead (phone required and valid, a real email, a one-line name)
    try:
        data = InternalLeadIn(
            name=(r.contact_name.strip() or r.company.strip())[:120],
            company=r.company.strip(),
            email=r.email.strip() or None,
            phone=r.phone.strip(),
            country=r.country.strip(),
            # The person's own note first: if old notes are long, they are what gets cut, never the newest note
            message="\n".join(
                x
                for x in (
                    f"Call back on {r.call_back_on:%d %b %Y}"
                    if r.call_back_on
                    else "",  # kept: its bell stops here
                    f"Note: {r.outcome}" if r.outcome else "",
                    r.notes.strip(),
                )
                if x
            )[:4000],
        )
    except ValidationError as e:
        bad = sorted({str(x["loc"][0]) for x in e.errors() if x.get("loc")})
        raise AppError(
            422,
            "lead_form",
            "Some of this record's details aren't valid for a lead: use the New lead form.",
            {"fields": bad},
        ) from None
    # Already a lead (open, any owner)? The same email (any case) or the same phone (the import's rule): never a
    # second lead for one buyer; the person adds to the existing one. One make-a-lead at a time (until commit), so
    # two people clicking for the same buyer at once can't both find nothing and both add one.
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"make_lead")})
    email = (data.email or "").strip().lower()
    digits = func.regexp_replace(
        func.regexp_replace(func.replace(Lead.phone, "(0)", ""), r"\D", "", "g"), "^00", ""
    )
    mine, _ = _phone(data.phone)
    conds = [func.right(digits, 10) == mine[-10:]] if len(mine) >= 6 else []
    if email:
        conds.append(func.lower(func.trim(Lead.email)) == email)
    if conds:
        for lid, lphone, lemail in (
            await db.execute(
                select(Lead.id, Lead.phone, Lead.email).where(or_(*conds), Lead.status != "closed")
            )
        ).all():
            same_mail = bool(email) and (lemail or "").strip().lower() == email
            if same_mail or _same_phone(data.phone, "", lphone, ""):
                raise AppError(
                    409,
                    "lead_exists",
                    f"This buyer is already lead #{lid}: add your note there.",
                    {"lead_id": lid},
                )
    category_id = (
        await db.scalar(select(Category.id).where(Category.slug == r.category)) if r.category else None
    )
    lead = lead_service.new_internal_lead(user, data, category_id)
    db.add(lead)
    await db.flush()
    await lead_service.to_holder(
        db, user, [lead]
    )  # tie it to the buyer's closed enquiries (one buyer, one person)
    # It is a lead now: finished here, out of the call-back and take-back flows, never handed to anyone else
    r.lead_id, r.status = lead.id, "done"
    r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
    r.done_at = r.done_at or datetime.now(timezone.utc)
    audit_service.record(
        db,
        actor=user,
        action="lead.created",
        entity_type="lead",
        entity_id=lead.id,
        after={"source": "internal", "assigned_to": user.id, "from_record": r.id, "result": r.result},
    )
    await db.commit()
    return {"lead_id": lead.id}
