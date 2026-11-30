"""Remove ALL the test data before go-live: every record (leads, tasks, attendance, chats...) and every employee.
One-off. Only admins stay. It CANNOT be undone except by restoring a backup.

On the server (from deploy/), in this order:
    ./backup.sh                                                                                   # and check the file exists
    docker compose -f docker-compose.prod.yml exec backend python -m app.clean_test_data          # check only: counts, changes nothing
    docker compose -f docker-compose.prod.yml exec backend python -m app.clean_test_data --apply \
        --db <name> --employees <n> --leads <n>                                                   # the numbers check-only printed

The database name and both counts must match, or nothing happens: a wrong server, or someone real who signed
up (or sent an enquiry) after the check, stops it.

Kept: admins, products, categories, website content (slides, logos, offers, texts), partner applications,
website visits, holidays, shifts, job titles and the activity log.

Three steps, each safe to run again:
1. the records go, all or nothing (one transaction). Their uploaded files are marked deleted; the
   purge_deleted_files job removes the stored copies when jobs are on;
2. each employee is retired as in reset_staff (their Firebase login is deleted: a backup can't bring that back);
3. retired rows nothing points at are deleted. The activity log can't be edited, so a person named there
   keeps an empty row ("Removed user", no email, no login).
Run it BEFORE the monitoring server is connected: it removes attendance events that server would keep.
"""
import argparse
import asyncio
import sys

from sqlalchemy import text

from app import reset_staff
from app.core.database import AsyncSessionLocal
from app.services import audit_service

# Emptied, in this order (rows that point at others first). Tables a database doesn't have yet are skipped.
EMPTIED = (
    "notifications", "lead_notes", "leads", "tasks", "attendance_events", "attendance_punches", "attendance",
    "regularizations", "leave_requests", "availability_log", "buyer_records", "batches", "record_lists",
    "board_members", "board_people", "board_steps", "order_boards", "chat_messages", "chat_members",
    "chat_channels", "complaints", "koko_chats", "monitoring_alerts_seen",
)
RETIRED = "%" + reset_staff.RETIRED_DOMAIN
# Files of the emptied tables, and employees' photos (owner "user"); never an admin's, a product's or the website's
NOT_ADMIN_FILES = ("deleted_at IS NULL AND (owner_type IN ('lead', 'board', 'complaint') OR (owner_type = 'user' "
                   "AND owner_id IN (SELECT id::text FROM users WHERE role <> 'admin')))")


async def _tables(db) -> list[str]:
    have = set((await db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))).all())
    return [t for t in EMPTIED if t in have]


async def counts(db) -> dict:
    out = {"db": await db.scalar(text("SELECT current_database()")),
           "admins": list((await db.scalars(text(
               "SELECT email || ' (' || status || ')' FROM users WHERE role = 'admin' ORDER BY id"))).all()),
           "active_admins": await db.scalar(text(
               "SELECT count(*) FROM users WHERE role = 'admin' AND status = 'active'")),
           "employees": await db.scalar(text("SELECT count(*) FROM users WHERE role <> 'admin'")),
           "in_log": await db.scalar(text("SELECT count(DISTINCT u.id) FROM users u JOIN audit_log a "
                                          "ON a.actor_id = u.id WHERE u.role <> 'admin'")),
           "files": await db.scalar(text(f"SELECT count(*) FROM files WHERE {NOT_ADMIN_FILES}")), "tables": {}}
    for t in await _tables(db):
        out["tables"][t] = await db.scalar(text(f"SELECT count(*) FROM {t}"))
    out["leads"] = out["tables"].get("leads", 0)
    return out


async def _delete_records() -> None:
    async with AsyncSessionLocal() as db:
        before = await counts(db)
        await db.execute(text(f"UPDATE files SET deleted_at = now() WHERE {NOT_ADMIN_FILES}"))
        for t in await _tables(db):
            await db.execute(text(f"DELETE FROM {t}"))
        audit_service.record(db, actor=None, action="system.test_data_removed", entity_type="system",
                             after={"tables": before["tables"], "files": before["files"]})
        await db.commit()


