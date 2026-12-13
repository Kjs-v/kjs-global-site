"""The leads page: the list, the country filter values, who leads can be given to."""

from datetime import datetime, timezone

from sqlalchemy import (
    func,
    select,
    true,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.batch import BuyerRecord
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.user import User
from app.services.leads_hub.filters import _check, _mine, _people_union, sees_all


async def listing(db: AsyncSession, user: User, f: dict, offset: int = 0) -> dict:
    _check(f)
    u = _people_union(user, f)
    if u is None:
        return {"rows": [], "total": 0}
    total = await db.scalar(select(func.count()).select_from(u))
    newest = f.get("order", "new") != "old"
    q = (
        select(u, User.name.label("person"))
        .outerjoin(User, User.id == u.c.person_id)
        .order_by(u.c.created_at.desc() if newest else u.c.created_at.asc(), u.c.kind, u.c.id)
        .offset(offset)
        .limit(cfg().leads.hub_page_size)
    )
    return {"rows": [_row(r) for r in (await db.execute(q)).mappings().all()], "total": total}


def _row(r) -> dict:
    return {
        # A buyer's row gives all their open enquiries (person:<id>); `id` is their newest enquiry (opens the lead)
        "key": f"person:{r['pid']}" if r["kind"] == "lead" else f"record:{r['id']}",
        "enquiries": r["n"],
        "source": r["source"],
        **{
            k: r[k]
            for k in ("kind", "id", "name", "company", "email", "phone", "country", "category", "status")
        },
        "result": r["result"],
        "person_id": r["person_id"],
        "person": r["person"],
        "created_at": r["created_at"],
    }


async def countries(db: AsyncSession, user: User) -> list[str]:
    """The country values as typed (free text: "UAE" and "United Arab Emirates" are two), for the filter."""
    mine = _mine(user)
    cols = [select(func.trim(Lead.country).label("c")).where(mine if mine is not None else true())]
    if visible(user, "batches") and sees_all(user):  # staff never see the imported records
        cols.append(select(func.trim(BuyerRecord.country).label("c")))
    u = union_all(*cols).subquery()
    rows = await db.scalars(select(u.c.c).where(u.c.c != "").group_by(u.c.c).order_by(u.c.c).limit(500))
    return list(rows)


async def people(db: AsyncSession) -> list[dict]:
    """Who leads can be given to: active, can work on leads; whether they can also take imported records (My
    batches) and whether they are on leave today (the page greys them out; assign() refuses them anyway)."""
    today = local_day(datetime.now(timezone.utc))
    away = set(
        await db.scalars(
            select(LeaveRequest.user_id).where(
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= today,
                LeaveRequest.end_date >= today,
            )
        )
    )
    users = (await db.scalars(select(User).where(User.status == "active").order_by(User.name))).all()
    return [
        {"id": u.id, "name": u.name, "records": visible(u, "batches"), "on_leave": u.id in away}
        for u in users
        if "leads.view" in effective_permissions(u)
    ]
