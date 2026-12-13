"""Load one row by its id, or answer 404 (the same AppError the services raised by hand before)."""

from typing import Any, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError

T = TypeVar("T")


async def get_or_404(db: AsyncSession, model: type[T], ident: Any, message: str, **options: Any) -> T:
    """`db.get(model, ident, **options)`; None -> AppError(404, "not_found", message).

    `options` go to db.get unchanged (with_for_update=True, populate_existing=True, ...).
    """
    row = await db.get(model, ident, **options)
    if row is None:
        raise AppError(404, "not_found", message)
    return row
