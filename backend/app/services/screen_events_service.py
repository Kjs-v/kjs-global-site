"""The TV's pop-ups: a PC locked, a P1 ticket raised, the website or the portal down (and back up).

Where they come from:
- PC locked: monitoring_service._ring, for a new lock.requested alert (lock.escalated is the same lock: no second
  pop-up). The alert id is the source, so a push and the catch-up job make one pop-up.
- P1: ticket_sla_service.p1_alert (it runs once per P1 incident).
- Website / portal: the screen_site_check job below (down after site_down_after failed checks in a row; back up
  on the first good one).

The TV asks for the ones after the last it showed. Kinds the super admin switched off are not sent; a hidden person
is never named; a ticket title only with the panel's details option on.
"""

import logging
import time as clock_time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm
from app.core.config.ini import cfg
from app.jobs.runner import job
from app.models.screen import ScreenEvent
from app.models.user import User
from app.services import screen_events, screen_people_service, screen_settings_service

log = logging.getLogger(__name__)
SETTING = {"pc_locked": "pc_locked", "p1": "p1", "site_down": "site_down", "site_up": "site_down"}
SITES = {"website": "Website", "portal": "Portal"}
BATCH = 20  # pop-ups sent to a TV at once (it shows them one after another)
OVERLAP = timedelta(minutes=2)  # sent again for a pop-up whose transaction committed late (see for_tv)


def _text(e: ScreenEvent, name: str | None, details: bool) -> tuple[str, str]:
    d = e.data or {}
    if e.kind == "pc_locked":
        return "PC locked", f"{name}'s laptop is locked" if name else "A laptop is locked"
    if e.kind == "p1":
        number = d.get("number", "")
        return "P1 ticket raised", f"{number}: {d.get('title', '')}" if details and d.get("title") else number
    site = SITES.get(d.get("site"), "Website")
    if e.kind == "site_down":
        return f"{site} down", f"Not answering since {hm(e.created_at)}"
    return f"{site} back up", f"Answering again at {hm(e.created_at)}"


async def for_tv(db: AsyncSession, after: int | None) -> dict:
    """The pop-ups after `after` (None: only where to start from: a TV just opened shows no old news).

    Ids are handed out when a row is written but seen only when its transaction commits (a P1 commits with its
    ticket), so a lower id can appear after a higher one was sent. The last OVERLAP of pop-ups is therefore sent
    again each time: the TV skips the ids it already showed. A full batch moves the TV only to its last row, so a
    burst is shown in turns, never cut."""
    last = await db.scalar(select(ScreenEvent.id).order_by(ScreenEvent.id.desc()).limit(1)) or 0
    if after is None:
        return {"last_id": last, "popups": []}
    s = await screen_settings_service.get_settings(db)
    on = {k for k, v in s["popups"].items() if v}
    kinds = [k for k, setting in SETTING.items() if setting in on]
    now = datetime.now(timezone.utc)
    fresh = and_(
        ScreenEvent.kind.in_(kinds),
        ScreenEvent.created_at >= now - timedelta(minutes=cfg().screen.popup_max_age_minutes),
    )
    q = select(ScreenEvent).order_by(ScreenEvent.id).limit(BATCH)
    new = list(await db.scalars(q.where(fresh, ScreenEvent.id > after)))
    again = list(
        await db.scalars(q.where(fresh, ScreenEvent.id <= after, ScreenEvent.created_at >= now - OVERLAP))
    )
    rows = again + new
    hidden = await screen_people_service.hidden_ids(db)
    ids = {e.user_id for e in rows if e.user_id and e.user_id not in hidden}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()) if ids else {}
    out = []
    for e in rows:
        title, text = _text(e, names.get(e.user_id), s["panel"]["details"])
        out.append({"id": e.id, "kind": e.kind, "title": title, "text": text, "at": e.created_at})
    return {
        "last_id": new[-1].id if len(new) == BATCH else max([last, after] + [e.id for e in new]),
        "popup_seconds": s["popup_seconds"],
        "popups": out,
    }


# ---------- The website and the portal: checked every site_check_seconds ----------

_state: dict[str, dict] = {}  # site -> {"fails": n, "down": bool}; the jobs run in one process
_checked_at = 0.0


async def _answers(client: httpx.AsyncClient, url: str) -> bool:
    try:
        r = await client.get(url)
    except httpx.HTTPError:
        return False
    return r.status_code < 500  # a 4xx is a page problem, not the server down


@job("screen_site_check", any_time=True, module="screen")
async def site_check(db: AsyncSession, client: httpx.AsyncClient | None = None) -> dict:
    """Checks the website and the portal; a pop-up when one goes down (site_down_after failures in a row) and when
    it is back. Also deletes pop-ups older than keep_events_days."""
    global _checked_at
    c = cfg().screen
    now = clock_time.monotonic()
    if now - _checked_at < c.site_check_seconds - 5:  # the job ticks every minute; checks may be rarer
        return {"skipped": "not yet"}
    _checked_at = now
    changed = []
    own = client is None
    client = client or httpx.AsyncClient(timeout=c.site_check_timeout_seconds, follow_redirects=True)
    try:
        for site, url in (("website", c.website_url), ("portal", c.portal_url)):
            if (
                site not in _state
            ):  # after a restart: down if its last pop-up said so (its "back up" still comes)
                last = await db.scalar(
                    select(ScreenEvent.kind)
                    .where(
                        ScreenEvent.kind.in_(("site_down", "site_up")),
                        ScreenEvent.data["site"].astext == site,
                    )
                    .order_by(ScreenEvent.id.desc())
                    .limit(1)
                )
                _state[site] = {"fails": 0, "down": last == "site_down"}
            st = _state[site]
            ok = await _answers(client, url)
            st["fails"] = 0 if ok else st["fails"] + 1
            if not ok and not st["down"] and st["fails"] >= c.site_down_after:
                st["down"] = True
                changed.append(site)
                stamp = datetime.now(timezone.utc).isoformat()
                await screen_events.add(db, "site_down", f"site_down:{site}:{stamp}", site=site)
            elif ok and st["down"]:
                st["down"] = False
                changed.append(site)
                stamp = datetime.now(timezone.utc).isoformat()
                await screen_events.add(db, "site_up", f"site_up:{site}:{stamp}", site=site)
    finally:
        if own:
            await client.aclose()
    keep = datetime.now(timezone.utc) - timedelta(days=c.keep_events_days)
    await db.execute(delete(ScreenEvent).where(ScreenEvent.created_at < keep))
    await db.commit()
    return {"changed": changed, "down": sorted(s for s, v in _state.items() if v["down"])}
