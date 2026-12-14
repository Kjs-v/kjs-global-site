"""Activity log (/admin/audit) answers."""

from datetime import datetime

from pydantic import BaseModel


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor_label: str
    action: str
    entity_type: str
    entity_id: str | None
    after: dict | None

    model_config = {"from_attributes": True}


class AuditPageOut(BaseModel):
    rows: list[AuditOut]
    total: int  # all entries, for the page numbers
    page: int
    page_size: int  # config/audit.ini
