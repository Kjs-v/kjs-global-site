"""The staff portal's own pages: the shape of config/portal.ini and config/audit.ini.

Kept apart from ini_models.py (on the file-size allow-list, it may not grow); Config there uses these classes.
"""

from pydantic import BaseModel, Field


class AuditIni(BaseModel):
    page_size: int = Field(10, ge=5, le=100)  # log entries per page on the Activity log (/admin/audit)


class PortalIni(BaseModel):
    """The staff portal's look (portal.ini). Display only: safe to send to the browser (/auth/me)."""

    # true = the new portal colours, sidebar and top bar (mine.md plan, Phase 1-2); false = today's look.
    # Off when the line is missing, so a broken file never switches the new look on by itself.
    new_look: bool = False
    # true = each person can pick light or dark colours on their Profile page (saved on their account);
    # false = everyone sees light. Off when the line is missing, like new_look.
    theme_toggle: bool = False
