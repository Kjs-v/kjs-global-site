"""What KJS Bot keeps about one person (migration 0083): how they like things done, and short notes on how they work.
Only the person sees it (in their own bot chat): there is no page and no route for it, for admins neither."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BotPerson(Base):
    __tablename__ = "bot_people"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    mode: Mapped[str | None] = mapped_column(
        String(10)
    )  # "do" (Confirm) or "show" (Show me); none: not asked yet
    notes: Mapped[list] = mapped_column(
        JSONB, default=list, server_default="[]"
    )  # [number, text], oldest first
    # Numbers are never used again, so an old "/forget 2" in the chat can't delete another note
    next_note: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
