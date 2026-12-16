"""Ticket links (Leads & Task > Tasks & Track > Tickets > Links and Sub-tickets tabs): link two tickets, the chat
between linked tickets, and a ticket's sub-tickets. No reason asked. Same /tickets address and "tickets" area as
tickets.py (router.py); split out of it to keep that file under the size limit."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.tickets import TicketId
from app.core.database import get_db
from app.core.deps import current_user
from app.models.user import User
from app.services import ticket_link_service

router = APIRouter()


class LinkIn(BaseModel):
    ticket: str = Field(max_length=40, description="the other ticket's number, with or without the prefix")
    kind: Literal["blocks", "blocked_by", "relates"]


class MessageIn(BaseModel):
    body: str = Field(max_length=20000)


@router.get("/{ticket_id}/links")
async def list_links(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.links(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/links", status_code=201)
async def add_link(
    ticket_id: TicketId, data: LinkIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await ticket_link_service.add_link(db, user, ticket_id, data.ticket, data.kind)


@router.delete("/{ticket_id}/links/{other_id}")
async def remove_link(
    ticket_id: TicketId,
    other_id: TicketId,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_link_service.remove_link(db, user, ticket_id, other_id)


@router.get("/{ticket_id}/link-messages")
async def link_messages(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.messages(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/link-messages", status_code=201)
async def add_link_message(
    ticket_id: TicketId,
    data: MessageIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_link_service.add_message(db, user, ticket_id, data.body)


@router.get("/{ticket_id}/children")
async def sub_tickets(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_link_service.children(db, ticket_id)
    await db.commit()
    return out
