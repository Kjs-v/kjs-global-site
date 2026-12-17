"""Creating a board and running it: start steps, mark them done, tick checklists, finish,
close a board's open tasks."""

import re
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import to_utc
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.order_board import BoardMember, BoardPerson, BoardStep, OrderBoard
from app.models.task import Task
from app.models.user import User
from app.services import audit_service, notification_service, ticket_work_service
from app.services.board.access import (
    _active_staff,
    _heads,
    _member_ids,
    _visible_board,
    can_admin,
)
from app.services.board.planning import plan_steps
from app.services.board.view import detail
from app.services.calendar_service import holiday_set

CODE_RE = re.compile(r"^[A-Z0-9]{2,12}-[0-9]{1,6}$")


async def create(db: AsyncSession, user: User, data) -> dict:
    code = data.code.strip().upper()
    if not CODE_RE.match(code):
        raise AppError(422, "bad_code", "Board code looks like ABC117-3 (letters/numbers, dash, number).")
    if await db.scalar(select(OrderBoard.id).where(OrderBoard.code == code)):
        raise AppError(409, "duplicate", f"Board {code} already exists.")
    holidays = await holiday_set(db, data.start.year, data.deadline.year + 1)
    sizes = [(s.percent if data.split_mode == "percent" else s.days) or 0 for s in data.steps]
    plan, plan_late = plan_steps(data.start, data.deadline, data.split_mode, sizes, holidays)

    member_ids = {m for s in data.steps for m in s.member_ids}
    for s in data.steps:
        if not s.member_ids:
            raise AppError(422, "no_assignee", f"Step '{s.name}' needs at least one person.")
        if set(s.head_ids) - set(s.member_ids):
            raise AppError(422, "bad_head", f"The head of '{s.name}' must be one of its people.")
    await _active_staff(db, member_ids)

    c = cfg().app
    board = OrderBoard(
        code=code,
        name=data.name.strip(),
        client=data.client.strip(),
        priority=data.priority,
        start_at=to_utc(data.start, c.shift_start),
        deadline_at=to_utc(data.deadline, c.shift_end),
        split_mode=data.split_mode,
        status="active",
        notes=data.notes,
        created_by=user.id,
    )
    db.add(board)
    await db.flush()
    for i, (s, (p_start, p_end)) in enumerate(zip(data.steps, plan), start=1):
        step = BoardStep(
            board_id=board.id,
            position=i,
            name=s.name.strip(),
            percent=s.percent if data.split_mode == "percent" else None,
            days=s.days if data.split_mode == "days" else None,
            planned_start=p_start,
            planned_end=p_end,
            status="pending",
            task_templates=[t.strip() for t in s.task_templates if t.strip()],
            checklist=[{"text": t.strip(), "done": False} for t in s.checklist if t.strip()],
            alerted_pct=0,
        )
        db.add(step)
        await db.flush()
        for uid in set(s.member_ids):
            db.add(BoardMember(board_id=board.id, step_id=step.id, user_id=uid, is_head=uid in s.head_ids))
    for uid in member_ids | {user.id}:  # everyone on a step, and the owner, is on the board
        db.add(BoardPerson(board_id=board.id, user_id=uid, added_by=user.id))
    await db.flush()
    first = await db.scalar(select(BoardStep).where(BoardStep.board_id == board.id, BoardStep.position == 1))
    await _start_step(db, board, first, user)
    audit_service.record(
        db,
        actor=user,
        action="board.created",
        entity_type="board",
        entity_id=code,
        after={"steps": len(plan), "deadline": data.deadline.isoformat(), "plan_late": plan_late},
    )
    # Step 1's people already got "step started" for this same moment: one message, not two (CR24.ii)
    first_step_people = set(data.steps[0].member_ids) if data.steps else set()
    notification_service.notify(
        db,
        member_ids - {user.id} - first_step_people,
        "board.added",
        f"You are on order board {code}",
        f"{board.name} for {board.client}.",
        f"/employee/order-boards/{code}",
    )
    await notification_service.copy_to_admins(
        db,
        "board.added",
        f"{user.name} made order board {code}",
        f"{board.name} for {board.client}. People: {await notification_service.names_of(db, member_ids)}.",
        f"/admin/order-boards/{code}",
        actor=user.id,
        told=member_ids,
    )
    await db.commit()
    return await detail(db, user, code)


async def _start_step(db: AsyncSession, board: OrderBoard, step: BoardStep, actor: User) -> None:
    step.status, step.started_at = "active", datetime.now(timezone.utc)
    # The step's head first: work_ticket makes the first one the assignee, the rest members (decided 17 Dec)
    heads = await _heads(db, step.id)
    members = sorted(await _member_ids(db, board.id, step.id), key=lambda i: (i not in heads, i))
    for title in step.task_templates:  # one ticket per checklist line, for all the step's people
        await ticket_work_service.work_ticket(
            db,
            actor,
            title=f"{board.code} · {step.name}: {title}",
            description=f"Order board {board.code}: {board.name} for {board.client}. Step '{step.name}', "
            f"planned until {step.planned_end:%d %b}.",
            assignee_ids=members,
            source="board",
            page_path=ticket_work_service.board_path(board.code, step.id),
        )
    for uid in members:
        # The order and client too: for step-1 people this is the only message about a new board (CR24.ii)
        notification_service.notify(
            db,
            [uid],
            "board.step_started",
            f"{board.code}: step '{step.name}' started",
            f"{board.name} for {board.client}. Planned until {step.planned_end:%d %b}.",
            f"/employee/order-boards/{board.code}",
        )
    if step.position > 1:  # step 1 starts with the board, and that is told already
        people = await _member_ids(db, board.id, step.id)
        await notification_service.copy_to_admins(
            db,
            "board.step_started",
            f"{board.code}: step '{step.name}' started",
            f"{board.name} for {board.client}. People: {await notification_service.names_of(db, people)}.",
            f"/admin/order-boards/{board.code}",
            actor=actor.id,
            told=people,
        )


