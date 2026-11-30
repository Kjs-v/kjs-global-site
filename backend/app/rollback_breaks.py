"""Before going back to code from before breaks (older than the breaks PRs). Run it with the NEW code.

The old code only knows check-ins and check-outs: a session whose last event is a break would never be closed by it
(tracked all night). This sends punch_out + punch_in 2 s later for such sessions, so tracking goes on as before.

  1. modules.ini: breaks = off (nobody starts a break)
  2. python -m app.rollback_breaks            shows what it would do; names the people on a break
  3. ask those people to check out (or end the break)
  4. python -m app.rollback_breaks --apply    refused while anyone is on a break
  5. remove the breaks line from modules.ini (the old code refuses a file with it), then deploy the old code.
     The breaks table may stay (no downgrade needed).

Safe to run twice: a session already sent again ends in a check-in and is left alone.
"""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import monitoring_link_service as svc


async def run(db: AsyncSession, apply: bool = False, now: datetime | None = None) -> dict:
    if apply and cfg().modules.breaks != "off":
        return {"refused": "Set breaks = off in config/modules.ini first (wait a few seconds).", "on_break": [], "resent": 0}
    sessions = sorted(await svc._open_sessions(db), key=lambda s: s[1])  # one order: two runs can't block each other
    now = now or datetime.now(timezone.utc)
    on_break, resent = [], 0
    for _, user_id, _ in sessions:
        await svc._lock(db, user_id)  # held until the end: nobody's session changes while we decide
        last = await svc.last_event(db, user_id)
        if last is None or last.event in (svc.IN, svc.OUT):
            continue
        if last.event == svc.BREAK_START:
            user = await db.get(User, user_id)
            on_break.append(user.name)
            continue
        resent += 1
        if apply:
            at = max(now, last.at + svc.ONE_SECOND)
            svc._add(db, user_id, svc.OUT, at, "auto", "rollback")
            svc._add(db, user_id, svc.IN, at + timedelta(seconds=2), "auto", "rollback")
    if apply and on_break:
        await db.rollback()
        return {"refused": "People are still on a break: ask them to check out first.", "on_break": on_break, "resent": 0}
    await (db.commit() if apply else db.rollback())
    return {"refused": "", "on_break": on_break, "resent": resent}


async def main(apply: bool) -> int:
    async with AsyncSessionLocal() as db:
        out = await run(db, apply)
    await svc.wait_for_pushes()
    print("On a break now:", ", ".join(out["on_break"]) or "nobody")
    print(("Sent again: " if apply else "Would send again: ") + f"{out['resent']} session(s)")
    if out["refused"]:
        print("NOTHING WAS CHANGED.", out["refused"])
    elif not apply:
        print("Nothing was changed. Add --apply to do it.")
    return 1 if out["refused"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--apply" in sys.argv[1:])))
