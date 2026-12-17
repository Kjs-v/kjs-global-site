"""Tickets, step 4: comments (with @mentions) and the ticket's files.

Comments and files ask no reason (only changes to the ticket do). Everyone who may see tickets may comment and
add files. A comment is edited or removed only by its author (removed comments stay in the table, hidden).
Files use file_service: deleting one is a request a manager decides (the raiser's or an assignee's manager, or
anyone with files.approve).
"""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.ticket import Ticket, TicketAssignee, TicketComment, TicketCommentRead
from app.models.user import User
from app.services import file_service, ticket_service, ticket_settings_service


def _responded(t: Ticket, user: User, now: datetime) -> None:
    """A comment by someone other than the raiser meets the response SLA (the raiser's own comment only adds
    information). The other way is a status change (ticket_pause_service.left_first), by anyone."""
    if t.first_response_at is None and user.id != t.created_by:
        t.first_response_at = now


def _clean_body(body: str) -> str:
    text = body.replace("\x00", "").strip()  # Postgres text has no NUL
    if not text:
        raise AppError(422, "empty_comment", "Write something first.")
    if len(text) > cfg().tickets.body_max:
        raise AppError(422, "comment_too_long", f"Keep a comment under {cfg().tickets.body_max} characters.")
    return text


async def _out(db: AsyncSession, rows: list[TicketComment]) -> list[dict]:
    ids = {c.author_id for c in rows if c.author_id}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()) if ids else {}
    return [
        {
            "id": c.id,
            "body": c.body,
            "author": {"id": c.author_id, "name": names.get(c.author_id, "")} if c.author_id else None,
            "edited": c.edited,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
        }
        for c in rows
    ]


async def unread_count(db: AsyncSession, user: User, ticket_id: int) -> int:
    """The Comments tab badge: comments from other people newer than the last time I opened the tab.
    Never opened it: only comments written since my account was made (someone who joins later doesn't see a
    ticket's old comments as new). My own comments never count; removed ones don't either."""
    seen = await db.scalar(
        select(TicketCommentRead.last_comment_id).where(
            TicketCommentRead.ticket_id == ticket_id, TicketCommentRead.user_id == user.id
        )
    )
    newer = TicketComment.id > seen if seen is not None else TicketComment.created_at > user.created_at
    return await db.scalar(
        select(func.count())
        .select_from(TicketComment)
        .where(
            TicketComment.ticket_id == ticket_id,
            TicketComment.deleted_at.is_(None),
            newer,
            TicketComment.author_id.is_distinct_from(user.id),  # a comment whose author is gone still counts
        )
    )


async def mark_seen(db: AsyncSession, user: User, ticket_id: int, upto: int) -> int:
    """The Comments tab showed me the comments up to id `upto`: those are seen (newer ones still count).
    Goes by this ticket's own comments: an id of another ticket or one that doesn't exist can't mark more.
    Returns the badge count after that (a comment that came after `upto` still counts)."""
    await ticket_service.get_ticket(db, ticket_id)  # a missing or deleted ticket is a 404
    newest = (
        await db.scalar(
            select(func.max(TicketComment.id)).where(
                TicketComment.ticket_id == ticket_id, TicketComment.id <= upto
            )
        )
        or 0
    )
    now = datetime.now(timezone.utc)
    await db.execute(
        insert(TicketCommentRead)
        .values(ticket_id=ticket_id, user_id=user.id, last_comment_id=newest, seen_at=now)
        .on_conflict_do_update(
            index_elements=["ticket_id", "user_id"],
            # never backwards: an older tab sending "seen" late doesn't bring old comments back
            set_={
                "last_comment_id": func.greatest(TicketCommentRead.last_comment_id, newest),
                "seen_at": now,
            },
        )
    )
    left = await unread_count(db, user, ticket_id)
    await db.commit()
    return left


async def list_comments(db: AsyncSession, ticket_id: int) -> list[dict]:
    await ticket_service.get_ticket(db, ticket_id)
    rows = (
        await db.scalars(
            select(TicketComment)
            .where(TicketComment.ticket_id == ticket_id, TicketComment.deleted_at.is_(None))
            .order_by(TicketComment.created_at.desc(), TicketComment.id.desc())
            .limit(cfg().tickets.comments_max)
        )
    ).all()
    return await _out(db, list(reversed(rows)))  # the newest ones (if there are more), oldest first


