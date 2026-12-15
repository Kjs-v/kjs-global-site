"""Changing the plan: lock / unlock it, and save the whole edited plan at once."""

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, to_utc
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.order_board import BoardMember, BoardPerson, BoardStep
from app.models.task import Task
from app.models.user import User
from app.services import audit_service, notification_service, ticket_work_service
from app.services.board._common import _names_of
from app.services.board.access import (
    _active_staff,
    _admin_board,
    _member_ids,
    _people_ids,
    _visible_board,
    can_admin,
)
from app.services.board.planning import _plan_version, plan_steps, used_pct
from app.services.board.run import _close_tasks, _start_step
from app.services.board.view import detail
from app.services.calendar_service import holiday_set


async def set_plan_lock(db: AsyncSession, user: User, code: str, locked: bool) -> dict:
    b = await _admin_board(db, user, code)  # owner or boards.manage, running board
    if b.plan_locked != locked:
        b.plan_locked = locked
        audit_service.record(
            db,
            actor=user,
            action="board.plan_locked" if locked else "board.plan_unlocked",
            entity_type="board",
            entity_id=b.code,
        )
        await db.commit()
    return await detail(db, user, code)


def _size(s: BoardStep, mode: str) -> int | None:
    return s.percent if mode == "percent" else s.days


