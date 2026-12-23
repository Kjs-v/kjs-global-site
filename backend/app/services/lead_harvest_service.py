"""Lead harvesting: the KJS lead platform worked from the portal (backlog R147).

The lead platform keeps its own database and agent. Every action on the Lead harvesting pages is passed to its API
(LEAD_PLATFORM_URL + /api/leads/...) by this service, signed with LEAD_AGENT_SECRET and naming the person:
- X-Portal-User "kjs:<user id>", X-Portal-Role "manager" (harvest.manage) or "sales" (everyone else), a timestamp, and
  X-Portal-Signature = HMAC-SHA256 of "portal-user.{ts}.{METHOD}.{path and query}.{sha256(body)}.{user}.{role}".
  The lead platform checks it (lead/backend/app/leads/auth.py) and then applies its own rules: a "sales" person sees the
  leads given to them and the ones not given to anyone, and only a "manager" changes tasks, the block list, the review
  queue and fair contacts.
- Here, before that: reading needs harvest.view, anything else harvest.work. Each change that the lead platform accepts
  gets an audit row (who, what, which path), committed here.
- The CSV export takes buyer contacts out of the portal: it needs leads.download too, and gets an audit row, like the
  Leads page's Excel.
Only paths under /api/leads are reachable: never the agent's /internal routes.
"""

import hashlib
import hmac
import logging
import re
import time
from urllib.parse import parse_qsl

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services import audit_service

log = logging.getLogger(__name__)

VIEW, WORK, MANAGE = "harvest.view", "harvest.work", "harvest.manage"
DOWNLOAD = "leads.download"  # contacts leave the portal: as for the Leads page's Excel
BASE = "/api/leads"
READ = ("GET", "HEAD")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
# What may follow /api/leads/: letters, digits and . _ - /; no "..", no "//", and no "." part (httpx
# would drop it: "./export.csv" must not reach the export unseen). The query is passed as it came.
PATH_OK = re.compile(r"^(?!.*\.\.)(?!.*//)(?!(?:.*/)?\.(?:/|$))[A-Za-z0-9._\-/]{0,200}$")
MAX_BODY = (
    3 * 1024 * 1024
)  # security limit: the biggest body is a fair-contacts CSV (the lead platform caps it at 2 MB)
EXPORT = "export.csv"
NOT_CONNECTED = "Lead harvesting is not connected on this server yet."
NOT_ANSWERING = "The lead platform is not answering. Try again in a minute."


def sign_as(secret: str, method: str, path: str, body: bytes, ts: int, user: str, role: str) -> str:
    """The same as the lead platform's auth.sign_as."""
    msg = (
        f"portal-user.{ts}.{method.upper()}.{path}.{hashlib.sha256(body).hexdigest()}.{user}.{role}".encode()
    )
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def role_of(user: User) -> str:
    return "manager" if MANAGE in effective_permissions(user) else "sales"


def _client() -> httpx.AsyncClient:
    """One client per call (few calls a minute). Tests replace this with one on a fake transport."""
    return httpx.AsyncClient(base_url=settings.LEAD_PLATFORM_URL.rstrip("/"))


def _target(path: str, query: str) -> str:
    path = path.strip("/")
    if not PATH_OK.match(path):
        raise AppError(404, "not_found", "No such page in lead harvesting.")
    return BASE + (f"/{path}" if path else "") + (f"?{query}" if query else "")


def _check(user: User, method: str, export: bool) -> None:
    perms = effective_permissions(user)
    for needs in (VIEW if method in READ else WORK, *((DOWNLOAD,) if export else ())):
        if needs not in perms:
            log.warning("auth.permission_denied", extra={"needs": needs})
            raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": needs})


def _filters_used(query: str) -> dict:
    """The export's filters for its audit row (a NUL can't be stored in the database)."""
    return {k[:50].replace("\x00", ""): v[:200].replace("\x00", "") for k, v in parse_qsl(query)[:30]}


