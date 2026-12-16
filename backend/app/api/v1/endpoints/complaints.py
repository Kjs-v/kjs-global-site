"""Complaints ("Report a problem"): any logged-in staff member files one; admins (staff.approve) list them.
The screenshot is uploaded after filing, through /files with owner_type "complaint"."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.core.modules import visible
from app.models.user import User
from app.services import complaint_service, ticket_work_service
from app.services.complaint_service import words

router = APIRouter()


class ComplaintIn(BaseModel):
    kind: Literal["bug", "issue", "suggestion"]
    title: str = Field(max_length=200)
    description: str = Field(max_length=5000)
    # The page it was filed from, sent by the portal: a path like /employee/internal-leads, never a full link.
    # A second "/" right after the first is refused too: "//site.com/x" means another website.
    page_path: str = Field(max_length=300, pattern=r"^/([^/\s]\S*)?$")

    @field_validator("title", "description", mode="before")
    @classmethod
    def no_nul(cls, v):
        """Postgres can't store NUL: dropped before the word rules (it was a 500)."""
        return v.replace("\x00", "") if isinstance(v, str) else v

    @field_validator("title")
    @classmethod
    def title_words(cls, v: str) -> str:
        need = cfg().complaints.min_title_words
        if words(v) < need:
            raise ValueError(f"Write at least {need} words in the title.")
        return v

    @field_validator("description")
    @classmethod
    def description_words(cls, v: str) -> str:
        need = cfg().complaints.min_description_words
        if words(v) < need:
            raise ValueError(f"Write at least {need} words in the description.")
        return v


KIND_WORDS = {"bug": "Bug", "issue": "Issue", "suggestion": "Suggestion"}


@router.post("", status_code=201)
async def file_complaint(
    data: ComplaintIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    """With tickets on for this person, Report a problem raises a ticket: the type, project, severity and people the
    super admin set (Settings > Ticket settings > Report a problem). The screenshot is then a ticket file.
    With tickets off it is saved as a complaint, as before."""
    if visible(user, "tickets"):
        try:
            t = await ticket_work_service.raise_report(
                db,
                user,
                title=data.title,
                description=f"{data.description.strip()}\n\n({KIND_WORDS[data.kind]}, sent with Report a problem"
                f" from {data.page_path})",
                page_path=data.page_path,
            )
        except AppError:
            # The ticket settings can't make a ticket now (an empty list, no statuses): the report is still saved,
            # as a complaint, and never lost
            await db.rollback()
            await db.refresh(user)  # the rollback expired it
            return await complaint_service.file_complaint(
                db, user, data.kind, data.title, data.description, data.page_path
            )
        return {"id": t["id"], "ticket": True, "label": t["label"]}
    return await complaint_service.file_complaint(
        db, user, data.kind, data.title, data.description, data.page_path
    )


@router.get("")
async def list_complaints(
    _: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    return await complaint_service.list_complaints(db)
