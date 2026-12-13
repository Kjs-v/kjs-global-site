"""Who may see and change a board, the locked board loaders, and the board's file rules
(registered with file_service at import)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.order_board import BoardMember, BoardPerson, OrderBoard
from app.models.user import User
from app.services import file_service


def can_manage(user: User) -> bool:
    return "boards.manage" in effective_permissions(user)


def can_admin(user: User, board: OrderBoard) -> bool:
    """The board's owner, or boards.manage: people, assignees, finishing, file deletes."""
    return can_manage(user) or board.created_by == user.id


async def _board(db: AsyncSession, code: str, lock: bool = False) -> OrderBoard:
    q = select(OrderBoard).where(OrderBoard.code == code.upper())
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    b = await db.scalar(q)
    if b is None:
        raise AppError(404, "not_found", "Order board not found.")
    return b


async def _member_ids(db: AsyncSession, board_id: int, step_id: int | None = None) -> set[int]:
    q = select(BoardMember.user_id).where(BoardMember.board_id == board_id)
    if step_id:
        q = q.where(BoardMember.step_id == step_id)
    return set((await db.scalars(q)).all())


async def _people_ids(db: AsyncSession, board_id: int) -> set[int]:
    return set((await db.scalars(select(BoardPerson.user_id).where(BoardPerson.board_id == board_id))).all())


async def _heads(db: AsyncSession, step_id: int) -> set[int]:
    return set(
        (
            await db.scalars(
                select(BoardMember.user_id).where(
                    BoardMember.step_id == step_id, BoardMember.is_head.is_(True)
                )
            )
        ).all()
    )


async def _visible_board(db: AsyncSession, user: User, code: str, lock: bool = False) -> OrderBoard:
    b = await _board(db, code, lock=lock)
    if not can_admin(user, b) and user.id not in await _people_ids(db, b.id):
        raise AppError(404, "not_found", "Order board not found.")
    return b


async def _admin_board(db: AsyncSession, user: User, code: str) -> OrderBoard:
    """A running board whose people this person may change. Locked until commit, so two
    changes to the same board's people can't overwrite each other."""
    b = await _visible_board(db, user, code, lock=True)
    if not can_admin(user, b):
        raise AppError(403, "forbidden", "Only the board's owner can change this.")
    if b.status != "active":
        raise AppError(409, "finished", "This board is finished.")
    return b


async def _active_staff(db: AsyncSession, ids: set[int]) -> set[int]:
    found = set((await db.scalars(select(User.id).where(User.id.in_(ids), User.status == "active"))).all())
    if ids - found:
        raise AppError(422, "bad_members", "Some people are not active staff.", {"ids": sorted(ids - found)})
    return found


async def _files_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    try:
        await _visible_board(db, user, owner_id)
        return True
    except AppError:
        return False


async def _files_approvers(db: AsyncSession, owner_id: str) -> tuple[set[int], str]:
    """The board's owner may approve deletes of its files (files.approve holders always can), and is told about them:
    only while their account is active and order boards are open to them (a switched-off owner, or one the area is
    hidden from, is neither rung nor asked)."""
    owner = await db.scalar(
        select(User)
        .join(OrderBoard, OrderBoard.created_by == User.id)
        .where(OrderBoard.code == owner_id.upper())
    )
    ok = owner is not None and owner.status == "active" and visible(owner, "order_boards")
    return ({owner.id} if ok else set()), f"/employee/order-boards/{owner_id.upper()}"


file_service.register_owner(
    "board", _files_access, approvers=_files_approvers, clean=str.upper
)  # codes are upper case
