"""The one list's queries: enquiries (one row per buyer) and imported records, with the page's filters."""

from datetime import timedelta

from sqlalchemy import (
    Integer,
    String,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    not_,
    null,
    or_,
    select,
    true,
    union_all,
)
from sqlalchemy.orm import aliased

from app.core.clock import to_utc
from app.core.errors import AppError
from app.core.modules import require_visible, visible
from app.core.permissions import effective_permissions
from app.models.batch import Batch, BuyerRecord
from app.models.catalog import Category
from app.models.lead import Lead
from app.models.user import User
from app.services.assign._common import _giveable
from app.services.leads_hub._common import AGENT, AGENT_SEE, KINDS, PERSON, SOURCES, STATES


# ---------- The one list ----------
def sees_all(user: User) -> bool:
    perms = effective_permissions(user)
    return "leads.assign" in perms or "leads.view_all" in perms


def sees_agent(user: User) -> bool:
    """May this person know which records the lead agent sent (records.lead_agent, and its area is shown to them)?"""
    return visible(user, AGENT) and AGENT_SEE in effective_permissions(user)


def _require_agent(user: User) -> None:
    """The "Lead agent" filter: 404 while its area is hidden from this person, 403 without the permission."""
    require_visible(user, AGENT)
    if not sees_agent(user):
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": AGENT_SEE})


def _mine(user: User):
    """The enquiries this person may see (None = all): like the other lead lists, their own + unassigned ones."""
    if sees_all(user):
        return None
    return or_(Lead.assigned_to == user.id, Lead.assigned_to.is_(None))


def _like(v: str) -> str:
    return "%" + v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _same_text(col, v: str):
    return func.lower(func.trim(col)) == v.strip().lower()


def _lead_free() -> tuple:
    """An enquiry that may be given: nobody has it, still open, no outcome. One place for the list's
    "unassigned" and for assign(), so the two never disagree."""
    return (Lead.assigned_to.is_(None), Lead.status != "closed", Lead.outcome == "")


def _leads_q(f: dict):
    q = select(
        literal("lead", String).label("kind"),
        Lead.id.label("id"),
        Lead.name.label("name"),
        Lead.company.label("company"),
        Lead.email.label("email"),
        Lead.phone.label("phone"),
        Lead.country.label("country"),
        func.coalesce(Category.slug, "").label("category"),
        Lead.status.label("status"),
        Lead.outcome.label("result"),
        Lead.assigned_to.label("person_id"),
        Lead.created_at.label("created_at"),
    ).outerjoin(Category, Category.id == Lead.category_id)
    open_ = Lead.status != "closed"
    if f.get("state") == "unassigned":
        q = q.where(*_lead_free())
    elif f.get("state") == "assigned":
        q = q.where(Lead.assigned_to.is_not(None), open_)
    elif f.get("state") == "closed":
        q = q.where(Lead.status == "closed")
    if f.get("result") is not None:
        q = q.where(Lead.outcome == f["result"])
    if f.get("category"):
        q = q.where(Category.slug == f["category"])
    if f.get("country"):
        q = q.where(_same_text(Lead.country, f["country"]))
    if f.get("person"):
        q = q.where(Lead.assigned_to == f["person"])
    if f.get("q"):
        like = _like(f["q"].strip())
        q = q.where(
            or_(*(c.ilike(like, escape="\\") for c in (Lead.name, Lead.company, Lead.email, Lead.phone)))
        )
    if f.get("ids") is not None:
        q = q.where(Lead.id.in_(f["ids"]))
    q = _source(q, f)
    return _dates(q, Lead.created_at, f)


def _source(q, f: dict):
    if f.get("source") == "website":
        return q.where(Lead.source.not_in(("koko", "internal")))
    if f.get("source") in ("koko", "internal"):
        return q.where(Lead.source == f["source"])
    return q


