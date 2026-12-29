"""Remove ALL the test data before go-live: every record (leads, tasks, attendance, chats...) and every employee.
Only admins stay. It deletes records ONCE, ever. It CANNOT be undone except by restoring a backup.

On the server (from deploy/), with the website and API stopped so nothing arrives meanwhile:
    ./backup.sh                                   # and check the file exists
    C="docker compose -f docker-compose.prod.yml"
    $C stop nginx frontend backend
    $C run --rm backend python -m app.clean_test_data                # check only: counts, changes nothing
    $C run --rm backend python -m app.clean_test_data --apply \
        --site <address> --employees <n> --records <n>               # what check-only printed
    $C start backend frontend nginx

The site address and both counts must match at the moment of deleting (the tables are locked), or nothing
happens: a wrong server, or someone real who arrived after the check, stops it.

Kept: admins, products, categories, website content (slides, logos, offers, texts), partner applications,
website visits, holidays, shifts, job titles, leave types and policies (not the go-live date: HR picks the real one) and
the activity log (which still holds old names and emails).

1. The records go and every employee is logged out and disabled: all or nothing, only the first time. Their
   uploaded files are marked deleted; the purge_deleted_files job removes the stored copies once jobs are on.
   backup.sh does NOT save uploads kept in R2 unless deploy/.env.backup is set up.
2. Each of those employees is retired as in reset_staff (Firebase login deleted: no backup brings that back).
   If one fails, run --apply again: it only finishes the same people, and never touches records or anyone new.
3. Retired rows nothing points at are deleted. The activity log can't be edited, so a person named there
   keeps an empty row ("Removed user", no email, no login).
Run it BEFORE the monitoring server is connected: it removes attendance events that server would keep.
"""

import argparse
import asyncio
import sys

from sqlalchemy import text

from app import reset_staff
from app.core import firebase
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.services import audit_service

# Emptied, in this order (rows that point at others first). Tables a database doesn't have yet are skipped.
EMPTIED = (
    "assignment_items",  # the leads page's assignments (point at leads, records, tickets)
    "notifications",
    "announcement_people",  # who read which announcement
    "announcements",
    "sent_once",  # reminders already sent (reminder_service)
    "lead_notes",
    "leads",
    "tasks",
    "meetings",  # point at attendance
    "attendance_events",
    "attendance_punches",
    "breaks",
    "attendance",
    "regularizations",
    "leave_ledger",  # append-only: _delete_records lets itself past its trigger
    "leave_balance_locks",
    "leave_approvals",
    "leave_days",
    "leave_requests",
    "availability_log",
    "buyer_records",
    "batches",
    "record_lists",
    "board_members",
    "board_people",
    "board_steps",
    "order_boards",
    "bot_people",
    "bot_usage",  # questions asked to KJS Bot's AI per day
    "chat_reactions",  # point at chat messages
    "chat_messages",
    "chat_members",
    "chat_channels",
    "complaints",
    "ticket_link_messages",
    "ticket_links",
    "ticket_comment_reads",  # who has seen which comments (the Comments tab badge)
    "ticket_comments",
    "ticket_events",
    "ticket_assignees",
    "tickets",
    "koko_chats",
    "monitoring_alerts_seen",
)
DONE = (
    "system.test_data_removed"  # the activity-log line of step 1 (it can't be deleted): records go once, ever
)
EMPLOYEES = f"role <> 'admin' AND email NOT LIKE '%{reset_staff.RETIRED_DOMAIN}'"
RETIRED = f"role <> 'admin' AND email LIKE '%{reset_staff.RETIRED_DOMAIN}'"
# Files of the emptied tables (chat: sent and draft; leave: may be medical), and employees' photos (owner "user"); never an admin's, a product's or the website's
TEST_FILES = (
    "deleted_at IS NULL AND (owner_type IN ('lead', 'board', 'complaint', 'ticket', 'chat', 'chat_draft', 'leave') OR (owner_type = 'user' "
    "AND owner_id IN (SELECT id::text FROM users WHERE role <> 'admin')))"
)


async def _tables(db) -> list[str]:
    have = set((await db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))).all())
    return [t for t in EMPTIED if t in have]


