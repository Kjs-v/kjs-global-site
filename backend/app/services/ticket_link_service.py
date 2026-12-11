"""Tickets, step 5: links between tickets (both sides), the chat under the Links tab, sub-tickets.

A link is two rows, one per side: "A blocks B" is A->B "blocks" and B->A "blocked_by"; "relates" is the same both
ways. Links and the chat ask no reason (only changes to a ticket do), but both tickets' Activity shows the link.
A sub-ticket is a ticket with parent_id, set when it is raised (so a loop of parents can't happen).
"""

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.ticket import Ticket, TicketEvent, TicketLink, TicketLinkMessage
from app.models.user import User
from app.services import ticket_service, ticket_settings_service

KINDS = ("blocks", "blocked_by", "relates")
OPPOSITE = {"blocks": "blocked_by", "blocked_by": "blocks", "relates": "relates"}


async def find(db: AsyncSession, ref: str) -> Ticket:
    """A ticket by its number, with or without the prefix ("KJS-12", "kjs-12", "12")."""
    prefix = (await ticket_settings_service.get_settings(db))["prefix"].lower()
    text = " ".join(ref.replace("\x00", "").split()).lower().removeprefix(prefix).lstrip("#")
    if not (text.isascii() and text.isdigit() and len(text) <= 9):
        raise AppError(422, "bad_ticket_ref", "Write a ticket number, like 12 or the full label.")
    t = await db.scalar(select(Ticket).where(Ticket.number == int(text), Ticket.deleted_at.is_(None)))
    if t is None:
        raise AppError(404, "not_found", "There is no ticket with this number.")
    return t


async def links(db: AsyncSession, ticket_id: int) -> list[dict]:
    """This ticket's links, each with the other ticket's number, title and status (deleted tickets left out)."""
    await ticket_service.get_ticket(db, ticket_id)
    prefix = (await ticket_settings_service.get_settings(db))["prefix"]
    rows = (
        await db.execute(
            select(TicketLink, Ticket)
            .join(Ticket, Ticket.id == TicketLink.other_id)
            .where(TicketLink.ticket_id == ticket_id, Ticket.deleted_at.is_(None))
            .order_by(TicketLink.created_at, TicketLink.id)
        )
    ).all()
    return [
        {
            "other_id": o.id,
            "label": f"{prefix}{o.number}",
            "title": o.title,
            "status": o.status,
            "kind": link.kind,
            "created_at": link.created_at,
        }
        for link, o in rows
    ]


async def _lock_pair(db: AsyncSession, a: int, b: int) -> None:
    """Locks both tickets, always the lower id first: two people linking the same pair from opposite sides wait for
    each other instead of deadlocking."""
    await db.execute(select(Ticket.id).where(Ticket.id.in_([a, b])).order_by(Ticket.id).with_for_update())


async def add_link(db: AsyncSession, user: User, ticket_id: int, ref: str, kind: str) -> list[dict]:
    if kind not in KINDS:
        raise AppError(422, "bad_kind", "Pick how the tickets are linked.")
    t = await ticket_service.get_ticket(db, ticket_id)
    other = await find(db, ref)
    if other.id == t.id:
        raise AppError(422, "self_link", "A ticket can't be linked to itself.")
    await _lock_pair(db, t.id, other.id)
    # Read again now that both are locked: one may have been deleted while we waited
    live = (
        await db.scalars(
            select(Ticket.id).where(Ticket.id.in_([t.id, other.id]), Ticket.deleted_at.is_(None))
        )
    ).all()
    if len(live) != 2:
        raise AppError(404, "not_found", "This ticket doesn't exist or was deleted.")
    # Both rows or neither; a link that is already there (either way round) is refused
    exists = await db.scalar(
        select(TicketLink.id).where(TicketLink.ticket_id == t.id, TicketLink.other_id == other.id)
    )
    if exists:
        raise AppError(
            409, "already_linked", "These tickets are already linked. Remove the link to change it."
        )
    rows = [
        {"ticket_id": t.id, "other_id": other.id, "kind": kind, "created_by": user.id},
        {"ticket_id": other.id, "other_id": t.id, "kind": OPPOSITE[kind], "created_by": user.id},
    ]
    made = (
        await db.scalars(
            pg_insert(TicketLink)
            .values(rows)
            .on_conflict_do_nothing(constraint="uq_ticket_links_pair")
            .returning(TicketLink.id)
        )
    ).all()
    if len(made) != 2:  # someone linked them at the same moment
        await db.rollback()
        raise AppError(
            409, "already_linked", "These tickets are already linked. Remove the link to change it."
        )
    db.add(
        TicketEvent(
            ticket_id=t.id,
            actor_id=user.id,
            kind="link",
            detail={"other": other.id, "number": other.number, "kind": kind},
        )
    )
    db.add(
        TicketEvent(
            ticket_id=other.id,
            actor_id=user.id,
            kind="link",
            detail={"other": t.id, "number": t.number, "kind": OPPOSITE[kind]},
        )
    )
    await db.commit()
    return await links(db, t.id)


