"""Tickets (Leads & Task > Tasks & Track). Everyone logged in sees and works on tickets; the super admin
(tickets.manage) changes the settings and deletes tickets. The whole router is the "tickets" area (modules.ini)."""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, Strict, StrictBool, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.models.user import User
from app.services import (
    file_service,
    ticket_comment_service,
    ticket_link_service,
    ticket_service,
    ticket_settings_service,
)
from app.services.ticket_service import SORTS, words

router = APIRouter()
INT4 = 2**31 - 1  # ids are database "integer": a bigger number is a 422, never a 500
TicketId = Annotated[int, Path(ge=1, le=INT4)]
UserId = Annotated[int, Field(ge=0, le=INT4)]
# An id in a JSON body: a real number only (true is not ticket 1, "5" is not 5)
BodyId = Annotated[int, Strict(), Field(ge=1, le=INT4)]
FIRST_DAY, LAST_DAY = (
    date(1900, 1, 1),
    date(9998, 12, 31),
)  # IST midnight and date_to + 1 day stay real dates  # tickets.id is a database "integer"


@router.get("/settings")
async def get_settings(_: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """The words, lists, SLA hours and tabs every ticket screen uses (made with the starting values the first time)."""
    out = await ticket_settings_service.get_settings(db)
    await db.commit()  # keeps the row made on the first read
    return out


# ---------- Settings: the super admin saves them (tickets.manage) ----------
# The shape only (strict: true is not 1, "5" is not 5, unknown keys refused); the limits from tickets.ini, the
# in-use check and the version are checked in ticket_settings_service.save_settings.

Name = Annotated[str, Field(max_length=200)]
Hours = Annotated[float, Strict(), Field(gt=0, lt=100_000)]  # 5 or 4.5; not true, not "5"


class _Strict(BaseModel):
    model_config = {"extra": "forbid"}


class TypeIn(_Strict):  # every list item has a key; the others add their own fields
    key: Name


class StatusIn(TypeIn):
    done: StrictBool = False
    pause: StrictBool = False


class SeverityIn(TypeIn):
    respond_hours: Hours | None
    resolve_hours: Hours | None
    p1: StrictBool = False


class ProjectIn(TypeIn):
    subs: list[Name] = Field(default=[], max_length=200)


class AutoAssignIn(_Strict):
    enabled: StrictBool
    after_minutes: Annotated[int, Strict(), Field(ge=1, le=10080)]  # up to a week


class ReportIn(_Strict):
    assignee_ids: list[BodyId] = Field(default=[], max_length=50)
    kind: Name
    project: Name
    severity: Name


class SettingsIn(_Strict):
    version: Annotated[int, Strict(), Field(ge=1, le=INT4)]
    prefix: Annotated[str, Field(max_length=40)]
    terms: dict[Name, Name] = Field(max_length=300)
    statuses: list[StatusIn] = Field(max_length=200)
    severities: list[SeverityIn] = Field(max_length=200)
    types: list[TypeIn] = Field(max_length=200)
    projects: list[ProjectIn] = Field(max_length=200)
    hidden_tabs: list[Literal["Comments", "Files", "Links", "Sub-tickets", "Activity"]] = Field(max_length=10)
    auto_assign: AutoAssignIn
    p1_alert_user_ids: list[BodyId] = Field(default=[], max_length=50)
    report: ReportIn


@router.put("/settings")
async def save_settings(
    data: SettingsIn,
    user: User = Depends(require_permission("tickets.manage")),
    db: AsyncSession = Depends(get_db),
):
    body = data.model_dump()
    version = body.pop("version")
    return await ticket_settings_service.save_settings(db, user, body, version)


def _ist_day_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=ZoneInfo(cfg().app.timezone))


