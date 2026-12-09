"""Example people for the Employees window (attendance page), to try it before the real hierarchy is known.

LOCAL ONLY: it refuses to run where APP_ENV is production (the live / UAT server), or where this backend is linked to
a laptop-monitoring server (MONITORING_BASE_URL or MONITORING_API_KEY set): every active person would go there. On
the live server the admin builds the real tree in the Manage tab instead.

Run (from backend/):
    python -m app.seed_people_demo            # adds what is missing (safe to run again)
    python -m app.seed_people_demo --remove   # takes every example person out again

The example people:
- emails demo.<name>@example.invalid (".invalid" never receives mail), no login (no Firebase account, no password)
- no leads, no batches (is_available off, no categories), no emails (notify_email off)
- Ramesh K (Managing Director) is the top: an admin with no manager, as the window needs. He can't log in.
- 16 in a tree under him (5 departments), 2 waiting to be placed (Ravi T, Anjali P)
- today: 2 on leave, 2 absent, the rest checked in; birthdays spread over the next weeks
"""

import argparse
import asyncio
import sys
from datetime import date, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service, role_service

DOMAIN = "@example.invalid"
PREFIX = "demo."
# key, name, job title, department, manager's key, birthday (MM-DD), today (present | leave | absent)
PEOPLE = [
    ("ramesh", "Ramesh K", "Managing Director", "", None, "01-12", "present"),
    ("sunita", "Sunita R", "HR Manager", "HR", "ramesh", "12-05", "present"),
    ("arjun", "Arjun P", "Sales Head", "Sales", "ramesh", "12-21", "present"),
    ("meera", "Meera S", "Operations Head", "Operations", "ramesh", "03-04", "leave"),
    ("kiran", "Kiran D", "Accounts Manager", "Accounts", "ramesh", "12-15", "present"),
    ("vikram", "Vikram N", "IT Lead", "IT", "ramesh", "07-19", "present"),
    ("pooja", "Pooja M", "HR Executive", "HR", "sunita", "12-30", "present"),
    ("sameer", "Sameer T", "Recruiter", "HR", "sunita", "05-11", "absent"),
    ("divya", "Divya L", "Sales Executive", "Sales", "arjun", "12-09", "present"),
    ("rahul", "Rahul G", "Sales Executive", "Sales", "arjun", "09-27", "present"),
    ("anil", "Anil B", "Field Sales", "Sales", "arjun", "01-02", "leave"),
    ("lakshmi", "Lakshmi V", "Supervisor", "Operations", "meera", "12-12", "present"),
    ("imran", "Imran S", "Store Keeper", "Operations", "lakshmi", "08-08", "present"),
    ("neha", "Neha J", "Accountant", "Accounts", "kiran", "01-03", "present"),
    ("harish", "Harish C", "Developer", "IT", "vikram", "04-22", "absent"),
    ("fatima", "Fatima Z", "Support Engineer", "IT", "vikram", "11-30", "present"),
    ("ravi", "Ravi T", "Sales Executive", "", None, "12-18", "present"),  # waiting to be placed
    ("anjali", "Anjali P", "Accounts Assistant", "", None, "02-14", "present"),  # waiting to be placed
]


def email(key: str) -> str:
    return f"{PREFIX}{key}{DOMAIN}"


def is_demo(e: str) -> bool:
    return e.startswith(PREFIX) and e.endswith(DOMAIN)


