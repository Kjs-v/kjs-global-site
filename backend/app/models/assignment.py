from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AssignmentItem(Base):
    """One lead or imported record in one assignment from the leads page (one ticket, one person)."""

    __tablename__ = "assignment_items"
    __table_args__ = (
        CheckConstraint("(lead_id IS NULL) <> (record_id IS NULL)", name="ck_assignment_items_one_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("buyer_records.id", ondelete="CASCADE"), index=True
    )
