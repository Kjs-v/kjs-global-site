from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProtectedPermission(Base):
    """A permission on the protected list (plan F): only the super admin, or a trusted admin who has it, gives or
    removes it. The super admin edits the list. permissions.give_protected and roles.manage are always protected
    (in code, not rows)."""

    __tablename__ = "protected_permissions"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
