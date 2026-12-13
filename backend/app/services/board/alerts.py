"""The `board_alerts` job: tell a running step's people and the board managers when it has used
50 / 85 / 100 % of its planned time (thresholds in config/alerts.ini), once each."""

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.jobs.runner import job
from app.models.order_board import BoardStep, OrderBoard
from app.models.user import User
from app.services import notification_service
from app.services.board._common import log
from app.services.board.access import (
    _member_ids,
)
from app.services.board.planning import used_pct
from app.services.calendar_service import holiday_set


@job("board_alerts", module="order_boards")
async def board_alerts(db: AsyncSession, today: date | None = None) -> dict:
    today = today or local_day(datetime.now(timezone.utc))
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    thresholds = sorted(cfg().alerts.thresholds)
    managers = await notification_service.users_with(db, "boards.manage")
    rows = (
        await db.execute(
            select(BoardStep, OrderBoard)
            .join(OrderBoard, OrderBoard.id == BoardStep.board_id)
            .where(BoardStep.status == "active", OrderBoard.status == "active")
        )
    ).all()
    sent = 0
    for step, board in rows:
        pct = used_pct(step, today, holidays)
        crossed = max((t for t in thresholds if pct >= t), default=0)
        if crossed <= step.alerted_pct:
            continue
        # Lock just this step and look again before alerting: it may have been marked done this very moment
        # (CR15). A step being saved right now is skipped and checked fresh next run.
        step = await db.scalar(
            select(BoardStep)
            .where(BoardStep.id == step.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        board = await db.scalar(
            select(OrderBoard).where(OrderBoard.id == board.id).execution_options(populate_existing=True)
        )  # finished meanwhile? (its own lock)
        if step is None or step.status != "active" or board.status != "active":
            continue
        pct = used_pct(step, today, holidays)  # from the fresh plan: a re-plan may have just moved its dates
        crossed = max((t for t in thresholds if pct >= t), default=0)
        if crossed <= step.alerted_pct:
            continue
        step.alerted_pct = crossed
        who = (await _member_ids(db, board.id, step.id) | set(managers) | {board.created_by}) - {None}
        # Only active people: a disabled member or creator is never told (managers are active already)
        who = set((await db.scalars(select(User.id).where(User.id.in_(who), User.status == "active"))).all())
        word = "is out of time" if crossed >= 100 else f"has used {crossed}% of its time"
        notification_service.notify(
            db,
            who,
            "board.alert",
            f"{board.code}: '{step.name}' {word}",
            f"Planned {step.planned_start:%d %b}–{step.planned_end:%d %b}. Deadline {local_day(board.deadline_at):%d %b}.",
            f"/employee/order-boards/{board.code}",
        )
        log.warning("board.alert", extra={"board": board.code, "step": step.position, "pct": crossed})
        sent += 1
    return {"active_steps": len(rows), "alerts": sent}
