"""Admin: the auto-assign overview and a person's categories."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.attendance import Attendance
from app.models.batch import Batch, BuyerRecord, RecordList
from app.models.catalog import Category
from app.models.user import User
from app.services import audit_service
from app.services.assign._common import WORKED, _giveable, can_receive
from app.services.assign.pool import in_assign_hours


# ---------- Admin overview ----------
async def overview(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    today = local_day(now)
    staff = (await db.scalars(select(User).where(User.status == "active").order_by(User.name))).all()
    checked_in = set(
        (
            await db.scalars(
                select(Attendance.user_id).where(
                    Attendance.day == today,
                    Attendance.check_in_at.is_not(None),
                    Attendance.check_out_at.is_(None),
                )
            )
        ).all()
    )
    today_counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count()).where(Batch.day == today).group_by(Batch.user_id)
            )
        ).all()
    )
    open_batches = {
        b.user_id: b for b in (await db.scalars(select(Batch).where(Batch.status == "open"))).all()
    }
    progress = dict(
        (
            await db.execute(
                select(BuyerRecord.batch_id, func.count())
                .where(
                    BuyerRecord.status.in_(WORKED),
                    BuyerRecord.batch_id.in_([b.id for b in open_batches.values()]),
                )
                .group_by(BuyerRecord.batch_id)
            )
        ).all()
    )
    free = dict(
        (
            await db.execute(
                select(BuyerRecord.category, func.count()).where(*_giveable()).group_by(BuyerRecord.category)
            )
        ).all()
    )
    lists = (await db.scalars(select(RecordList).order_by(RecordList.id.desc()).limit(10))).all()
    c = cfg().assign
    return {
        "settings": c.model_dump(),
        "in_hours": in_assign_hours(now),
        "unassigned": free,
        "staff": [
            {
                "user_id": u.id,
                "name": u.name,
                "categories": u.categories,
                "can_receive": can_receive(
                    u
                ),  # False: auto-assign skips them (no leads.view, or batches hidden)
                "is_available": u.is_available,
                "checked_in": u.id in checked_in,
                "batches_today": today_counts.get(u.id, 0),
                "open_batch": (
                    {
                        "size": open_batches[u.id].size,
                        "done": progress.get(open_batches[u.id].id, 0) + open_batches[u.id].no_replies,
                    }
                    if u.id in open_batches
                    else None
                ),
            }
            for u in staff
        ],
        "lists": [{"id": x.id, "name": x.name, "rows": x.rows, "created_at": x.created_at} for x in lists],
    }


async def set_categories(db: AsyncSession, actor: User, user_id: int, categories: list[str]) -> None:
    valid = set((await db.scalars(select(Category.slug))).all())
    if set(categories) - valid:
        raise AppError(422, "bad_category", "Unknown category.", {"unknown": sorted(set(categories) - valid)})
    u = await get_or_404(db, User, user_id, "User not found.")
    before = list(u.categories or [])
    u.categories = sorted(set(categories))
    audit_service.record(
        db,
        actor=actor,
        action="user.categories",
        entity_type="user",
        entity_id=u.id,
        before={"categories": before},
        after={"categories": u.categories},
    )
    await db.commit()