async def add_comment(
    db: AsyncSession, user: User, ticket_id: int, body: str, mention_ids: list[int]
) -> dict:
    """Adds a comment. @mentioned people get "mentioned you"; the raiser, the assignee and the members get
    "new comment".
    The first comment of someone other than the raiser meets the response SLA."""
    text = _clean_body(body)
    t = await ticket_service.get_ticket(db, ticket_id, lock=True)
    # A mention of someone no longer active is simply not told (the comment still goes in)
    want = list(dict.fromkeys(mention_ids))
    mentioned = (
        set((await db.scalars(select(User.id).where(User.id.in_(want), User.status == "active"))).all())
        if want
        else set()
    )
    c = TicketComment(ticket_id=t.id, author_id=user.id, body=text)
    db.add(c)
    now = datetime.now(timezone.utc)
    t.updated_at = now
    _responded(t, user, now)
    prefix = (await ticket_settings_service.get_settings(db))["prefix"]
    people = set(  # the members: the assignee is one of them
        (await db.scalars(select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == t.id))).all()
    ) | ({t.assignee_id} - {None})
    await ticket_service.tell(
        db, t, user, mentioned, "ticket.mention", f"{user.name} mentioned you", text, prefix
    )
    others = (people | ({t.created_by} - {None})) - mentioned
    await ticket_service.tell(
        db, t, user, others, "ticket.comment", f"new comment from {user.name}", text, prefix
    )
    await db.commit()
    await db.refresh(c)
    return (await _out(db, [c]))[0]


async def _mine(db: AsyncSession, user: User, ticket_id: int, comment_id: int) -> TicketComment:
    await ticket_service.get_ticket(db, ticket_id)
    c = await db.get(TicketComment, comment_id)
    if c is None or c.ticket_id != ticket_id or c.deleted_at is not None:
        raise AppError(404, "not_found", "This comment doesn't exist or was removed.")
    if c.author_id != user.id:
        raise AppError(403, "forbidden", "Only the person who wrote a comment can change it.")
    return c


async def edit_comment(db: AsyncSession, user: User, ticket_id: int, comment_id: int, body: str) -> dict:
    c = await _mine(db, user, ticket_id, comment_id)
    text = _clean_body(body)
    if text != c.body:
        c.body, c.edited = text, True
        await db.commit()
        await db.refresh(c)
    return (await _out(db, [c]))[0]


async def remove_comment(db: AsyncSession, user: User, ticket_id: int, comment_id: int) -> None:
    c = await _mine(db, user, ticket_id, comment_id)
    c.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# ---------- Files of a ticket (file_service owner "ticket", owner id = the ticket's id) ----------


def _ticket_id(owner_id: str) -> int | None:
    return int(owner_id) if owner_id.isascii() and owner_id.isdigit() and 0 < len(owner_id) <= 9 else None


async def _files_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    """Everyone sees every ticket, so everyone may see and add its files, while the ticket exists.
    No new files while the super admin hides the Files tab: nobody could see or remove them."""
    tid = _ticket_id(owner_id)
    t = await db.get(Ticket, tid) if tid else None
    if t is None or t.deleted_at is not None:
        return False
    return action != "write" or "Files" not in (await ticket_settings_service.get_settings(db))["hidden_tabs"]


async def _files_approvers(db: AsyncSession, owner_id: str) -> tuple[set[int], str]:
    """A file delete request goes to the managers of the person who raised the ticket and of its people
    (the assignee and the members)."""
    tid = _ticket_id(owner_id)
    t = await db.get(Ticket, tid) if tid else None
    if t is None:
        return set(), ""
    people = set(
        (await db.scalars(select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == t.id))).all()
    )
    people |= {t.created_by, t.assignee_id} - {None}
    bosses = set(
        (
            await db.scalars(
                select(User.reporting_to).where(User.id.in_(people), User.reporting_to.is_not(None))
            )
        ).all()
    )
    # active, and able to open the tickets area (else the bell links to a page they can't open)
    users = (await db.scalars(select(User).where(User.id.in_(bosses), User.status == "active"))).all()
    active = {u.id for u in users if visible(u, "tickets")}
    return active, ticket_service.link(t.id)


file_service.register_owner(
    "ticket",
    _files_access,
    approvers=_files_approvers,
    clean=lambda owner_id: str(n) if (n := _ticket_id(owner_id.strip())) else owner_id,
)