async def counts(db) -> dict:
    out = {
        "site": settings.PUBLIC_BASE_URL,
        "db": await db.scalar(text("SELECT current_database()")),
        "admins": list(
            (
                await db.scalars(
                    text("SELECT email || ' (' || status || ')' FROM users WHERE role = 'admin' ORDER BY id")
                )
            ).all()
        ),
        "active_admins": await db.scalar(
            text("SELECT count(*) FROM users WHERE role = 'admin' AND status = 'active'")
        ),
        "employees": await db.scalar(text(f"SELECT count(*) FROM users WHERE {EMPLOYEES}")),
        "files": await db.scalar(text(f"SELECT count(*) FROM files WHERE {TEST_FILES}")),
        "tables": {},
    }
    for t in await _tables(db):
        out["tables"][t] = await db.scalar(text(f"SELECT count(*) FROM {t}"))
    out["records"] = sum(out["tables"].values())
    return out


async def _counted_before(db) -> list[int] | None:
    """The employee ids of step 1 if it already ran, else None."""
    after = await db.scalar(
        text("SELECT after FROM audit_log WHERE action = :a ORDER BY id LIMIT 1"), {"a": DONE}
    )
    return None if after is None else after["employee_ids"]


async def _delete_records(site: str, employees: int | None, records: int | None) -> list[int] | None:
    """Step 1. The ids of the employees to retire, or None (nothing changed) if the counts don't match."""
    async with AsyncSessionLocal() as db:
        # Nobody can write to these until the commit, so what is counted here is exactly what goes
        await db.execute(text("SET LOCAL lock_timeout = '15s'"))
        await db.execute(
            text(f"LOCK TABLE users, user_sessions, files, {', '.join(await _tables(db))} IN EXCLUSIVE MODE")
        )
        c = await counts(db)
        if (site, employees, records) != (c["site"], c["employees"], c["records"]):
            await db.rollback()
            return None
        ids = list((await db.scalars(text(f"SELECT id FROM users WHERE {EMPLOYEES} ORDER BY id"))).all())
        await db.execute(text(f"UPDATE files SET deleted_at = now() WHERE {TEST_FILES}"))
        await db.execute(text("SET LOCAL kjs.clean_test_data = 'on'"))  # until this commit (migration 0074)
        for t in await _tables(db):
            await db.execute(text(f"DELETE FROM {t}"))
        # The policies stay, but HR picks the real go-live day
        if await db.scalar(text("SELECT to_regclass('leave_settings')")):
            await db.execute(text("UPDATE leave_settings SET go_live = NULL, last_run = NULL"))
        # Out at once, so nobody adds new records while step 2 goes through them one by one
        await db.execute(
            text(f"DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM users WHERE {EMPLOYEES})")
        )
        await db.execute(text(f"UPDATE users SET status = 'disabled' WHERE {EMPLOYEES}"))
        audit_service.record(
            db,
            actor=None,
            action=DONE,
            entity_type="system",
            after={"tables": c["tables"], "files": c["files"], "employee_ids": ids},
        )
        await db.commit()
        return ids


async def _retire(ids: list[int], out) -> list[str]:
    """Step 2, for these people only: anyone who signed up later is kept. Returns the emails that failed."""
    async with AsyncSessionLocal() as db:
        later = (await db.execute(text(f"SELECT id, email FROM users WHERE {EMPLOYEES}"))).all()
    keep = {email for id_, email in later if id_ not in set(ids)}
    return (await reset_staff.run(apply=True, keep=keep, out=out))["failed"]


