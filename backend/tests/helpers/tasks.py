"""Moved from tests/test_tasks.py: shared with other test files."""


async def _old_task(email: str, title: str, due: str | None = None, **kw) -> int:
    """A task made before tickets (new work raises tickets): the old list still shows and finishes it."""
    from datetime import datetime

    from app.core.database import AsyncSessionLocal
    from app.services import task_service
    from tests.helpers.tickets_list import uid

    async with AsyncSessionLocal() as db:
        t = task_service.add(
            db,
            assignee_id=await uid(email),
            title=title,
            source=kw.pop("source", "own"),
            due_at=datetime.fromisoformat(due) if due else None,
            **kw,
        )
        await db.commit()
        return t.id
