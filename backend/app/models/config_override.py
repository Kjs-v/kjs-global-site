from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ConfigOverride(Base):
    """A setting changed in the portal (Settings > Background jobs). It beats the ini file; a KJS__ env value still
    beats it. Deleting the row (Reset) brings back the file's value. Only the keys config_override_service allows."""

    __tablename__ = "config_overrides"

    section: Mapped[str] = mapped_column(String(40), primary_key=True)  # the ini file, e.g. sla
    key: Mapped[str] = mapped_column(String(60), primary_key=True)  # e.g. respond_minutes
    value: Mapped[str] = mapped_column(String(200))  # as it would be written in the ini file
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
