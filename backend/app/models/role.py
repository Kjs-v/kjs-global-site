from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Role(Base, TimestampMixin):
    """A named bundle of permissions (Part 3, uiRestructUpdate.md 7). People get one role (users.role_id) plus
    their own extra ticks. Only the super admin (roles.manage) adds, edits or deletes roles.

    is_locked: the Super admin role, which can't be edited, emptied or deleted.
    is_default: the role new sign-ups get (Staff at the start); exactly one.
    version: goes up by one on every save, so two people saving the same role at once can't overwrite each
    other (the second save is refused and told to reload)."""

    __tablename__ = "roles"
    __table_args__ = (Index("uq_roles_name_lower", text("lower(name)"), unique=True),
                      # one default role at most (as in migration 0044)
                      Index("uq_roles_one_default", "is_default", unique=True, postgresql_where=text("is_default")))

    name: Mapped[str] = mapped_column(String(40))
    permissions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