async def edit_plan(db: AsyncSession, user: User, code: str, data) -> dict:
    """Save the whole plan at once: start, deadline, split, and the steps in their new order.
    `data.steps` lists every step to keep (by id) and new ones (no id). Steps that are running or
    done stay first, in their order; only steps that haven't started can be moved or left out
    (= removed: the step and its checklist are deleted, the history keeps a copy). All planned dates
    are worked out again."""
    b = await _visible_board(db, user, code, lock=True)
    if b.status != "active":
        raise AppError(409, "finished", "This board is finished.")
    if b.plan_locked and not can_admin(user, b):
        raise AppError(403, "plan_locked", "The owner has locked the plan.")
    old = list(
        (
            await db.scalars(
                select(BoardStep)
                .where(BoardStep.board_id == b.id)
                .order_by(BoardStep.position)
                .with_for_update()
            )
        ).all()
    )
    if data.version and data.version != _plan_version(b, old):
        raise AppError(
            409,
            "plan_changed",
            "Someone changed the plan while you were editing it. "
            "Copy your changes, reload the page and try again.",
        )
    by_id = {s.id: s for s in old}
    wanted = [x.id for x in data.steps if x.id is not None]
    if len(wanted) != len(set(wanted)) or set(wanted) - set(by_id):
        raise AppError(422, "bad_steps", "The step list doesn't match this board. Reload and try again.")
    started = [s.id for s in old if s.status != "pending"]
    if [x.id for x in data.steps[: len(started)]] != started:
        raise AppError(
            422, "started_steps", "Steps that are running or done stay where they are, first in the list."
        )
    removed = [s for s in old if s.id not in wanted]
    if any(s.status != "pending" for s in removed):
        raise AppError(422, "started_steps", "Only steps that haven't started can be removed.")
    new_people: set[int] = set()
    for x in data.steps:
        if x.id is None:
            if not x.member_ids:
                raise AppError(422, "no_assignee", f"New step '{x.name}' needs at least one person.")
            if set(x.head_ids) - set(x.member_ids):
                raise AppError(422, "bad_head", f"The head of '{x.name}' must be one of its people.")
            new_people |= set(x.member_ids)
    people_before = await _people_ids(db, b.id) | ({b.created_by} if b.created_by else set())
    joining = new_people - people_before
    if joining and not can_admin(user, b):  # adding people to the board is the owner's call
        raise AppError(
            403,
            "owner_adds_people",
            "Only the board's owner can bring new people onto the board. "
            "Pick people who are already on it, or ask the owner.",
        )
    if new_people:
        await _active_staff(db, new_people)

    holidays = await holiday_set(db, data.start.year, data.deadline.year + 1)
    plan, plan_late = plan_steps(
        data.start, data.deadline, data.split_mode, [x.size for x in data.steps], holidays
    )
    names = dict((await db.execute(select(User.id, User.name))).all())

    # What changed, in words, for the history
    summary: list[str] = []
    old_start, old_deadline = local_day(b.start_at), local_day(b.deadline_at)
    if data.start != old_start:
        summary.append(f"start {old_start:%d %b} → {data.start:%d %b}")
    if data.deadline != old_deadline:
        summary.append(f"deadline {old_deadline:%d %b} → {data.deadline:%d %b}")
    if data.split_mode != b.split_mode:
        summary.append(
            "split by " + ("% of the time" if data.split_mode == "percent" else "fixed working days")
        )
    unit = "%" if data.split_mode == "percent" else " days"
    for x in data.steps:
        if x.id is None:
            summary.append(f"added step '{x.name.strip()}' ({_names_of(sorted(set(x.member_ids)), names)})")
            continue
        s = by_id[x.id]
        if x.name.strip() != s.name:
            summary.append(f"renamed '{s.name}' to '{x.name.strip()}'")
        if data.split_mode == b.split_mode and x.size != _size(s, b.split_mode):
            summary.append(f"'{x.name.strip()}' {_size(s, b.split_mode)}{unit} → {x.size}{unit}")
    for s in removed:
        summary.append(f"removed step '{s.name}'")
    if wanted != [s.id for s in old if s.id in wanted]:  # kept steps moved (new steps are listed above)
        summary.append("new order: " + ", ".join(x.name.strip() for x in data.steps))
    if not summary:  # nothing changed: no history line, no notices
        return await detail(db, user, code)

    # Removed steps: their tasks (none before a step starts) are closed, never deleted
    for s in removed:
        members = sorted(await _member_ids(db, b.id, s.id))
        await _close_tasks(db, b.code, f"step '{s.name}' removed", step_position=s.position)  # before tickets
        await ticket_work_service.work_people(
            db, user, ticket_work_service.board_path(b.code, s.id), f"step '{s.name}' removed", close=True
        )
        audit_service.record(
            db,
            actor=user,
            action="board.step_removed",
            entity_type="board",
            entity_id=b.code,
            before={
                "step": s.position,
                "name": s.name,
                "checklist": s.checklist,
                "task_templates": s.task_templates,
                "people": members,
            },
        )
        await db.delete(s)
    await db.flush()

    # New positions. (board_id, position) must stay unique at every moment, so park the kept steps
    # on negative numbers first. Running and done steps keep their numbers (they come first), so
    # their tasks ("board:CODE:step:N") still point to the right step.
    for i in wanted:
        by_id[i].position = -by_id[i].id
    await db.flush()
    active = next((s for s in old if s.status == "active"), None)
    old_active_end = active.planned_end if active else None
    today = local_day(datetime.now(timezone.utc))
    for pos, (x, (p_start, p_end)) in enumerate(zip(data.steps, plan), start=1):
        if x.id is None:
            st = BoardStep(
                board_id=b.id,
                position=pos,
                name=x.name.strip(),
                status="pending",
                alerted_pct=0,
                task_templates=[t.strip() for t in x.task_templates if t.strip()],
                checklist=[{"text": t.strip(), "done": False} for t in x.checklist if t.strip()],
            )
            db.add(st)
        else:
            st = by_id[x.id]
            st.position, st.name = pos, x.name.strip()
        st.percent = x.size if data.split_mode == "percent" else None
        st.days = x.size if data.split_mode == "days" else None
        st.planned_start, st.planned_end = p_start, p_end
        if x.id is None:
            await db.flush()
            for uid in set(x.member_ids):
                db.add(BoardMember(board_id=b.id, step_id=st.id, user_id=uid, is_head=uid in x.head_ids))
    for uid in joining:  # the owner brought new people in with a new step: same record as adding them
        db.add(BoardPerson(board_id=b.id, user_id=uid, added_by=user.id))
        audit_service.record(
            db,
            actor=user,
            action="board.person_added",
            entity_type="board",
            entity_id=b.code,
            after={"user_id": uid, "name": names.get(uid, "")},
        )
        notification_service.notify(
            db,
            {uid} - {user.id},
            "board.added",
            f"You are on order board {b.code}",
            f"{b.name} for {b.client}.",
            f"/employee/order-boards/{b.code}",
        )
    if joining:  # one copy, however many
        await notification_service.copy_to_admins(
            db,
            "board.added",
            f"{b.code}: people were added",
            f"{await notification_service.names_of(db, joining)}. By {user.name}.",
            f"/admin/order-boards/{b.code}",
            actor=user.id,
            told=joining,
        )

    c = cfg().app
    b.start_at, b.deadline_at, b.split_mode = (
        to_utc(data.start, c.shift_start),
        to_utc(data.deadline, c.shift_end),
        data.split_mode,
    )
    await db.flush()

    if active is not None:
        if active.planned_end != old_active_end:  # its open tasks (made before tickets) follow the new end
            await db.execute(
                update(Task)
                .where(
                    Task.source == "board",
                    Task.status != "done",
                    Task.source_ref == f"board:{b.code}:step:{active.position}",
                )
                .values(due_at=to_utc(active.planned_end, c.shift_end))
            )
        # More time: alerts can fire again later. Less time: a newly crossed level is still sent.
        crossed = max(
            (t for t in cfg().alerts.thresholds if used_pct(active, today, holidays) >= t), default=0
        )
        active.alerted_pct = min(active.alerted_pct, crossed)
    else:
        # Everything before was done (e.g. a step added after the last one): start the first new one
        first = await db.scalar(
            select(BoardStep)
            .where(BoardStep.board_id == b.id, BoardStep.status == "pending")
            .order_by(BoardStep.position)
        )
        if first is not None:
            await _start_step(db, b, first, user)

    audit_service.record(
        db,
        actor=user,
        action="board.plan_changed",
        entity_type="board",
        entity_id=b.code,
        after={"summary": summary, "plan_late": plan_late},
    )
    who = people_before - {user.id}  # people who just joined got "You are on order board" instead
    if summary:
        notification_service.notify(
            db,
            who,
            "board.plan_changed",
            f"{b.code}: plan changed by {user.name}",
            "; ".join(summary)[:500],
            f"/employee/order-boards/{b.code}",
        )
        await notification_service.copy_to_admins(
            db,
            "board.plan_changed",
            f"{b.code}: plan changed by {user.name}",
            "; ".join(summary)[:500],
            f"/admin/order-boards/{b.code}",
            actor=user.id,
            told=who,
        )
    await db.commit()
    return await detail(db, user, code)
