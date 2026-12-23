"""Buyer-record import: read an Excel / CSV file, skip buyers already imported or already leads, save the rest."""

import asyncio
import csv
import io
import re
import zipfile

from openpyxl import load_workbook
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.batch import BuyerRecord, RecordList
from app.models.catalog import Category
from app.models.lead import Lead
from app.models.user import User
from app.services import audit_service
from app.services.assign._common import _phone, _same_phone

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


async def import_records(
    db: AsyncSession, user: User, filename: str, data: bytes, default_category: str
) -> dict:
    rows = await asyncio.to_thread(read_rows, filename, data)  # parsing is slow: keep the server responsive
    saved = await save_rows(
        db, rows, list_name=filename, uploaded_by=user.id, default_category=default_category
    )
    skipped = [
        {"row": n, "reason": r["reason"]}
        for n, r in enumerate(saved["results"], start=2)  # row 1 = headers
        if r["status"] == "skipped"
    ]
    added = saved["added"]
    audit_service.record(
        db,
        actor=user,
        action="records.imported",
        entity_type="record_list",
        entity_id=saved["list_id"],
        after={"file": filename, "added": added, "skipped": len(skipped)},
    )
    await db.commit()
    return {
        "list_id": saved["list_id"],
        "added": added,
        "skipped": skipped[:50],
        "skipped_count": len(skipped),
    }


async def save_rows(
    db: AsyncSession,
    rows: list[dict],
    *,
    list_name: str,
    uploaded_by: int | None,
    default_category: str,
    source: str = "import",
    keep_empty_list: bool = True,
) -> dict:
    """Save buyer rows ({field: text}, the fields of COLUMNS, plus "external_key" from the lead agent) as one new
    record list, skipping buyers already imported or already leads. Shared by the Excel / CSV import and the lead
    agent (services/lead_agent_service.py), so both use the same duplicate rules. Adds to the session only: the
    caller writes its audit row and commits. Returns {"list_id", "added", "results"}: one result per row, in order,
    {"status": "added", "id": ...} or {"status": "skipped", "reason": ...}. keep_empty_list=False: a list that
    ends up with no rows is removed again (list_id None)."""
    cats = {c.slug: c.slug for c in (await db.scalars(select(Category))).all()}
    cats |= {c.name.lower(): c.slug for c in (await db.scalars(select(Category))).all()}
    # One import at a time from here (after the slow parse): two uploads of the same file at once would both
    # see "nothing imported yet" (CR17.ii). Held until this transaction ends.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('buyer_import'))"))
    lst = RecordList(name=list_name[:200], rows=0, uploaded_by=uploaded_by)
    db.add(lst)
    await db.flush()
    # The lead agent's ids already saved: the same lead sent again is skipped before any other rule
    file_keys = sorted({k for r in rows if (k := (r.get("external_key") or "").strip())})
    sent_keys: set[str] = set()
    for i in range(0, len(file_keys), 1000):
        chunk = file_keys[i : i + 1000]
        sent_keys |= set(
            (
                await db.scalars(select(BuyerRecord.external_key).where(BuyerRecord.external_key.in_(chunk)))
            ).all()
        )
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
    added, results, records = 0, [], []
    for r in rows:
        ext = (r.get("external_key") or "").strip() or None
        if ext and ext in sent_keys:
            results.append({"status": "skipped", "reason": "already sent"})
            continue
        cat = cats.get((r["category"] or default_category).strip().lower())
        if not r["company"]:
            results.append({"status": "skipped", "reason": "no company"})
            continue
        if not cat:
            results.append(
                {"status": "skipped", "reason": f"unknown category '{r['category'] or default_category}'"}
            )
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
            results.append({"status": "skipped", "reason": "already in the system"})
            continue
        key, by_phone = _buyer_keys(r["company"], r["email"], r["phone"])
        # Also already imported: the same company and phone saved earlier with no email (this file adds one)
        no_email = not (r["email"] or "").strip()
        if (
            key in seen
            or (by_phone is not None and by_phone in seen)
            or (no_email and key in phones_of_email_buyers)
        ):
            results.append({"status": "skipped", "reason": "already imported"})
            continue
        seen.add(key)
        if not no_email and by_phone is not None:
            phones_of_email_buyers.add(
                by_phone
            )  # a later row of this file without an email is this buyer too
        if ext:
            sent_keys.add(ext)  # the same lead twice in one call: saved once
        rec = BuyerRecord(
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
            source=source,
            external_key=ext,
        )
        db.add(rec)
        records.append((len(results), rec))
        results.append({"status": "added", "id": None})
        added += 1
    lst.rows = added
    if added == 0 and not keep_empty_list:
        await db.delete(lst)
        await db.flush()
        return {"list_id": None, "added": 0, "results": results}
    await db.flush()  # gives the new records their ids
    for i, rec in records:
        results[i]["id"] = rec.id
    return {"list_id": lst.id, "added": added, "results": results}
