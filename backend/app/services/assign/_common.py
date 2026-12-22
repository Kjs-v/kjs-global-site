"""Helpers shared by the assign modules: the logger, what counts as worked / giveable, phone matching,
closing a finished batch's ticket."""

import logging
import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.modules import visible
from app.core.outcomes import WASTE
from app.core.permissions import effective_permissions
from app.models.batch import Batch, BuyerRecord
from app.models.user import User
from app.services import ticket_work_service

log = logging.getLogger("app.services.assign_service")  # the name it had before the split


WORKED = ("done", "skipped", "call_back")  # a batch with any of these was worked (a call back is a call made)


def _giveable() -> tuple:
    """A record that may be handed out: new, not waste, its no-reply tries not used up. One place for run(), the
    preview and the overview's "unassigned" count, so they never disagree."""
    return (
        BuyerRecord.status == "new",
        BuyerRecord.lead_id.is_(None),  # made a lead: it belongs to the leads flow now
        BuyerRecord.result.not_in(WASTE),  # never sent again, whatever happened to its status
        BuyerRecord.no_reply_count < cfg().assign.no_reply_tries,  # its tries are used up
    )


def can_receive(user: User) -> bool:
    """May this person be given imported records? They must work on leads (leads.view) and see My batches: anyone else
    would hold a batch they can't open."""
    return visible(user, "batches") and "leads.view" in effective_permissions(user)


def _phone(phone: str | None) -> tuple[str, bool]:
    """(its digits in one form, is it written without a country code). No "(0)" (only when written so: +380 keeps
    its 0), no "00" in front, no trunk 0 of a local number (098765 43210). "" when too short to compare."""
    d = re.sub(r"\D", "", (phone or "").replace("(0)", ""))
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]  # a local number with its trunk 0
    return (d if len(d) >= 6 else ""), len(d) == 10


def _same_phone(a: str, a_country: str, b: str, b_country: str) -> bool:
    """The same number: the same digits; or one is written without a country code and the last 10 digits are the
    same. "+91 98765 43210" and "+1 98765 43210" (both with a code) stay two people. (Country names are free text,
    "IN" / "India", so they are not compared: two different numbers sharing their last 10 digits is very rare.)"""
    (da, la), (db_, lb) = _phone(a), _phone(b)
    if not da or not db_:
        return False
    return da == db_ or bool((la or lb) and da[-10:] == db_[-10:])


async def _batch_over(db: AsyncSession, batch: Batch, actor: User | None, why: str) -> None:
    """The batch is finished (or taken back): its ticket closes too. Call after setting batch.status."""
    if batch.ticket_id and batch.status != "open":
        await ticket_work_service.close_work(db, actor, batch.ticket_id, why)
