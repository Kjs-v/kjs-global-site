"""Documents of a leave request (a medical note). Only the employee, whoever decides (the manager step, HR) may open
them. They are added and removed here, never through /files: a delete request there would ring everyone with
files.approve, and a file's own name ("cancer-report.pdf") would be in the bells and the activity log."""

from contextvars import ContextVar
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.file import StoredFile
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.user import User
from app.services import audit_service, file_service
from app.services.leave.changes import own
from app.services.leave.common import is_hr, manager_of

OWNER = "leave"
_adding: ContextVar[bool] = ContextVar("leave_document", default=False)  # True only inside add()


async def _may(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    if action != "read":
        return _adding.get()  # add() checked it; /files itself can't upload or ask for a delete
    if not owner_id.isascii() or not owner_id.isdigit() or len(owner_id) > 9:
        return False
    req = await db.get(LeaveRequest, int(owner_id))
    if req is None:
        return False
    if req.user_id == user.id or is_hr(user):
        return True
    if req.status == "pending" and req.stage == "manager":
        boss = await manager_of(db, req)
        if boss is not None and boss.id == user.id:
            return True
    decided = select(LeaveApproval.id).where(
        LeaveApproval.request_id == req.id,
        LeaveApproval.step == "manager",
        LeaveApproval.decision.in_(("approved", "rejected")),
        LeaveApproval.by_id == user.id,
    )
    return await db.scalar(decided) is not None


file_service.register_owner(OWNER, _may, types={"pdf", "jpg", "jpeg", "png", "webp"}, shrink=True)


async def add(db: AsyncSession, user: User, leave_id: int, file: UploadFile) -> dict:
    req = await own(db, user, leave_id)
    if req.status not in ("pending", "approved"):
        raise AppError(409, "already_decided", f"This leave request was already {req.status}.")
    q = select(func.count(StoredFile.id)).where(
        StoredFile.owner_type == OWNER, StoredFile.owner_id == str(req.id), StoredFile.deleted_at.is_(None)
    )
    n = await db.scalar(q)
    most = cfg().leave.max_documents
    if n >= most:
        raise AppError(422, "too_many", f"At most {most} documents per leave request.", {"max": most})
    ext = (file.filename or "").rsplit(".", 1)
    file.filename = f"Document {n + 1}.{ext[1].lower()}" if len(ext) == 2 else f"Document {n + 1}"
    token = _adding.set(True)
    try:
        return await file_service.upload(db, user, file, OWNER, str(req.id))
    finally:
        _adding.reset(token)


async def remove(db: AsyncSession, user: User, leave_id: int, file_id: int) -> None:
    """My own, while the request still waits. The stored copy goes with the next purge_deleted_files."""
    req = await own(db, user, leave_id)
    if req.status != "pending":
        raise AppError(409, "already_decided", "Documents of a decided request stay with it.")
    f = await db.get(StoredFile, file_id, with_for_update=True, populate_existing=True)
    if f is None or f.deleted_at or f.owner_type != OWNER or f.owner_id != str(req.id):
        raise AppError(404, "not_found", "File not found.")
    f.deleted_at, f.delete_status, f.delete_requested_by = datetime.now(timezone.utc), "approved", user.id
    audit_service.record(
        db,
        actor=user,
        action="leave.document_removed",
        entity_type="leave_request",
        entity_id=req.id,
        after={"file": f.id},
    )
    await db.commit()