async def remove_link(db: AsyncSession, user: User, ticket_id: int, other_id: int) -> list[dict]:
    t = await ticket_service.get_ticket(db, ticket_id)
    await _lock_pair(db, t.id, other_id)
    gone = (
        await db.execute(
            delete(TicketLink)
            .where(
                ((TicketLink.ticket_id == t.id) & (TicketLink.other_id == other_id))
                | ((TicketLink.ticket_id == other_id) & (TicketLink.other_id == t.id))
            )
            .returning(TicketLink.ticket_id, TicketLink.other_id, TicketLink.kind)
        )
    ).all()
    if not gone:
        raise AppError(404, "not_found", "These tickets aren't linked.")
    other = await db.get(Ticket, other_id)
    for tid, oid, kind in gone:
        number = t.number if oid == t.id else (other.number if other else None)
        db.add(
            TicketEvent(
                ticket_id=tid,
                actor_id=user.id,
                kind="unlink",
                detail={"other": oid, "number": number, "kind": kind},
            )
        )
    await db.commit()
    return await links(db, t.id)


# ---------- The chat under the Links tab ----------


async def messages(db: AsyncSession, ticket_id: int) -> list[dict]:
    await ticket_service.get_ticket(db, ticket_id)
    rows = (
        await db.execute(
            select(TicketLinkMessage, User.name)
            .outerjoin(User, User.id == TicketLinkMessage.author_id)
            .where(TicketLinkMessage.ticket_id == ticket_id)
            .order_by(TicketLinkMessage.created_at.desc(), TicketLinkMessage.id.desc())
            .limit(cfg().tickets.comments_max)
        )
    ).all()
    return [
        {
            "id": m.id,
            "body": m.body,
            "author": {"id": m.author_id, "name": name or ""} if m.author_id else None,
            "created_at": m.created_at,
        }
        for m, name in reversed(rows)
    ]


async def add_message(db: AsyncSession, user: User, ticket_id: int, body: str) -> dict:
    text = body.replace("\x00", "").strip()
    if not text:
        raise AppError(422, "empty_message", "Write something first.")
    if len(text) > cfg().tickets.body_max:
        raise AppError(422, "message_too_long", f"Keep a message under {cfg().tickets.body_max} characters.")
    t = await ticket_service.get_ticket(db, ticket_id)
    m = TicketLinkMessage(ticket_id=t.id, author_id=user.id, body=text)
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return {
        "id": m.id,
        "body": m.body,
        "author": {"id": user.id, "name": user.name},
        "created_at": m.created_at,
    }


# ---------- Sub-tickets ----------


async def children(db: AsyncSession, ticket_id: int) -> list[dict]:
    """The sub-tickets of a ticket, oldest first (same rows as the list)."""
    await ticket_service.get_ticket(db, ticket_id)
    rows = (
        await db.scalars(
            select(Ticket)
            .where(Ticket.parent_id == ticket_id, Ticket.deleted_at.is_(None))
            .order_by(Ticket.number)
            .limit(cfg().tickets.page_size_max)
        )
    ).all()
    settings = await ticket_settings_service.get_settings(db)
    return await ticket_service._out(db, list(rows), settings)
