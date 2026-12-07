from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class SiteSection(Base, TimestampMixin):
    """One section of a website page and its place (Admin > Website builder > Pages). Which sections a page CAN
    show is code (site_builder_service.PAGES: each is a component); the admin chooses the order and on/off."""

    __tablename__ = "site_sections"
    __table_args__ = (UniqueConstraint("page", "section", name="uq_site_sections_page_section"),)

    page: Mapped[str] = mapped_column(String(30))
    section: Mapped[str] = mapped_column(String(40))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ClientPack(Base, TimestampMixin):
    """A pack we make for a client (Nescafé Sunrise, Horlicks Jar...), shown in the home page carousel and the
    "Packs we make" grid (Admin > Website builder > Client packs). The photo is a public file of owner "website",
    folder "client-packs"; a pack without a live photo is not shown."""

    __tablename__ = "client_packs"

    name: Mapped[str] = mapped_column(String(80))
    client: Mapped[str] = mapped_column(String(60), default="")
    photo_file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    # Which product category it belongs to (0046). None = general: on the home ring whatever is on. A pack of a category
    # that is switched off isn't shown anywhere; a category page and the products page show their category's packs.
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
