"""Ticket comments (Leads & Task > Tasks & Track > Tickets > Comments tab): list, add (with @mentions), edit and
remove a comment, and mark them seen (the tab badge). No reason asked. Same /tickets address and "tickets" area as
tickets.py (router.py); split out of it to keep that file under the size limit."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.tickets import INT4, BodyId, TicketId
from app.core.database import get_db
from app.core.deps import current_user
from app.models.user import User
from app.services import ticket_comment_service

router = APIRouter()


class CommentIn(BaseModel):
    body: str = Field(max_length=20000)
    mention_ids: list[BodyId] = Field(default=[], max_length=50)


class CommentEdit(BaseModel):
    body: str = Field(max_length=20000)


class SeenIn(BaseModel):
    upto: BodyId  # the newest comment id the Comments tab showed


CommentId = Annotated[int, Path(ge=1, le=INT4)]


@router.get("/{ticket_id}/comments")
async def list_comments(
    ticket_id: TicketId, _: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    out = await ticket_comment_service.list_comments(db, ticket_id)
    await db.commit()
    return out


@router.post("/{ticket_id}/comments/seen")
async def comments_seen(
    ticket_id: TicketId, data: SeenIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    """The Comments tab showed me comments up to `upto`: the badge counts only newer ones from others.
    Sends back the real count (a comment that came in meanwhile still counts)."""
    return {"unread_comments": await ticket_comment_service.mark_seen(db, user, ticket_id, data.upto)}


@router.post("/{ticket_id}/comments", status_code=201)
async def add_comment(
    ticket_id: TicketId,
    data: CommentIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_comment_service.add_comment(db, user, ticket_id, data.body, data.mention_ids)


@router.patch("/{ticket_id}/comments/{comment_id}")
async def edit_comment(
    ticket_id: TicketId,
    comment_id: CommentId,
    data: CommentEdit,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ticket_comment_service.edit_comment(db, user, ticket_id, comment_id, data.body)


@router.delete("/{ticket_id}/comments/{comment_id}", status_code=204)
async def remove_comment(
    ticket_id: TicketId,
    comment_id: CommentId,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await ticket_comment_service.remove_comment(db, user, ticket_id, comment_id)
