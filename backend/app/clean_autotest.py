"""Remove the test data the 26 Nov E2E run left on the live server, and nothing else. Real employees stay.

What goes:
1. Every lead (with its notes, lead notifications, attached files and the follow-up tasks made from it: those
   point at a lead only by text, "lead:12"). Since go-live no enquiry is real.
2. Website rows whose text starts with "AUTOTEST": products (and their photos), categories, stats, partner logos,
   client packs, pop-up activity lines, and the old hero slides and offers (tables still there, code gone: R138).
   A category that still holds a product that stays is never deleted.
3. People whose email or name starts with "autotest" (not already retired) are retired as in reset_staff
   (Firebase login deleted, email freed, disabled). Admins only with --admin-id (the ZAP admin, id 49).

On the server (from deploy/):
    ./backup.sh                                   # and check the file exists
    C="docker compose -f docker-compose.prod.yml"
    $C exec backend python -m app.clean_autotest                       # check only: lists and counts, changes nothing
    $C exec backend python -m app.clean_autotest --admin-id 49         # the same, with the ZAP admin listed
    $C exec backend python -m app.clean_autotest --apply --site <address> --rows <n> --people <n> [--admin-id 49]

--site, --rows and --people must be what the check printed, at the moment of deleting (the tables are locked), or
nothing changes: a wrong server, or a new lead or person since the check, stops it. Step 3 runs one person at a
time after step 2: if one fails, run the check again and --apply with its new numbers (rows 0, only those left).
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

TAG = "autotest%"  # ILIKE, so AUTOTEST, Autotest and autotest.* emails all match
# (table, the column whose text marks a test row), deleted in this order; tables a database lacks are skipped
WEBSITE = (
    ("products", "name"),
    ("categories", "name"),
    ("hero_stats", "label"),
    ("brand_partners", "name"),
    ("client_packs", "name"),
    ("activity_lines", "text"),
    ("hero_slides", "title"),
    ("offers", "text"),
)
# A category is only removed when no product that stays is in it
KEEP_CATEGORY = (
    " AND NOT EXISTS (SELECT 1 FROM products p WHERE p.category_id = categories.id AND p.name NOT ILIKE :tag)"
)


def _people(admin_id: int | None) -> tuple[str, dict]:
    where = (
        f"email NOT LIKE '%{reset_staff.RETIRED_DOMAIN}' AND (email ILIKE :tag OR name ILIKE :tag"
        + (" OR id = :admin)" if admin_id else ")")
        + (" AND (role <> 'admin' OR id = :admin)" if admin_id else " AND role <> 'admin'")
    )
    return where, {"tag": TAG} | ({"admin": admin_id} if admin_id else {})


async def _have(db) -> set[str]:
    return set((await db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))).all())


def _where(table: str, col: str) -> str:
    return f"{col} ILIKE :tag" + (KEEP_CATEGORY if table == "categories" else "")


async def counts(db, admin_id: int | None = None) -> dict:
    have = await _have(db)
    rows = {
        "leads": await db.scalar(text("SELECT count(*) FROM leads")),
        "lead_tasks": await db.scalar(text("SELECT count(*) FROM tasks WHERE source = 'lead'")),
    }
    names: dict[str, list[str]] = {}
    for t, col in WEBSITE:
        if t in have:
            found = (
                await db.scalars(
                    text(f"SELECT {col} FROM {t} WHERE {_where(t, col)} ORDER BY id"), {"tag": TAG}
                )
            ).all()
            rows[t], names[t] = len(found), list(found)
    where, p = _people(admin_id)
    people = (
        await db.execute(text(f"SELECT id, email, name, role FROM users WHERE {where} ORDER BY id"), p)
    ).all()
    return {
        "site": settings.PUBLIC_BASE_URL,
        "db": await db.scalar(text("SELECT current_database()")),
        "rows": rows,
        "total": sum(rows.values()),
        "names": names,
        "leads_not_tagged": await db.scalar(
            text("SELECT count(*) FROM leads WHERE name NOT ILIKE :tag"), {"tag": TAG}
        ),
        "lead_sources": dict(
            (await db.execute(text("SELECT source, count(*) FROM leads GROUP BY source"))).all()
        ),
        "people": [tuple(r) for r in people],
        "admin": (
            await db.execute(
                text("SELECT id, email, name, role, status FROM users WHERE id = :i"), {"i": admin_id}
            )
        ).first()
        if admin_id
        else None,
        "active_admins": await db.scalar(
            text(
                "SELECT count(*) FROM users WHERE role = 'admin' AND status = 'active'"
                + (" AND id <> :i" if admin_id else "")
            ),
            {"i": admin_id} if admin_id else {},
        ),
    }


async def _delete_rows(site: str, rows: int, admin_id: int | None) -> dict | None:
    """Step 1 and 2 in one transaction. The counts, or None (nothing changed) if they no longer match."""
    async with AsyncSessionLocal() as db:
        have = await _have(db)
        tables = ["leads", "lead_notes", "tasks", "files", "notifications"] + [
            t for t, _ in WEBSITE if t in have
        ]
        await db.execute(text("SET LOCAL lock_timeout = '15s'"))
        await db.execute(text(f"LOCK TABLE {', '.join(tables)} IN EXCLUSIVE MODE"))
        c = await counts(db, admin_id)
        if (site, rows) != (c["site"], c["total"]):
            await db.rollback()
            return None
        p = {"tag": TAG}
        # Files first (they point at rows by id or slug): marked deleted, the purge job removes the stored copy
        files = (
            await db.execute(
                text(
                    "UPDATE files SET deleted_at = now() WHERE deleted_at IS NULL AND ("
                    "owner_type = 'lead' OR (owner_type = 'product' AND owner_id IN (SELECT slug FROM products WHERE name ILIKE :tag))"
                    + (
                        " OR id IN (SELECT logo_file_id FROM brand_partners WHERE name ILIKE :tag)"
                        if "brand_partners" in have
                        else ""
                    )
                    + (
                        " OR id IN (SELECT photo_file_id FROM client_packs WHERE name ILIKE :tag)"
                        if "client_packs" in have
                        else ""
                    )
                    + ")"
                ),
                p,
            )
        ).rowcount
        notes = (await db.execute(text("DELETE FROM notifications WHERE kind LIKE 'lead.%'"))).rowcount
        await db.execute(text("DELETE FROM tasks WHERE source = 'lead'"))
        await db.execute(text("DELETE FROM leads"))  # lead_notes go with them (ON DELETE CASCADE)
        for t, col in WEBSITE:
            if t in have:
                await db.execute(text(f"DELETE FROM {t} WHERE {_where(t, col)}"), p)
        audit_service.record(
            db,
            actor=None,
            action="system.autotest_removed",
            entity_type="system",
            after={"rows": c["rows"], "files": files, "lead_notifications": notes},
        )
        await db.commit()
        return c | {"files": files, "lead_notifications": notes}


async def run(
    apply: bool = False,
    site: str = "",
    rows: int | None = None,
    people: int | None = None,
    admin_id: int | None = None,
    out=print,
) -> dict:
    async with AsyncSessionLocal() as db:
        c = await counts(db, admin_id)
    result = {"counts": c, "done": False, "failed": []}

    def stop(why: str, message: str) -> dict:
        out(f"STOPPED, nothing changed: {message}")
        result["failed"] = [why]
        return result

    out(f"Site: {c['site']}   Database: {c['db']}")
    out(
        f"Leads to delete: {c['rows']['leads']} (by source: {c['lead_sources'] or 'none'}; "
        f"without AUTOTEST in the name: {c['leads_not_tagged']}). Their follow-up tasks: {c['rows']['lead_tasks']}"
    )
    for t, found in c["names"].items():
        out(f"{t}: {len(found)}" + "".join(f"\n  {n}" for n in found))
    if admin_id:
        a = c["admin"]
        out(
            f"--admin-id {admin_id}: "
            + (f"{a.email} / {a.name} / {a.role} / {a.status}" if a else "NO SUCH USER")
        )
    out(
        f"People to retire: {len(c['people'])}"
        + "".join(f"\n  #{i}  {e}  {n}  ({r})" for i, e, n, r in c["people"])
    )
    if not apply:
        out(
            f"Check only: nothing changed. To do it, after ./backup.sh: --apply --site {c['site']} --rows {c['total']} "
            f"--people {len(c['people'])}" + (f" --admin-id {admin_id}" if admin_id else "")
        )
        return result
    if site != c["site"]:
        return stop("mismatch", "--site is not this server's address.")
    if admin_id and c["admin"] is None:
        return stop("admin", f"there is no user {admin_id}.")
    if not c["active_admins"]:
        return stop("no admin", "no active admin would be left.")
    if people != len(c["people"]):
        return stop("mismatch", "--people is not what is here now. Run the check again.")
    if c["people"]:
        try:  # a harmless question first: without Firebase the logins would stay
            if not firebase.enabled():
                return stop("firebase", "Firebase is not set up here, so logins can't be removed.")
            await firebase.uid_by_email("clean-autotest-check@kjsindia.com")
        except AppError as e:
            return stop("firebase", f"Firebase does not answer ({e.message}).")
    if c["total"]:
        done = await _delete_rows(site, rows, admin_id)
        if done is None:
            return stop(
                "mismatch", "--rows is not what is here now. Run the check again and look at what is new."
            )
        out(
            f"Deleted {done['total']} rows. Files marked deleted: {done['files']}. "
            f"Lead notifications deleted: {done['lead_notifications']}."
        )
    elif rows:
        return stop("mismatch", "--rows is not what is here now (0). Run the check again.")
    async with AsyncSessionLocal() as db:
        by_id = await db.scalar(
            text(
                "SELECT id FROM users WHERE role = 'admin' AND status = 'active'"
                + (" AND id <> :i" if admin_id else "")
                + " ORDER BY id LIMIT 1"
            ),
            {"i": admin_id} if admin_id else {},
        )
        for user_id, email, _, _ in c["people"]:
            uid = await db.scalar(text("SELECT firebase_uid FROM users WHERE id = :i"), {"i": user_id})
            if not await reset_staff.retire(db, user_id, email, uid, by_id, out):
                result["failed"].append(email)
    out(
        f"Retired {len(c['people']) - len(result['failed'])} of {len(c['people'])}. Failed: {len(result['failed'])}"
        + (
            " (run the check again, then --apply with its numbers, to finish them)."
            if result["failed"]
            else "."
        )
    )
    result["done"] = not result["failed"]
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Remove the AUTOTEST data and all leads (real employees stay).")
    p.add_argument("--apply", action="store_true", help="really do it (without it: only lists and counts)")
    p.add_argument("--site", default="", help="the site address the check printed")
    p.add_argument("--rows", type=int, help="the number of rows the check printed")
    p.add_argument("--people", type=int, help="the number of people the check printed")
    p.add_argument("--admin-id", type=int, help="also retire this admin (the ZAP admin, id 49)")
    a = p.parse_args()
    result = asyncio.run(run(a.apply, a.site, a.rows, a.people, a.admin_id))
    if result["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