async def _delete_retired(out) -> dict:
    async with AsyncSessionLocal() as db:
        # Links between people first, so a retired row is only kept for something that really needs it
        await db.execute(text("UPDATE users SET reporting_to = NULL WHERE reporting_to IN "
                              "(SELECT id FROM users WHERE role <> 'admin' AND email LIKE :r)"), {"r": RETIRED})
        await db.execute(text("UPDATE users SET approved_by = NULL WHERE approved_by IN "
                              "(SELECT id FROM users WHERE role <> 'admin' AND email LIKE :r)"), {"r": RETIRED})
        await db.execute(text(
            "UPDATE users SET name = 'Removed user', phone = NULL, password_hash = NULL, employee_code = '', branch = '', "
            "job_title = '', reporting_to = NULL, approved_by = NULL, rejection_reason = NULL, shift_id = NULL, "
            "permissions = '[]', categories = '[]' WHERE role <> 'admin' AND email LIKE :r"), {"r": RETIRED})
        # Every column that points at a person and would refuse the delete (read from the database, so a table
        # added later can't be forgotten)
        refs = (await db.execute(text(
            "SELECT c.conrelid::regclass::text, a.attname FROM pg_constraint c "
            "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1] "
            "WHERE c.contype = 'f' AND c.confrelid = 'users'::regclass AND c.confdeltype IN ('a', 'r')"))).all()
        free = " AND ".join(f"NOT EXISTS (SELECT 1 FROM {t} x WHERE x.{col} = u.id)" for t, col in refs)
        gone = (await db.execute(text(f"DELETE FROM users u WHERE u.role <> 'admin' AND u.email LIKE :r AND {free}"),
                                 {"r": RETIRED})).rowcount
        kept = await db.scalar(text("SELECT count(*) FROM users WHERE role <> 'admin' AND email LIKE :r"), {"r": RETIRED})
        audit_service.record(db, actor=None, action="system.test_users_removed", entity_type="system",
                             after={"deleted": gone, "kept_without_details": kept})
        await db.commit()
    out(f"Users deleted: {gone}. Kept without name, email or login (the activity log or other data names them): {kept}.")
    return {"deleted": gone, "kept": kept}


async def run(apply: bool = False, db_name: str = "", employees: int | None = None, leads: int | None = None,
              out=print) -> dict:
    async with AsyncSessionLocal() as db:
        c = await counts(db)
    out(f"Database: {c['db']}")
    out(f"Admins (never touched): {', '.join(c['admins']) or 'NONE'}")
    out(f"Employees to remove: {c['employees']} (of these, {c['in_log']} are named in the activity log: their row stays, empty)")
    out("Records to delete: " + ", ".join(f"{t} {n}" for t, n in c["tables"].items()))
    out(f"Uploaded files of these: {c['files']}")
    result = {"counts": c, "done": False, "failed": []}
    if not apply:
        out(f"Check only: nothing changed. To do it: --apply --db {c['db']} --employees {c['employees']} "
            f"--leads {c['leads']}   (after ./backup.sh)")
        return result
    if (db_name, employees, leads) != (c["db"], c["employees"], c["leads"]):
        out("STOPPED, nothing changed: --db, --employees or --leads is not what is here now. Run the check again "
            "and look at what is new before you repeat it.")
        result["failed"] = ["mismatch"]
        return result
    if not c["active_admins"]:
        out("STOPPED, nothing changed: there is no active admin.")
        result["failed"] = ["no admin"]
        return result
    await _delete_records()
    out("Records deleted.")
    staff = await reset_staff.run(apply=True, keep=set(), out=out)
    result["failed"] = staff["failed"]
    result.update(await _delete_retired(out))
    result["done"] = not staff["failed"]
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Remove all test data and every employee (admins stay).")
    p.add_argument("--apply", action="store_true", help="really do it (without it: only counts)")
    p.add_argument("--db", default="", help="the database name check-only printed")
    p.add_argument("--employees", type=int, help="the number check-only printed")
    p.add_argument("--leads", type=int, help="the number check-only printed")
    a = p.parse_args()
    result = asyncio.run(run(a.apply, a.db, a.employees, a.leads))
    if result["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