async def add() -> dict:
    """Adds the example people who are missing, and today's attendance for them. Returns counts."""
    today = attendance_service.today_local()
    async with AsyncSessionLocal() as db:
        await role_service.ensure_starting_roles(db)
        admin_role, staff_role = await role_service.by_name(db, "Admin"), await role_service.default_role(db)
        have = {
            u.email: u
            for u in await db.scalars(select(User).where(User.email.in_([email(p[0]) for p in PEOPLE])))
        }
        ids: dict[str, int] = {e.split("@")[0][len(PREFIX) :]: u.id for e, u in have.items()}
        added = 0
        for (
            key,
            name,
            job,
            dept,
            boss,
            dob,
            _,
        ) in PEOPLE:  # in order: a manager is always made before their people
            if email(key) in have:
                continue
            m, d = (int(x) for x in dob.split("-"))
            u = User(
                name=name,
                email=email(key),
                status="active",
                job_title=job,
                branch=dept,
                reporting_to=ids.get(boss) if boss else None,
                date_of_birth=date(1990, m, d),
                employee_code=f"DEMO-{len(ids) + 1:02d}",
                is_available=False,
                categories=[],
                notify_email=False,
                notify_whatsapp=False,
                permissions=[],
                joined_on=today - timedelta(days=400),
            )
            role = admin_role if key == "ramesh" else staff_role
            if role is not None:
                role_service.apply_role(u, role)
            if key == "ramesh":
                u.role = "admin"  # the top of the tree is an admin (also without roles)
            db.add(u)
            await db.flush()
            ids[key] = u.id
            added += 1
        # Today's attendance (only rows not there yet): leave, or a check-in between 09:05 and 09:45 IST
        marked = set(
            await db.scalars(
                select(Attendance.user_id).where(
                    Attendance.day == today, Attendance.user_id.in_(ids.values())
                )
            )
        )
        rows = 0
        for n, (key, *_, state) in enumerate(PEOPLE):
            uid = ids[key]
            if uid in marked or state == "absent":
                continue
            if state == "leave":
                db.add(Attendance(user_id=uid, day=today, status="leave", source="leave"))
            else:
                at = attendance_service.to_utc(today, f"09:{5 + (n * 7) % 40:02d}")
                db.add(Attendance(user_id=uid, day=today, check_in_at=at, status="present"))
            rows += 1
        await db.commit()
        return {"added": added, "already_there": len(have), "attendance_rows": rows}


async def remove() -> dict:
    """Takes the example people out: their attendance and bells, then the people. Anyone real who was moved under
    one of them goes back to waiting (no manager). Only someone something real points at (a lead, a task, a chat)
    stays, switched off, so nothing real is lost; the others are deleted."""
    async with AsyncSessionLocal() as db:
        demo = [
            u
            for u in await db.scalars(select(User).where(User.email.like(f"{PREFIX}%{DOMAIN}")))
            if is_demo(u.email)
        ]
        ids = [u.id for u in demo]
        if not ids:
            return {"removed": 0, "switched_off": 0, "real_people_unlinked": 0}
        unlinked = (
            await db.execute(
                update(User).where(User.reporting_to.in_(ids), User.id.notin_(ids)).values(reporting_to=None)
            )
        ).rowcount
        await db.execute(
            update(User).where(User.id.in_(ids)).values(reporting_to=None)
        )  # no order needed below
        await db.execute(delete(Attendance).where(Attendance.user_id.in_(ids)))
        await db.execute(delete(Notification).where(Notification.user_id.in_(ids)))
        removed = switched_off = 0
        for uid in ids:  # one at a time: only someone something real points at stays (switched off)
            try:
                async with db.begin_nested():  # a savepoint: a refused delete undoes only this person
                    await db.execute(delete(User).where(User.id == uid))
                removed += 1
            except IntegrityError:
                await db.execute(update(User).where(User.id == uid).values(status="disabled", branch=""))
                switched_off += 1
        await db.commit()
        return {"removed": removed, "switched_off": switched_off, "real_people_unlinked": unlinked}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Example people for the Employees window (local only).")
    ap.add_argument("--remove", action="store_true", help="take every example person out again")
    args = ap.parse_args(argv)
    if settings.is_production:
        print(
            "Refused: APP_ENV is production. Example people would reach the laptop-monitoring server and get "
            "notifications. Build the real hierarchy in the Employees window's Manage tab instead."
        )
        return 2
    if (
        settings.MONITORING_BASE_URL or settings.MONITORING_API_KEY
    ):  # it would push them, or serve them to its poll
        print(
            "Refused: this backend is linked to a laptop-monitoring server (MONITORING_BASE_URL or "
            "MONITORING_API_KEY is set), which would receive the example people. Unset both in .env first."
        )
        return 2
    result = asyncio.run(remove() if args.remove else add())
    print(", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in result.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