async def _delete_retired(ids: list[int], out) -> dict:
    async with AsyncSessionLocal() as db:
        mine = f"{RETIRED} AND id = ANY(:ids)"
        p = {"ids": ids}
        # Links between people first, so a retired row is only kept for something that really needs it
        for col in ("reporting_to", "approved_by"):
            await db.execute(
                text(f"UPDATE users SET {col} = NULL WHERE {col} IN (SELECT id FROM users WHERE {mine})"), p
            )
        await db.execute(
            text(
                "UPDATE users SET name = 'Removed user', phone = NULL, password_hash = NULL, employee_code = '', branch = '', "
                "job_title = '', reporting_to = NULL, approved_by = NULL, rejection_reason = NULL, shift_id = NULL, "
                f"permissions = '[]', categories = '[]' WHERE {mine}"
            ),
            p,
        )
        # Every column that points at a person and would refuse the delete (read from the database, so a table
        # added later can't be forgotten)
        refs = (
            await db.execute(
                text(
                    "SELECT c.conrelid::regclass::text, a.attname FROM pg_constraint c "
                    "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1] "
                    "WHERE c.contype = 'f' AND c.confrelid = 'users'::regclass AND c.confdeltype IN ('a', 'r')"
                )
            )
        ).all()
        free = " AND ".join(f"NOT EXISTS (SELECT 1 FROM {t} x WHERE x.{col} = users.id)" for t, col in refs)
        gone = (await db.execute(text(f"DELETE FROM users WHERE {mine} AND {free}"), p)).rowcount
        kept = await db.scalar(text(f"SELECT count(*) FROM users WHERE {mine}"), p)
        audit_service.record(
            db,
            actor=None,
            action="system.test_users_removed",
            entity_type="system",
            after={"deleted": gone, "kept_without_details": kept},
        )
        await db.commit()
    out(
        f"Users deleted: {gone}. Kept without name, email or login (the activity log or other data names them): {kept}."
    )
    return {"deleted": gone, "kept": kept}


async def run(
    apply: bool = False, site: str = "", employees: int | None = None, records: int | None = None, out=print
) -> dict:
    async with AsyncSessionLocal() as db:
        c = await counts(db)
        ids = await _counted_before(db)
    again = ids is not None
    result = {"counts": c, "done": False, "failed": [], "again": again}

    def stop(why: str, message: str) -> dict:
        out(f"STOPPED, nothing changed: {message}")
        result["failed"] = [why]
        return result

    out(f"Site: {c['site']}   Database: {c['db']}   Uploads: {settings.STORAGE_DRIVER}")
    out(f"Admins (never touched): {', '.join(c['admins']) or 'NONE'}")
    if again:
        out(
            "Records were already removed once: they are never touched again. --apply only finishes the same employees."
        )
    else:
        out(f"Employees to remove: {c['employees']}")
        out(
            f"Records to delete: {c['records']} = "
            + ", ".join(f"{t} {n}" for t, n in c["tables"].items() if n)
        )
        out(
            f"Their uploaded files: {c['files']}"
            + (
                " (in R2: backup.sh saves these only with deploy/.env.backup)"
                if settings.STORAGE_DRIVER == "r2"
                else ""
            )
        )
    if not apply:
        out(
            f"Check only: nothing changed. To do it, after ./backup.sh: --apply --site {c['site']} "
            f"--employees {c['employees']} --records {c['records']}"
        )
        return result
    if site != c["site"]:
        return stop("mismatch", "--site is not this server's address.")
    if not c["active_admins"]:
        return stop("no admin", "there is no active admin.")
    try:  # a harmless question: without Firebase the records would go while every login stays
        if not firebase.enabled():
            return stop("firebase", "Firebase is not set up here, so logins can't be removed.")
        await firebase.uid_by_email("clean-test-data-check@kjsindia.com")
    except AppError as e:
        return stop("firebase", f"Firebase does not answer ({e.message}).")
    if not again:
        ids = await _delete_records(site, employees, records)
        if ids is None:
            return stop(
                "mismatch",
                "--employees or --records is not what is here now. Run the check again and look at "
                "what is new before you repeat it.",
            )
        out("Records deleted. Every employee is logged out and disabled.")
    result["failed"] = await _retire(ids, out)
    result.update(await _delete_retired(ids, out))
    result["done"] = not result["failed"]
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Remove all test data and every employee (admins stay).")
    p.add_argument("--apply", action="store_true", help="really do it (without it: only counts)")
    p.add_argument("--site", default="", help="the site address check-only printed")
    p.add_argument("--employees", type=int, help="the number check-only printed")
    p.add_argument("--records", type=int, help="the number check-only printed")
    a = p.parse_args()
    result = asyncio.run(run(a.apply, a.site, a.employees, a.records))
    if result["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