def _no_matching_lead():
    """An imported record whose phone (6+ digits) or email is also on an enquiry: the enquiry is the buyer, so the
    record is not listed again."""
    rd = func.regexp_replace(BuyerRecord.phone, "[^0-9]", "", "g")
    ld = func.regexp_replace(Lead.phone, "[^0-9]", "", "g")
    same = or_(
        and_(func.length(rd) >= 6, ld == rd),
        and_(BuyerRecord.email != "", func.lower(Lead.email) == func.lower(BuyerRecord.email)),
    )
    return not_(exists(select(Lead.id).where(same)))


_ACTIVE = (
    select(User.id).where(User.status == "active").scalar_subquery()
)  # holders who can still work a buyer


def _people_q(f: dict, user: User):
    """One row per buyer (person). A buyer is listed when any of their enquiries matches the filters (state aside);
    the state is the buyer's: with someone (an open enquiry is held), closed (nothing open), else unassigned (and
    givable when one is free). The row shows the newest enquiry; `n` = how many enquiries the buyer sent."""
    mine = _mine(user)
    matching = _leads_q({**f, "state": None, "person": None}).with_only_columns(PERSON).distinct()
    if mine is not None:
        matching = matching.where(mine)
    if f.get("person"):
        matching = matching.where(Lead.assigned_to == f["person"])
    open_ = Lead.status != "closed"
    agg = (
        select(
            PERSON.label("pid"),
            # What the row shows (count, date) only from enquiries this person may see; the state from all of them
            (func.count().filter(mine) if mine is not None else func.count()).label("n"),
            func.count().filter(open_).label("open_n"),
            func.count().filter(and_(Lead.assigned_to.in_(_ACTIVE), open_)).label("held_n"),
            func.count().filter(and_(*_lead_free())).label("free_n"),
            (func.max(Lead.created_at).filter(mine) if mine is not None else func.max(Lead.created_at)).label(
                "last_at"
            ),
        )
        .group_by(
            PERSON
        )  # every enquiry of the buyer: staff see the buyer's real state (with Priya), never "unassigned"
        .subquery()
    )
    if f.get("state") == "unassigned":
        state = and_(agg.c.held_n == 0, agg.c.free_n > 0)
    elif f.get("state") == "assigned":
        state = agg.c.held_n > 0
    elif f.get("state") == "closed":
        state = agg.c.open_n == 0
    else:
        state = true()
    newest = (
        select(Lead.id).where(PERSON == agg.c.pid).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(1)
    )
    if mine is not None:
        newest = newest.where(mine)
    # Who has the buyer: the newest open enquiry with someone, else (all closed) the newest one that had someone
    holder = (
        select(Lead.assigned_to)
        .where(PERSON == agg.c.pid, Lead.assigned_to.is_not(None))
        .order_by((Lead.status == "closed").asc(), Lead.created_at.desc(), Lead.id.desc())
        .limit(1)
    )
    head = aliased(Lead)
    return (
        select(
            literal("lead", String).label("kind"),
            head.id.label("id"),
            head.display_name.label("name"),  # the page only: the download keeps the name as typed
            head.company.label("company"),
            head.email.label("email"),
            head.phone.label("phone"),
            head.country.label("country"),
            func.coalesce(Category.slug, "").label("category"),
            case((agg.c.open_n == 0, "closed"), (head.status == "closed", "new"), else_=head.status).label(
                "status"
            ),
            head.outcome.label("result"),
            holder.scalar_subquery().label("person_id"),
            agg.c.last_at.label("created_at"),
            agg.c.pid.label("pid"),
            agg.c.n.label("n"),
            head.source.label("source"),
        )
        .select_from(agg)
        .join(head, head.id == newest.scalar_subquery())
        .outerjoin(Category, Category.id == head.category_id)
        .where(agg.c.pid.in_(matching), state)
    )