async def forward(
    db: AsyncSession,
    user: User,
    method: str,
    path: str,
    query: str = "",
    body: bytes = b"",
    content_type: str | None = None,
) -> tuple[int, str, bytes]:
    """Pass one call to the lead platform as this person. Returns (status, content type, body) of its answer."""
    method = method.upper()
    if method not in METHODS:
        raise AppError(405, "method_not_allowed", "This action is not allowed.")
    export = path.strip("/") == EXPORT
    _check(user, method, export)
    target = _target(path, query)
    if len(body) > MAX_BODY:
        raise AppError(413, "too_large", "This is too big to send.")
    secret = settings.LEAD_AGENT_SECRET
    if not settings.LEAD_PLATFORM_URL or len(secret) < 32:
        raise AppError(503, "harvest_not_set_up", NOT_CONNECTED)

    who, role, ts = f"kjs:{user.id}", role_of(user), int(time.time())
    headers = {
        "X-Portal-User": who,
        "X-Portal-Role": role,
        "X-Portal-Timestamp": str(ts),
        "X-Portal-Signature": sign_as(secret, method, target, body, ts, who, role),
    }
    if body:
        headers["Content-Type"] = content_type or "application/json"
    li = cfg().lead_agent
    timeout = li.export_timeout_seconds if export else li.call_timeout_seconds
    try:
        async with _client() as c:
            r = await c.request(method, target, content=body or None, headers=headers, timeout=timeout)
    except httpx.HTTPError as e:
        log.warning("harvest.unreachable", extra={"path": target, "error": type(e).__name__})
        raise AppError(503, "harvest_unreachable", NOT_ANSWERING) from None

    # 401 = our secret or clock is wrong, 5xx = the lead platform failed: setup problems, not the person's
    if r.status_code == 401 or r.status_code >= 500:
        log.warning("harvest.error", extra={"path": target, "status": r.status_code})
        raise AppError(503, "harvest_unreachable", NOT_ANSWERING)
    if r.status_code >= 400:
        raise _refused(r)

    if method not in READ:
        audit_service.record(
            db,
            actor=user,
            action=f"lead_harvest.{method.lower()}",
            entity_type="lead_harvest",
            entity_id=(target.split("?")[0][len(BASE) :] or "/")[:50],  # audit_log.entity_id holds 50
            after={"status": r.status_code, "role": role},
        )
        await db.commit()
    elif export:
        audit_service.record(
            db,
            actor=user,
            action="lead_harvest.exported",
            entity_type="lead_harvest",
            after={"role": role, "filters": _filters_used(query)},
        )
        await db.commit()
    return r.status_code, r.headers.get("content-type", "application/json"), r.content


def _refused(r: httpx.Response) -> AppError:
    """The lead platform's own refusal (403 not a manager, 404, 409, 422 bad input) in the portal's error shape."""
    try:
        detail = r.json().get("detail", "")
    except ValueError:
        detail = ""
    details: dict = {}
    if isinstance(detail, list):  # FastAPI's list of field errors
        details = {
            "errors": [{"loc": d.get("loc"), "msg": d.get("msg")} for d in detail[:5] if isinstance(d, dict)]
        }
        detail = "Some values are not right: " + "; ".join(
            f"{'.'.join(str(x) for x in (d.get('loc') or [])[1:])}: {d.get('msg')}"
            for d in detail[:3]
            if isinstance(d, dict)
        )
    status = r.status_code if r.status_code in (403, 404, 409, 413, 422) else 422
    code = {403: "harvest_forbidden", 404: "not_found", 409: "conflict", 413: "too_large"}.get(
        status, "harvest_refused"
    )
    return AppError(status, code, str(detail) or "The lead platform refused this.", details)


async def people(db: AsyncSession) -> list[dict]:
    """Portal people who can work leads, for "Given to" names and choices ("kjs:<id>" -> name)."""
    rows = (await db.execute(select(User).where(User.status == "active").order_by(User.name))).scalars().all()
    return [
        {"id": f"kjs:{u.id}", "name": u.name, "manager": MANAGE in effective_permissions(u)}
        for u in rows
        if WORK in effective_permissions(u)
    ]
