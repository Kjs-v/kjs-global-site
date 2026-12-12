"""Portal routes for any logged-in staff member. Each route names the permission it needs."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.core.outcomes import OUTCOMES
from app.core.rate_limit import lead_file_limiter
from app.models.user import User
from app.schemas.lead import MAX_EXTRA, Contact, ExtraName, InternalLeadFormIn, InternalLeadIn, LeadOut
from app.services import lead_reader, lead_service, notification_service, updates_service

router = APIRouter()


@router.get("/outcomes")
async def outcomes(_: User = Depends(current_user)):
    """The one outcome list (plan C) for leads and imported records: the screens read it from here."""
    return OUTCOMES


class LeadStatusIn(BaseModel):
    status: Literal["new", "contacted", "closed"]
    outcome: str = Field(default="", max_length=40)


class NoteIn(BaseModel):
    kind: Literal["note", "call", "email"] = "note"
    text: str = Field(min_length=1, max_length=2000)


class AssignIn(BaseModel):
    user_id: int


class LeadTaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    notes: str = Field(default="", max_length=4000)
    due_at: AwareDatetime | None = None  # with a time zone ("...Z")


@router.get("/leads", response_model=list[LeadOut])
async def my_leads(
    status: str | None = None,
    source: str | None = Query(None, max_length=30),  # e.g. "koko", "internal"
    offset: int = Query(0, ge=0),  # next page: offset = leads already shown (page size: config/leads.ini)
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    return await lead_service.list_for(
        db, user, status, source=source, limit=cfg().leads.employee_page_size, offset=offset
    )


@router.post("/leads", response_model=LeadOut, status_code=201)
async def add_internal_lead(
    data: InternalLeadFormIn,
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    """Internal lead: typed in by staff (a call, a fair, a walk-in)."""
    return await lead_service.create_internal(db, user, data)


async def _read_upload(file: UploadFile) -> bytes:
    """The file, checked against ONE size limit (leads.ini file_max_mb, read once for this request)."""
    limit = lead_reader.max_bytes()
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "too_big", f"Max {limit // (1024 * 1024)} MB for a file to read.")
    return data


@router.post("/leads/read-file")
async def read_lead_file(
    file: UploadFile = File(...),
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    """Read an Excel / CSV file to fill the New internal lead form. Nothing is saved."""
    lead_file_limiter.check(f"user:{user.id}", "Too many files read in an hour. Please try again later.")
    data = await _read_upload(file)
    return await lead_service.read_lead_file(db, file.filename or "", data)


class ImportIn(BaseModel):
    leads: list[InternalLeadIn] = Field(
        min_length=1
    )  # at most leads.ini import_max_rows (checked first, below)
    extra_rejected: list[ExtraName] = Field(default_factory=list, max_length=MAX_EXTRA)  # for the audit log

    @field_validator("leads", mode="before")  # before each row is parsed: a huge list is refused at once
    @classmethod
    def not_too_many(cls, v):
        limit = cfg().leads.import_max_rows
        if isinstance(v, list) and len(v) > limit:
            raise ValueError(f"At most {limit} leads in one import.")
        return v


@router.post("/leads/import/preview")
async def import_preview(
    file: UploadFile = File(...),
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk import, step 1: read every row of an Excel / CSV file and check it. Nothing is saved."""
    lead_file_limiter.check(f"user:{user.id}", "Too many files read in an hour. Please try again later.")
    data = await _read_upload(file)
    return await lead_service.import_preview(db, user, file.filename or "", data)


@router.post("/leads/import", status_code=201)
async def import_leads(
    data: ImportIn, user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    """Bulk import, step 2: the rows the person kept become internal leads (all or none)."""
    return await lead_service.import_leads(db, user, data.leads, data.extra_rejected)


@router.get("/leads/same-person")
async def same_person(
    phone: str = Query("", max_length=40),
    email: str = Query("", max_length=255),
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    """Before saving a lead: how many leads this person already has (that I can see), and the newest one."""
    return await lead_service.same_person(db, user, phone, email)


@router.get("/contacts", response_model=list[Contact])
async def contacts(
    user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    """One row per person who sent enquiries. leads.view_all sees everyone, others their own + unassigned."""
    return await lead_service.contacts(db, user)


@router.get("/contacts/{lead_id}")
async def contact(
    lead_id: int, user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    """One lead, plus the same person's other enquiries."""
    return await lead_service.contact_detail(db, user, lead_id)


@router.get("/leads/{lead_id}/tasks")
async def lead_tasks(
    lead_id: int, user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    return await lead_service.lead_tasks(db, user, lead_id)


@router.post("/leads/{lead_id}/tasks", status_code=201)
async def add_lead_task(
    lead_id: int,
    data: LeadTaskIn,
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    return await lead_service.add_lead_task(db, user, lead_id, data.title, data.notes, data.due_at)


@router.patch("/leads/{lead_id}", status_code=204)
async def update_lead(
    lead_id: int,
    data: LeadStatusIn,
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    await lead_service.set_status(db, user, lead_id, data.status, data.outcome)


@router.get("/leads/{lead_id}/notes")
async def lead_notes(
    lead_id: int, user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    return await lead_service.list_notes(db, user, lead_id)


@router.post("/leads/{lead_id}/notes", status_code=204)
async def add_lead_note(
    lead_id: int,
    data: NoteIn,
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    await lead_service.add_note(db, user, lead_id, data.kind, data.text)


@router.post("/leads/{lead_id}/handover", status_code=204)
async def hand_over(
    lead_id: int,
    data: AssignIn,
    user: User = Depends(require_permission("leads.view")),
    db: AsyncSession = Depends(get_db),
):
    await lead_service.assign(db, user, lead_id, data.user_id)


@router.get("/colleagues")
async def colleagues(_: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Active staff, for 'hand over to…' pickers."""
    rows = await db.execute(select(User.id, User.name).where(User.status == "active").order_by(User.name))
    return [{"id": i, "name": n} for i, n in rows.all()]


# ---------- Notifications (the bell) ----------
@router.get("/notifications")
async def my_notifications(
    unread: bool = False,
    team: bool = False,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """unread=1: only the ones not opened yet (the bell); an opened notification drops out of the list.
    team=1: an admin's copies of employees' notifications (Team activity) instead of their own."""
    return await notification_service.list_mine(db, user, unread_only=unread, team=team)


@router.get("/updates")
async def updates(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Counters for the portal's 30-second check (updates_service). Tiny, so it's the only thing polled."""
    return await updates_service.counters(db, user)


class ReadIn(BaseModel):
    ids: list[int] = Field(default_factory=list)  # empty = mark all read...
    team: bool = False  # ...of Team activity (else of my own)
    up_to: int | None = Field(
        default=None, ge=1, le=2_147_483_647
    )  # ...up to this one: what came meanwhile stays unread


@router.post("/notifications/read", status_code=204)
async def read_notifications(
    data: ReadIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    await notification_service.mark_read(db, user, data.ids, data.team, data.up_to)
