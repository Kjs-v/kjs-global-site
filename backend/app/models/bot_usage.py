"""KJS Bot's AI questions per person per India-time day (migration 0081): the daily limits of config/bot.ini survive a
restart, and the cost can be seen. Counts only: never what was asked."""

from datetime import date

from sqlalchemy import Date, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BotUsage(Base):
    __tablename__ = "bot_usage"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
