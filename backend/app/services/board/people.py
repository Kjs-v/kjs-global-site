"""Who is on a board and on each step: add, remove, change a step's people and head."""

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.order_board import BoardMember, BoardPerson, BoardStep
from app.models.user import User
from app.services import audit_service, notification_service, ticket_work_service
from app.services.board.access import (
    _active_staff,
    _admin_board,
    _heads,
    _member_ids,
    _people_ids,
)
from app.services.board.run import _close_tasks
from app.services.board.view import detail


async def add_person(db: AsyncSession, user: User, code: str, person_id: int) -> dict:
    b = await _admin_board(db, user, code)
    await _active_staff(db, {person_id})
    if person_id in await _people_ids(db, b.id) or person_id == b.created_by:
        raise AppError(409, "already_on_board", "This person is already on the board.")
    db.add(BoardPerson(board_id=b.id, user_id=person_id, added_by=user.id))
    name = await db.scalar(select(User.name).where(User.id == person_id))
    audit_service.record(
        db,
        actor=user,
        action="board.person_added",
        entity_type="board",
        entity_id=b.code,
        after={"user_id": person_id, "name": name},
    )
    notification_service.notify(
        db,
        {person_id} - {user.id},
        "board.added",
        f"You are on order board {b.code}",
        f"{b.name} for {b.client}.",
        f"/employee/order-boards/{b.code}",
    )
    await notification_service.copy_to_admins(
        db,
        "board.added",
        f"{b.code}: {name} was added",
        f"By {user.name}.",
        f"/admin/order-boards/{b.code}",
        actor=user.id,
        told=[person_id],
    )
    await db.commit()
    return await detail(db, user, code)


async def remove_person(db: AsyncSession, user: User, code: str, person_id: int) -> dict:
    """Ends their access to the board. Their uploads and the history stay; their open tasks on
    this board are closed. Refused while they are the only person on a step that isn't done."""
    b = await _admin_board(db, user, code)
    if person_id == b.created_by:
        raise AppError(409, "owner", "The board's owner can't be removed.")
    if person_id not in await _people_ids(db, b.id):
        raise AppError(404, "not_found", "This person is not on the board.")
    open_steps = (
        await db.scalars(
            select(BoardStep)
            .where(BoardStep.board_id == b.id, BoardStep.status != "done")
            .order_by(BoardStep.position)
        )
    ).all()
    theirs = [s for s in open_steps if person_id in await _member_ids(db, b.id, s.id)]
    alone = [s.name for s in theirs if await _member_ids(db, b.id, s.id) == {person_id}]
    if alone:
        raise AppError(
            409,
            "last_assignee",
            f"Give these steps to someone else first: {', '.join(alone)}.",
            {"steps": alone},
        )
    for s in theirs:  # done steps keep them: that's who did the work
        await db.execute(
            delete(BoardMember).where(BoardMember.step_id == s.id, BoardMember.user_id == person_id)
        )
    await db.execute(
        delete(BoardPerson).where(BoardPerson.board_id == b.id, BoardPerson.user_id == person_id)
    )
    closed = await _close_tasks(db, b.code, "removed from the board", user_id=person_id)  # before tickets
    closed += await ticket_work_service.work_people(
        db,
        user,
        ticket_work_service.board_path(b.code),
        "removed from the board",
        remove=[person_id],
        prefix=True,
    )
    name = await db.scalar(select(User.name).where(User.id == person_id))
    audit_service.record(
        db,
        actor=user,
        action="board.person_removed",
        entity_type="board",
        entity_id=b.code,
        before={"user_id": person_id, "name": name, "steps": [s.position for s in theirs]},
        after={"tasks_closed": closed},
    )
    notification_service.notify(
        db,
        {person_id} - {user.id},
        "board.removed",
        f"You were removed from {b.code}",
        f"By {user.name}.",
        "",
    )
    await notification_service.copy_to_admins(
        db,
        "board.removed",
        f"{b.code}: {name} was removed",
        f"By {user.name}.",
        f"/admin/order-boards/{b.code}",
        actor=user.id,
        told=[person_id],
    )
    await db.commit()
    return await detail(db, user, code)


async def set_assignees(
    db: AsyncSession, user: User, code: str, step_id: int, member_ids: list[int], head_ids: list[int]
) -> dict:
    """Who works on a step, and who heads it. New people are added to the board too; on a running
    step they get its tasks, and people taken off it have their open tasks for it closed."""
    b = await _admin_board(db, user, code)
    step = await db.get(BoardStep, step_id, with_for_update=True, populate_existing=True)
    if step is None or step.board_id != b.id:
        raise AppError(404, "not_found", "Step not found.")
    if step.status == "done":
        raise AppError(409, "step_done", "This step is done; its people stay as they were.")
    new, heads = set(member_ids), set(head_ids)
    if not new:
        raise AppError(422, "no_assignee", "A step needs at least one person.")
    if heads - new:
        raise AppError(422, "bad_head", "The head must be one of the step's people.")
    old, old_heads = await _member_ids(db, b.id, step.id), await _heads(db, step.id)
    await _active_staff(
        db, new - old
    )  # only people being added must be active; leavers can stay till changed
    if (new, heads) == (old, old_heads):
        return await detail(db, user, code)
    await db.execute(
        delete(BoardMember).where(BoardMember.step_id == step.id, BoardMember.user_id.in_(old - new))
    )
    await db.execute(
        update(BoardMember)
        .where(BoardMember.step_id == step.id)
        .values(is_head=BoardMember.user_id.in_(heads))
    )
    for uid in new - old:
        db.add(BoardMember(board_id=b.id, step_id=step.id, user_id=uid, is_head=uid in heads))
    for uid in new - await _people_ids(db, b.id):
        db.add(BoardPerson(board_id=b.id, user_id=uid, added_by=user.id))
    closed = 0
    if step.status == "active":  # the step's tickets follow its people
        closed += await ticket_work_service.work_people(
            db,
            user,
            ticket_work_service.board_path(b.code, step.id),
            f"people of step '{step.name}' changed",
            add=sorted(new - old, key=lambda i: (i not in heads, i)),  # the head first
            remove=sorted(old - new),
            head=min(heads) if heads else None,
        )
        for uid in old - new:  # tasks made before tickets
            closed += await _close_tasks(
                db, b.code, f"taken off step '{step.name}'", user_id=uid, step_position=step.position
            )
    notification_service.notify(
        db,
        (new - old) - {user.id},
        "board.step_assigned",
        f"{b.code}: you are on step '{step.name}'",
        f"Planned {step.planned_start:%d %b}–{step.planned_end:%d %b}.",
        f"/employee/order-boards/{b.code}",
    )
    if new - old:
        await notification_service.copy_to_admins(
            db,
            "board.step_assigned",
            f"{b.code}: new people on step '{step.name}'",
            f"{await notification_service.names_of(db, new - old)}. By {user.name}.",
            f"/admin/order-boards/{b.code}",
            actor=user.id,
            told=new - old,
        )
    audit_service.record(
        db,
        actor=user,
        action="board.step_people_changed",
        entity_type="board",
        entity_id=b.code,
        before={"step": step.position, "people": sorted(old), "heads": sorted(old_heads)},
        after={"step": step.position, "people": sorted(new), "heads": sorted(heads), "tasks_closed": closed},
    )
    await db.commit()
    return await detail(db, user, code)
