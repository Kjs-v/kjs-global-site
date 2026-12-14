from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class JobSetting(Base):
    """One background job (Settings > Background jobs): switched on or off, and how its last run went.
    No row = on, never run yet. `app.ini jobs_enabled` stays the master switch for all of them."""

    __tablename__ = "job_settings"

    name: Mapped[str] = mapped_column(String(60), primary_key=True)  # the @job name, e.g. auto_assign
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str] = mapped_column(
        String(20), default="", server_default=""
    )  # ok | failed | timeout
    last_result: Mapped[dict | None] = mapped_column(JSONB)
    last_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    last_manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # "Run now"
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
