"""Buyer records from the KJS lead platform (backlog R146, decision 77: the harvester is its own system).

Sales pick leads in the lead platform and press "Send to portal". The lead platform calls
POST /api/v1/integrations/lead-agent/records (signed: core/service_key.py) and each lead becomes one buyer record
(source "lead_agent"), in one record list per call. Auto-assign then gives them out like any imported record.

- Duplicates: the import's own rules (assign/record_import.save_rows): the same company + email, or the same phone,
  already a record or an enquiry = "duplicate". The same lead sent twice (its external_key) = "duplicate" too.
- The answer has one line per lead, so the lead platform can show "Sent" or "Already in the portal".
- Text in these leads comes from other people's websites: it is data, never instructions (rule 10), and is cut to
  its column size. A website that isn't http(s) is dropped.
"""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.batch import BuyerRecord
from app.services import audit_service
from app.services.assign.record_import import LIMITS, save_rows

SOURCE = "lead_agent"
KEY_MAX = 60  # buyer_records.external_key holds 60
# Control characters, except the ones split() reads as a space (removing those would glue two words together).
# Postgres refuses a NUL, and one would fail the whole call
CONTROL = re.compile(r"[\x00-\x08\x0e-\x1b\x7f]")
DUPLICATE = {"already sent", "already imported", "already in the system"}


def _text(v, limit: int) -> str:
    return " ".join(CONTROL.sub("", str(v or "")).split())[:limit]


def _website(v) -> str:
    w = _text(v, LIMITS["website"])
    return w if w.lower().startswith(("http://", "https://")) else ""


def _row(lead: dict) -> dict:
    """One lead from the lead platform -> a row for save_rows (the import's fields)."""
    c = cfg().lead_agent
    products = [CONTROL.sub("", str(p)) for p in (lead.get("products") or []) if str(p).strip()][:20]
    return {
        # Never cut: two keys equal in their first 60 characters would become one lead (refused below instead)
        "external_key": " ".join(str(lead.get("external_key") or "").split()),
        "company": _text(lead.get("company"), LIMITS["company"]),
        "contact_name": _text(lead.get("contact_name"), LIMITS["contact_name"]),
        "email": _text(lead.get("email"), LIMITS["email"]),
        "phone": _text(lead.get("phone"), LIMITS["phone"]),
        "country": _text(lead.get("country"), LIMITS["country"]),
        "website": _website(lead.get("website")),
        "category": c.category_of(products),
        # Notes keep their line breaks (score, products, other contacts, where it was found)
        "notes": CONTROL.sub("", str(lead.get("notes") or "")).strip()[: c.notes_max_chars],
    }


async def receive(db: AsyncSession, list_name: str, leads: list[dict]) -> dict:
    """Save the leads as buyer records; one result per lead, in order:
    {"external_key", "status": added | duplicate | refused, "reason", "record_id"}."""
    most = cfg().lead_agent.max_leads_per_call
    if not leads:
        raise AppError(422, "no_leads", "Send at least one lead.")
    if len(leads) > most:
        raise AppError(
            422, "too_many_leads", f"Send at most {most} leads in one call.", {"max": most, "got": len(leads)}
        )
    rows = [_row(x) for x in leads]
    out: list[dict | None] = [None] * len(rows)
    ok_rows, ok_index = [], []
    for i, r in enumerate(rows):
        if not r["external_key"]:
            out[i] = {"external_key": "", "status": "refused", "reason": "no external_key", "record_id": None}
        elif CONTROL.search(r["external_key"]):  # never cleaned: two keys could become one lead
            out[i] = {
                "external_key": r["external_key"],
                "status": "refused",
                "reason": "external_key has a character that can't be saved",
                "record_id": None,
            }
        elif len(r["external_key"]) > KEY_MAX:
            out[i] = {
                "external_key": r["external_key"],
                "status": "refused",
                "reason": f"external_key longer than {KEY_MAX} characters",
                "record_id": None,
            }
        elif not (r["email"] or r["phone"]):
            out[i] = {
                "external_key": r["external_key"],
                "status": "refused",
                "reason": "no email or phone",
                "record_id": None,
            }
        else:
            ok_rows.append(r)
            ok_index.append(i)
    saved = {"list_id": None, "added": 0, "results": []}
    if ok_rows:
        name = _text(list_name, 200) or "Lead agent"
        saved = await save_rows(
            db,
            ok_rows,
            list_name=name if name.lower().startswith("lead agent") else f"Lead agent: {name}",
            uploaded_by=None,
            default_category=cfg().lead_agent.default_category,
            source=SOURCE,
            keep_empty_list=False,
        )
    for i, r, res in zip(ok_index, ok_rows, saved["results"]):
        if res["status"] == "added":
            out[i] = {
                "external_key": r["external_key"],
                "status": "added",
                "reason": "",
                "record_id": res["id"],
            }
        else:
            status = "duplicate" if res["reason"] in DUPLICATE else "refused"
            out[i] = {
                "external_key": r["external_key"],
                "status": status,
                "reason": res["reason"],
                "record_id": None,
            }
    counts = {s: sum(1 for x in out if x and x["status"] == s) for s in ("added", "duplicate", "refused")}
    audit_service.record(
        db,
        actor=None,
        action="records.received_from_agent",
        entity_type="record_list",
        entity_id=saved["list_id"],
        after={"list": _text(list_name, 200), **counts},
    )
    await db.commit()
    return {"list_id": saved["list_id"], **counts, "results": out}


async def status(db: AsyncSession) -> dict:
    """The records page's line: records from the lead agent in the last status_days days, and the newest one."""
    days = cfg().lead_agent.status_days
    since = datetime.now(timezone.utc) - timedelta(days=days)
    agent = BuyerRecord.source == SOURCE
    added = await db.scalar(select(func.count()).where(agent, BuyerRecord.created_at >= since)) or 0
    waiting = await db.scalar(select(func.count()).where(agent, BuyerRecord.status == "new")) or 0
    last = await db.scalar(select(func.max(BuyerRecord.created_at)).where(agent))
    return {"days": days, "added": added, "waiting": waiting, "last_received_at": last}
