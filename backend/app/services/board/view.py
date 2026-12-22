"""Reading boards: the list and one board's detail."""

from datetime import date, datetime, timezone

from sqlalchemy import case, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.models.order_board import BoardPerson, BoardStep, OrderBoard
from app.models.user import User
from app.services import file_service
from app.services.board.access import (
    _heads,
    _member_ids,
    _people_ids,
    _visible_board,
    can_admin,
    can_manage,
)
from app.services.board.planning import _plan_version, board_state, used_pct
from app.services.calendar_service import holiday_set


async def _step_out(
    db: AsyncSession, s: BoardStep, today: date, holidays: set[date], names: dict[int, str]
) -> dict:
    members = await _member_ids(db, s.board_id, s.id)
    heads = await _heads(db, s.id)
    return {
        "id": s.id,
        "position": s.position,
        "name": s.name,
        "percent": s.percent,
        "days": s.days,
        "planned_start": s.planned_start,
        "planned_end": s.planned_end,
        "status": s.status,
        "started_at": s.started_at,
        "done_at": s.done_at,
        "used_pct": used_pct(s, today, holidays),
        "task_templates": s.task_templates,
        "checklist": s.checklist,
        "members": [
            {"id": m, "name": names.get(m, ""), "is_head": m in heads}
            for m in sorted(members, key=lambda m: (m not in heads, names.get(m, "")))
        ],
    }


async def _board_out(
    db: AsyncSession, b: OrderBoard, steps: list[BoardStep], today: date, holidays: set[date]
) -> dict:
    done = sum(1 for s in steps if s.status == "done")
    current = next((s for s in steps if s.status == "active"), None)
    return {
        "code": b.code,
        "name": b.name,
        "client": b.client,
        "priority": b.priority,
        "start": local_day(b.start_at),
        "deadline": local_day(b.deadline_at),
        "split_mode": b.split_mode,
        "status": b.status,
        "final_status": b.final_status,
        "notes": b.notes,
        "state": board_state(b, steps, today, holidays),
        "steps_done": done,
        "steps_total": len(steps),
        "current_step": current.name if current else None,
        "current_used_pct": used_pct(current, today, holidays) if current else None,
    }


async def has_boards(db: AsyncSession, user: User) -> bool:
    """Does My order boards have anything for this person? They manage boards, or are on or own any (finished too)."""
    if can_manage(user):
        return True
    return bool(
        await db.scalar(
            select(
                or_(
                    exists().where(BoardPerson.user_id == user.id),
                    exists().where(OrderBoard.created_by == user.id),
                )
            )
        )
    )


async def list_boards(db: AsyncSession, user: User, include_finished: bool = False) -> list[dict]:
    # Running boards first (nearest deadline first), then finished ones (newest first), at most 300:
    # finished boards pile up over the years.
    q = (
        select(OrderBoard)
        .order_by(
            OrderBoard.status != "active",
            case((OrderBoard.status == "active", OrderBoard.deadline_at)).asc(),
            OrderBoard.deadline_at.desc(),
        )
        .limit(300)
    )
    if not can_manage(user):
        q = q.where(
            OrderBoard.id.in_(select(BoardPerson.board_id).where(BoardPerson.user_id == user.id))
            | (OrderBoard.created_by == user.id)
        )
    if not include_finished:
        q = q.where(OrderBoard.status == "active")
    boards = (await db.scalars(q)).all()
    today = local_day(datetime.now(timezone.utc))
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    out = []
    for b in boards:
        steps = (
            await db.scalars(select(BoardStep).where(BoardStep.board_id == b.id).order_by(BoardStep.position))
        ).all()
        out.append(await _board_out(db, b, list(steps), today, holidays))
    return out


async def detail(db: AsyncSession, user: User, code: str) -> dict:
    b = await _visible_board(db, user, code)
    steps = list(
        (
            await db.scalars(select(BoardStep).where(BoardStep.board_id == b.id).order_by(BoardStep.position))
        ).all()
    )
    today = local_day(datetime.now(timezone.utc))
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    names = dict((await db.execute(select(User.id, User.name))).all())
    my_steps = [s.id for s in steps if user.id in await _member_ids(db, b.id, s.id)]
    step_rows = [await _step_out(db, s, today, holidays, names) for s in steps]
    on_steps: dict[int, list[int]] = {}
    for st in step_rows:
        for m in st["members"]:
            on_steps.setdefault(m["id"], []).append(st["position"])
    people = sorted(
        await _people_ids(db, b.id) | ({b.created_by} if b.created_by else set()),
        key=lambda p: (p != b.created_by, names.get(p, "")),
    )
    return await _board_out(db, b, steps, today, holidays) | {
        "steps": step_rows,
        "my_step_ids": my_steps,
        "can_manage": can_manage(user),
        "owner": {"id": b.created_by, "name": names.get(b.created_by or 0, "")},
        "people": [
            {"id": p, "name": names.get(p, ""), "is_owner": p == b.created_by, "steps": on_steps.get(p, [])}
            for p in people
        ],
        # can_edit: people, assignees, finishing. can_decide_deletes: approve / reject file delete requests.
        "can_edit": can_admin(user, b),
        "can_decide_deletes": await file_service.can_decide(db, user, "board", b.code),
        "plan_locked": b.plan_locked,
        "can_edit_plan": b.status == "active" and (can_admin(user, b) or not b.plan_locked),
        "plan_version": _plan_version(b, steps),
    }
