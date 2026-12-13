"""Before going back to code from before breaks (older than the breaks PRs). Run it with the NEW code.

The old code only knows check-ins and check-outs: a session whose last event is a break would never be closed by it
(tracked all night). This adds punch_out + punch_in right after their last event, so tracking goes on as before. One
already past its auto check-out time is only closed: the person has left.

  1. modules.ini: breaks = off; wait 2 minutes (nobody starts a break)
  2. python -m app.rollback_breaks            shows what it would do; names the people on a break
  3. ask those people to check out (or end the break)
  4. python -m app.rollback_breaks --apply    refused while anyone is on a break
     (can't reach someone? add --close-breaks: their laptop tracking stops until they check out and in again)
  5. remove the breaks line from modules.ini (the old code refuses a file with it)
  6. deploy/README.md section 4, steps 1 and 2 only (TAG in .env). NOT step 3: restoring the backup would lose these
     events; the old code runs fine with the breaks table. NOT deploy.sh on the old code: its migration step stops,
     because the database is ahead.

Safe to run twice: a session already sent again ends in a check-in and is left alone.
"""

import asyncio
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ini
from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.models.breaks import Break
from app.models.user import User
from app.services import break_service
from app.services import monitoring_link_service as svc
from app.services.monitoring_link import feed, shift_math


async def run(
    db: AsyncSession, apply: bool = False, now: datetime | None = None, close_breaks: bool = False
) -> dict:
    cfg()  # loads the files, so REFUSED is up to date
    out = {"refused": "", "on_break": [], "resent": 0, "closed": 0, "crm_only": 0}
    if "modules" in ini.REFUSED:  # the server may still run with its last good values (breaks on)
        return out | {"refused": "config/modules.ini has a mistake: fix it first."}
    if cfg().modules.breaks != "off":
        return out | {"refused": "Set breaks = off in config/modules.ini first, and wait 2 minutes."}
    now = now or datetime.now(timezone.utc)
    known: set[int] = set()  # people on a break, or closed by this run
    todo: list[
        tuple[int, datetime, datetime, bool]
    ] = []  # decided first, written after, so the commit comes at once
    for _, user_id, _ in sorted(await feed._open_sessions(db), key=lambda s: s[1]):
        if apply:
            await break_service.lock_open_break(db, user_id)  # lock order; a look takes no locks
            await svc._lock(db, user_id)
        last = await svc.last_event(db, user_id)
        if last is None or last.event in (feed.IN, feed.OUT):
            continue
        planned = await svc.planned_out(db, last)
        user = await db.get(User, user_id)
        gone = planned <= now
        if last.event == svc.BREAK_START and not gone:
            if not (close_breaks or user.status != "active"):
                out["on_break"].append(user.name)
                known.add(user_id)
                continue
            planned, gone = now, True
        todo.append((user_id, planned, last.at, gone))
        out["closed" if gone else "resent"] += 1
        if gone:
            known.add(user_id)
    open_now = set((await db.scalars(select(Break.user_id).where(Break.ended_at.is_(None)))).all())
    out["crm_only"] = len(open_now - known)
    if apply and out["on_break"]:
        await db.rollback()
        return out | {
            "refused": "People are still on a break: ask them to check out first.",
            "resent": 0,
            "closed": 0,
        }
    if apply:
        for user_id, planned, last_at, gone in todo:
            # A pair right after the last event: the auto check-out time and later fixes work as if it was never there
            at = max(planned, last_at + shift_math.ONE_SECOND) if gone else last_at + shift_math.ONE_SECOND
            svc._add(db, user_id, feed.OUT, at, "auto", "rollback")
            b = await break_service.open_break(db, user_id) if gone else None
            if b is not None and b.started_at < planned:
                break_service.close(db, b, at, "auto", None)
            if not gone:
                svc._add(db, user_id, feed.IN, at + timedelta(seconds=2), "auto", "rollback")
        await db.commit()
    else:
        await db.rollback()
    return out


async def main(apply: bool, close_breaks: bool = False) -> int:
    async with AsyncSessionLocal() as db:
        out = await run(db, apply, close_breaks=close_breaks)
    await svc.wait_for_pushes()
    if out["refused"]:
        print("NOTHING WAS CHANGED.", out["refused"])
    if out["on_break"]:
        print("On a break now:", ", ".join(out["on_break"]))
    if not out["refused"]:
        did = "" if apply else "would be "
        print(
            f"{out['resent']} session(s) {did}sent again, {out['closed']} forgotten one(s) {did}closed, "
            f"{out['crm_only']} break(s) open only in the CRM (harmless: the next check-in with the new code ends them)."
        )
        if not apply and out["on_break"]:
            print("Nothing was changed. --apply is refused until they check out.")
        elif not apply:
            print("Nothing was changed. Add --apply to do it.")
    return 1 if out["refused"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--apply" in sys.argv[1:], "--close-breaks" in sys.argv[1:])))