async def _step_for_action(
    db: AsyncSession, user: User, code: str, step_id: int, assignees_only: bool = False
) -> tuple[OrderBoard, BoardStep]:
    """Anyone on the board may update a step; with assignees_only, only its assignees (head
    included), the owner or boards.manage may (marking it done)."""
    # Marking done locks the board too (like the people changes), so removing someone can't
    # race with the next step starting and handing them new tasks.
    b = await _visible_board(db, user, code, lock=assignees_only)
    # Locked until commit: a double "done" click would otherwise start the next step twice
    # (duplicate tasks), and two members ticking the checklist at once would lose one tick.
    step = await db.get(BoardStep, step_id, with_for_update=True, populate_existing=True)
    if step is None or step.board_id != b.id:
        raise AppError(404, "not_found", "Step not found.")
    if assignees_only and not can_admin(user, b) and user.id not in await _member_ids(db, b.id, step.id):
        raise AppError(403, "forbidden", "Only this step's people or the board's owner can mark it done.")
    if b.status != "active":
        raise AppError(409, "finished", "This board is finished.")
    return b, step


async def complete_step(db: AsyncSession, user: User, code: str, step_id: int) -> dict:
    b, step = await _step_for_action(db, user, code, step_id, assignees_only=True)
    if step.status != "active":
        raise AppError(409, "not_active", "Only the running step can be marked done.")
    step.status, step.done_at = "done", datetime.now(timezone.utc)
    nxt = await db.scalar(
        select(BoardStep).where(BoardStep.board_id == b.id, BoardStep.position == step.position + 1)
    )
    if nxt:
        await _start_step(db, b, nxt, user)
    managers = set(await notification_service.users_with(db, "boards.manage"))
    title = f"{b.code}: '{step.name}' done"
    body = f"By {user.name}." + (f" Next: {nxt.name}." if nxt else " All steps done.")
    # Managers open the admin page; a creator without boards.manage can't (PR 3), so they get the employee page
    notification_service.notify(
        db, managers - {user.id, None}, "board.step_done", title, body, f"/admin/order-boards/{b.code}"
    )
    if b.created_by and b.created_by not in managers and b.created_by != user.id:
        notification_service.notify(
            db, {b.created_by}, "board.step_done", title, body, f"/employee/order-boards/{b.code}"
        )
    audit_service.record(
        db,
        actor=user,
        action="board.step_done",
        entity_type="board",
        entity_id=b.code,
        after={"step": step.position, "name": step.name},
    )
    await db.commit()
    return await detail(db, user, code)


async def toggle_check(db: AsyncSession, user: User, code: str, step_id: int, index: int, done: bool) -> dict:
    b, step = await _step_for_action(db, user, code, step_id)
    if not 0 <= index < len(step.checklist):
        raise AppError(404, "not_found", "Checklist item not found.")
    items = [dict(i) for i in step.checklist]
    items[index]["done"] = done
    step.checklist = items  # new list so SQLAlchemy sees the change
    audit_service.record(
        db,
        actor=user,
        action="board.check_ticked" if done else "board.check_unticked",
        entity_type="board",
        entity_id=b.code,
        after={"step": step.position, "item": items[index].get("text", ""), "done": done},
    )
    await db.commit()
    return await detail(db, user, code)


async def finish(db: AsyncSession, user: User, code: str, final_status: str) -> dict:
    b = await _visible_board(db, user, code, lock=True)
    if not can_admin(user, b):
        raise AppError(403, "forbidden", "Only the board's owner can finish it.")
    if b.status != "active":
        # Finished once, with one outcome: "Delivered" must not later become "Cancelled".
        raise AppError(409, "finished", "This board is already finished.")
    before = {"status": b.status, "final_status": b.final_status}
    b.status, b.final_status = "finished", final_status
    # Its open tasks would otherwise show as overdue on people's lists forever.
    closed = await _close_tasks(db, b.code, f"board finished as {final_status}")  # tasks made before tickets
    closed += await ticket_work_service.work_people(
        db,
        user,
        ticket_work_service.board_path(b.code),
        f"board finished as {final_status}",
        close=True,
        prefix=True,
    )
    audit_service.record(
        db,
        actor=user,
        action="board.finished",
        entity_type="board",
        entity_id=b.code,
        before=before,
        after={"final_status": final_status, "tasks_closed": closed},
    )
    await db.commit()
    return await detail(db, user, code)


async def _close_tasks(
    db: AsyncSession, code: str, why: str, user_id: int | None = None, step_position: int | None = None
) -> int:
    """Close open board tasks (all of a board, one person's, or one step's) so they don't show as
    overdue forever. Marked done with a note saying why; never deleted."""
    q = update(Task).where(Task.source == "board", Task.status != "done")
    if step_position is not None:
        q = q.where(Task.source_ref == f"board:{code}:step:{step_position}")
    else:
        q = q.where(Task.source_ref.startswith(f"board:{code}:"))
    if user_id is not None:
        q = q.where(Task.assignee_id == user_id)
    return (await db.execute(q.values(status="done", notes=Task.notes + f"\n[Closed: {why}]"))).rowcount
