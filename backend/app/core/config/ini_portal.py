"""The staff portal's own pages: the shape of config/portal.ini, config/audit.ini and config/bot.ini.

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


class BotIni(BaseModel):
    """KJS Bot (bot.ini): every notification is also posted in the person's own KJS Bot chat (module `bot`)."""

    keep_days: int = Field(90, ge=7, le=730)  # bot messages older than this are deleted
    # Kinds that are not copied (a prefix ends in a dot): monitoring alerts are frequent, a chat mention is in its chat
    skip_kinds: str = "monitoring., chat.mention"
    # A notification older than this when the copy job first sees it is not copied (the switch was off for a while)
    max_age_hours: int = Field(24, ge=1, le=720)
    batch: int = Field(200, ge=10, le=2000)  # notifications copied per job run

    def skipped(self, kind: str) -> bool:
        parts = [p.strip() for p in self.skip_kinds.split(",") if p.strip()]
        return any(kind.startswith(p) if p.endswith(".") else kind == p for p in parts)