def _records_q(f: dict):
    q = select(
        literal("record", String).label("kind"),
        BuyerRecord.id.label("id"),
        func.coalesce(func.nullif(func.trim(BuyerRecord.contact_name), ""), BuyerRecord.company).label(
            "name"
        ),
        BuyerRecord.company.label("company"),
        BuyerRecord.email.label("email"),
        BuyerRecord.phone.label("phone"),
        BuyerRecord.country.label("country"),
        BuyerRecord.category.label("category"),
        BuyerRecord.status.label("status"),
        BuyerRecord.result.label("result"),
        Batch.user_id.label("person_id"),
        BuyerRecord.created_at.label("created_at"),
    ).outerjoin(Batch, Batch.id == BuyerRecord.batch_id)
    if f.get("state") == "unassigned":
        q = q.where(*_giveable())
    elif f.get("state") == "assigned":
        q = q.where(BuyerRecord.status.in_(("assigned", "call_back")))
    elif f.get("state") == "closed":
        q = q.where(BuyerRecord.status.in_(("done", "skipped")))
    if f.get("result") is not None:
        q = q.where(BuyerRecord.result == f["result"])
    if f.get("category"):
        q = q.where(BuyerRecord.category == f["category"])
    if f.get("country"):
        q = q.where(_same_text(BuyerRecord.country, f["country"]))
    if f.get("person"):
        q = q.where(Batch.user_id == f["person"])
    if f.get("q"):
        like = _like(f["q"].strip())
        cols = (BuyerRecord.contact_name, BuyerRecord.company, BuyerRecord.email, BuyerRecord.phone)
        q = q.where(or_(*(c.ilike(like, escape="\\") for c in cols)))
    if f.get("ids") is not None:
        q = q.where(BuyerRecord.id.in_(f["ids"]))
    if f.get("source") == AGENT:
        q = q.where(BuyerRecord.source == AGENT)
    return _dates(q, BuyerRecord.created_at, f)


def _dates(q, col, f: dict):
    if f.get("date_from"):
        q = q.where(col >= to_utc(f["date_from"], "00:00"))
    if f.get("date_to"):
        q = q.where(col < to_utc(f["date_to"] + timedelta(days=1), "00:00"))
    return q


def _check(f: dict) -> None:
    if f.get("source") and f["source"] not in SOURCES:
        raise AppError(422, "bad_filter", "Pick a source from the list.", {"field": "source"})
    if f.get("state") and f["state"] not in STATES:
        raise AppError(422, "bad_filter", "Pick a state from the list.", {"field": "state"})
    if f.get("kind") and f["kind"] not in KINDS:
        raise AppError(422, "bad_filter", "Pick lead or record.", {"field": "kind"})


def _union(user: User, f: dict):
    """Both kinds as one query (records only for someone who may see Auto-assign: its module can be off)."""
    parts = []
    if f.get("source") == AGENT:
        _require_agent(user)
    if f.get("kind") in (None, "", "lead") and f.get("source") != AGENT:
        parts.append(_leads_q(f))
    if (
        f.get("kind") in (None, "", "record")
        and visible(user, "batches")
        and f.get("source") in (None, "", AGENT)
    ):
        parts.append(_records_q(f))
    if not parts:
        return None
    return (union_all(*parts) if len(parts) > 1 else parts[0]).subquery()


def _people_union(user: User, f: dict):
    """The page's list: one row per buyer, then the imported records (one row each), as one query."""
    parts = []
    if f.get("source") == AGENT:
        _require_agent(user)
    if f.get("kind") in (None, "", "lead") and f.get("source") != AGENT:
        parts.append(_people_q(f, user))
    if (
        f.get("kind") in (None, "", "record")
        and visible(user, "batches")
        and f.get("source") in (None, "", AGENT)
        and sees_all(user)
    ):
        parts.append(
            _records_q(f)
            .where(_no_matching_lead())
            .add_columns(  # the download keeps every record
                cast(null(), Integer).label("pid"),
                literal(1, Integer).label("n"),
                # "" for an imported record, "lead_agent" for one the lead platform sent (the page tags it;
                # only for people who may know: sees_agent)
                (
                    case((BuyerRecord.source == AGENT, AGENT), else_="")
                    if sees_agent(user)
                    else literal("", String)
                ).label("source"),
            )
        )
    if not parts:
        return None
    return (union_all(*parts) if len(parts) > 1 else parts[0]).subquery()
