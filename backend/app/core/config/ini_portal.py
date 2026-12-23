"""The staff portal's own pages: the shape of config/portal.ini, config/audit.ini, config/notifications.ini and
config/bot.ini.

Kept apart from ini_models.py (on the file-size allow-list, it may not grow); Config there uses these classes.
"""

from pydantic import BaseModel, Field, field_validator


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
    # A half-filled portal form is kept in the browser this long, so it can be picked up again after leaving it
    # by mistake (frontend shared/lib/drafts.ts). Cleared on send, cancel and log out.
    draft_hours: int = Field(8, ge=1, le=72)


class NotificationsIni(BaseModel):
    email_attempts: int = Field(3, ge=1, le=10)  # tries before an email is marked failed
    email_time_budget_seconds: int = Field(
        120, ge=10, le=280
    )  # per run, so SLA and alert jobs aren't held up
    admin_gets_all: bool = True  # admins get a copy of employees' notifications (the bell's Team activity)
    admin_copy_days: int = Field(30, ge=7, le=365)  # such copies are deleted after this
    confirm_seconds: int = Field(
        5, ge=2, le=30
    )  # "Saved." and other confirmations go away after this (long ones a bit later)
    popup_max: int = Field(3, ge=0, le=5)  # pop-ups for new notifications on screen at once (0 = no pop-ups)
    popup_seconds: int = Field(8, ge=3, le=60)  # an ordinary pop-up goes away after this
    stuck_retry_minutes: int = Field(15, ge=5, le=1440)  # an email left "sending" by a crash is retried after
    error_repeat_minutes: int = Field(
        60, ge=5, le=1440
    )  # the same server error is told again only after this

    # Mentions (chat, ticket comments) get attention: a hidden tab still checks, a chime, a shaking bell
    hidden_check_seconds: int = Field(
        60, ge=0, le=600
    )  # a tab you don't look at checks this often (0 = never)
    mention_sound: bool = True  # a short chime when someone @mentions you (not from a chat you muted)
    bell_shake_seconds: int = Field(
        15, ge=0, le=300
    )  # the bell shakes this often until opened (0 = no shake)

    @field_validator("hidden_check_seconds")
    @classmethod
    def _not_faster_than_in_front(cls, v: int) -> int:
        if 0 < v < 30:
            raise ValueError(
                "hidden_check_seconds must be 0 (off) or 30 to 600: a hidden tab never checks more often than one in front"
            )
        return v

    @field_validator("bell_shake_seconds")
    @classmethod
    def _shake_not_too_often(cls, v: int) -> int:
        if 0 < v < 5:
            raise ValueError("bell_shake_seconds must be 0 (off) or 5 to 300")
        return v


class BotIni(BaseModel):
    """KJS Bot (bot.ini): every notification is also posted in the person's own KJS Bot chat (module `bot`)."""

    keep_days: int = Field(30, ge=7, le=730)  # everything in the bot chats older than this is deleted
    # Kinds that are not copied (a prefix ends in a dot): monitoring alerts are frequent, a chat mention is in its chat
    skip_kinds: str = "monitoring., chat.mention"
    # A notification older than this when the copy job first sees it is not copied (the switch was off for a while)
    max_age_hours: int = Field(24, ge=1, le=720)
    batch: int = Field(200, ge=10, le=2000)  # notifications copied per job run
    # AI (services/bot_ai.py, module `bot_ai`)
    ai_daily_per_person: int = Field(50, ge=1, le=1000)  # questions per person per India-time day
    ai_daily_total: int = Field(2000, ge=1, le=100_000)  # questions of everyone together per day
    ai_question_max: int = Field(1000, ge=100, le=4000)  # characters
    ai_history: int = Field(3, ge=0, le=10)  # earlier questions, with their replies, sent along
    ai_history_minutes: int = Field(60, ge=1, le=1440)  # and no older than this
    ai_max_tokens: int = Field(800, ge=100, le=4000)
    ai_instructions_max: int = Field(2000, ge=0, le=8000)  # characters, Super admin > Manage KJS Bot
    memory_max: int = Field(15, ge=0, le=50)  # notes KJS Bot keeps about one person (bot_memory.py)
    card_minutes: int = Field(30, ge=5, le=1440)  # a Confirm card can be used this long
    ai_timeout_seconds: int = Field(20, ge=5, le=50)  # nginx gives up after 60 s

    def skipped(self, kind: str) -> bool:
        parts = [p.strip() for p in self.skip_kinds.split(",") if p.strip()]
        return any(kind.startswith(p) if p.endswith(".") else kind == p for p in parts)