@router.get("")
async def list_tickets(
    status: list[str] = Query(default=[]),
    severity: list[str] = Query(default=[]),
    kind: list[str] = Query(default=[]),
    project: list[str] = Query(default=[]),
    assignee: list[UserId] = Query(default=[], description="user ids; 0 = unassigned"),
    date_from: date | None = Query(default=None, ge=FIRST_DAY, le=LAST_DAY),
    date_to: date | None = Query(
        default=None, ge=FIRST_DAY, le=LAST_DAY, description="last day included (IST)"
    ),
    q: str = Query(default="", max_length=200),
    escalated: bool | None = None,
    sort: Literal[SORTS] = "created",  # type: ignore[valid-type]
    desc: bool = True,
    page: int = Query(default=1, ge=1, le=100000),
    size: int = Query(default=25, ge=1, le=500),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    out = await ticket_service.list_tickets(
        db,
        user,
        status=status,
        severity=severity,
        kind=kind,
        project=project,
        assignee=assignee,
        date_from=_ist_day_start(date_from) if date_from else None,
        date_to=_ist_day_start(date_to) + timedelta(days=1) if date_to else None,
        q=q,
        escalated=escalated,
        sort=sort,
        desc=desc,
        page=page,
        size=size,
    )
    await db.commit()
    return out


def title_ok(v: str) -> str:
    need = cfg().tickets.min_title_words
    if words(v) < need:
        raise ValueError(f"Write at least {need} words in the title.")
    return v


def description_ok(v: str) -> str:
    need = cfg().tickets.min_description_words
    if words(v) < need:
        raise ValueError(f"Write at least {need} words in the description.")
    if len(v) > cfg().tickets.body_max:
        raise ValueError(f"Keep the description under {cfg().tickets.body_max} characters.")
    return v


class TicketIn(BaseModel):
    title: str = Field(max_length=200)
    description: str = Field(max_length=20000)
    severity: str = Field(max_length=60)
    kind: str = Field(max_length=60)
    project: str = Field(max_length=60)
    sub_project: str | None = Field(default=None, max_length=60)
    assignee_ids: list[BodyId] = Field(default=[], max_length=50)
    parent_id: BodyId | None = None  # raise it as a sub-ticket of this ticket

    @field_validator("title", "description", "severity", "kind", "project", "sub_project", mode="before")
    @classmethod
    def no_nul(cls, v):
        return v.replace("\x00", "") if isinstance(v, str) else v  # Postgres text has no NUL

    @field_validator("title")
    @classmethod
    def title_words(cls, v: str) -> str:
        return title_ok(v)

    @field_validator("description")
    @classmethod
    def description_words(cls, v: str) -> str:
        return description_ok(v)


@router.post("", status_code=201)
async def create_ticket(
    data: TicketIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await ticket_service.create_ticket(
        db,
        user,
        title=data.title,
        description=data.description,
        severity=data.severity,
        kind=data.kind,
        project=data.project,
        sub_project=data.sub_project,
        assignee_ids=data.assignee_ids,
        parent_id=data.parent_id,
    )


class ReasonIn(BaseModel):
    reason: str = Field(max_length=5000)


@router.get("/{ticket_id}")
async def get_ticket(
    ticket_id: TicketId, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_service.one(db, ticket_id)
    out["can_decide_files"] = await file_service.can_decide(db, user, "ticket", str(ticket_id))
    out["comment_count"] = await ticket_comment_service.count(db, ticket_id)  # the Comments tab badge
    await db.commit()
    return out


@router.post("/{ticket_id}/take")
async def take(
    ticket_id: TicketId,
    data: ReasonIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Assign the ticket to me too (anyone may). Asks why, like every change."""
    return await ticket_service.take(db, user, ticket_id, data.reason)


class TicketChange(BaseModel):
    """Only the fields sent change. sub_project: null clears it."""

    reason: str = Field(max_length=5000)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    status: str | None = Field(default=None, max_length=60)
    severity: str | None = Field(default=None, max_length=60)
    kind: str | None = Field(default=None, max_length=60)
    project: str | None = Field(default=None, max_length=60)
    sub_project: str | None = Field(default=None, max_length=60)
    escalated: bool | None = None
    add_assignees: list[BodyId] = Field(default=[], max_length=50)
    remove_assignees: list[BodyId] = Field(default=[], max_length=50)

    @field_validator(
        "title", "description", "status", "severity", "kind", "project", "sub_project", mode="before"
    )
    @classmethod
    def no_nul(cls, v):
        return v.replace("\x00", "") if isinstance(v, str) else v  # Postgres text has no NUL

    @field_validator("title")
    @classmethod
    def title_words(cls, v: str | None) -> str | None:
        return title_ok(v) if v is not None else v

    @field_validator("description")
    @classmethod
    def description_words(cls, v: str | None) -> str | None:
        return description_ok(v) if v is not None else v


@router.patch("/{ticket_id}")
async def update_ticket(
    ticket_id: TicketId,
    data: TicketChange,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Anyone may change a ticket; every change needs a reason (Activity). Reopening: the raiser or an admin."""
    sent = data.model_dump(exclude_unset=True, exclude={"reason", "add_assignees", "remove_assignees"})
    # null means "leave it" for every field but sub_project (null clears it) and the text fields can't be null
    changes = {k: v for k, v in sent.items() if v is not None or k == "sub_project"}
    return await ticket_service.update_ticket(
        db,
        user,
        ticket_id,
        reason=data.reason,
        changes=changes,
        add=data.add_assignees,
        remove=data.remove_assignees,
    )


@router.get("/{ticket_id}/events")
async def ticket_events(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_service.events(db, ticket_id)
    await db.commit()
    return out


@router.delete("/{ticket_id}", status_code=204)
async def delete_ticket(
    ticket_id: TicketId,
    data: ReasonIn,
    user: User = Depends(require_permission("tickets.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Only the super admin deletes; the ticket stays in the database (deleted_at) for the audit trail."""
    await ticket_service.delete_ticket(db, user, ticket_id, data.reason)


# ---------- Comments (no reason asked) ----------


class CommentIn(BaseModel):
    body: str = Field(max_length=20000)
    mention_ids: list[BodyId] = Field(default=[], max_length=50)


class CommentEdit(BaseModel):
    body: str = Field(max_length=20000)


CommentId = Annotated[int, Path(ge=1, le=INT4)]


@router.get("/{ticket_id}/comments")
async def list_comments(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_comment_service.list_comments(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/comments", status_code=201)
async def add_comment(
    ticket_id: TicketId,
    data: CommentIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_comment_service.add_comment(db, user, ticket_id, data.body, data.mention_ids)


@router.patch("/{ticket_id}/comments/{comment_id}")
async def edit_comment(
    ticket_id: TicketId,
    comment_id: CommentId,
    data: CommentEdit,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_comment_service.edit_comment(db, user, ticket_id, comment_id, data.body)


@router.delete("/{ticket_id}/comments/{comment_id}", status_code=204)
async def remove_comment(
    ticket_id: TicketId,
    comment_id: CommentId,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await ticket_comment_service.remove_comment(db, user, ticket_id, comment_id)


# ---------- Links, link chat, sub-tickets (no reason asked) ----------


class LinkIn(BaseModel):
    ticket: str = Field(max_length=40, description="the other ticket's number, with or without the prefix")
    kind: Literal["blocks", "blocked_by", "relates"]


class MessageIn(BaseModel):
    body: str = Field(max_length=20000)


@router.get("/{ticket_id}/links")
async def list_links(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.links(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/links", status_code=201)
async def add_link(
    ticket_id: TicketId, data: LinkIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await ticket_link_service.add_link(db, user, ticket_id, data.ticket, data.kind)


@router.delete("/{ticket_id}/links/{other_id}")
async def remove_link(
    ticket_id: TicketId,
    other_id: TicketId,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_link_service.remove_link(db, user, ticket_id, other_id)


@router.get("/{ticket_id}/link-messages")
async def link_messages(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.messages(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/link-messages", status_code=201)
async def add_link_message(
    ticket_id: TicketId,
    data: MessageIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_link_service.add_message(db, user, ticket_id, data.body)


@router.get("/{ticket_id}/children")
async def sub_tickets(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.children(db, ticket_id)
    await db.commit()
    return out
