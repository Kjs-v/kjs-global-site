"""Tunable settings from config/*.ini, applied live (no restart).

Secrets and per-environment values stay in .env (see __init__.py). Everything a person
may want to tune (batch sizes, rate limits, log levels, feature on/off)
lives in the repo-root config/ folder, one file per feature (chat.ini, leads.ini, ...).
A new feature gets its own file and class here; no tunable numbers as constants in the code.
Security limits (zip-bomb sizes, sign-in windows, redirect caps) stay in code on purpose:
a typo in an ini must never weaken a security check.

How to read a value:  cfg().assign.batch_size
Always call cfg() at the moment you need the value. Never copy it into a module-level
constant, or a changed file won't apply.

Order (highest wins): env var KJS__<SECTION>__<KEY>  ->  ini file  ->  default below.
Every few seconds cfg() checks the files' modified-times. On a change it re-reads and
validates every file on its own: a file with an invalid value keeps its old values (logs an
error naming the file and key) while the other files still apply.
"""

import configparser
import logging
import os
import re
import threading
import time
import typing
from pathlib import Path
from typing import Callable, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

log = logging.getLogger("app.config")

CONFIG_DIR = Path(os.environ.get("CONFIG_DIR") or Path(__file__).resolve().parents[4] / "config")
CHECK_EVERY_SECONDS = 3
ENV_PREFIX = "KJS__"
# Settings a KJS__ env var can't set (a whole table, only in its file): the env value is ignored and reported
NO_ENV = {("catalogue", "groups")}


# ---------- The shape of every file (types, ranges, defaults) ----------
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"  # 24-hour time like 09:30. A typo ("09.30") is refused, not used.


class AppIni(BaseModel):
    site_name: str = "KJS India"
    timezone: str = "Asia/Kolkata"
    lead_rate_per_hour: int = Field(5, ge=1)  # enquiries per IP per hour
    koko_rate_per_hour: int = Field(40, ge=1)  # chat messages per IP per hour
    lead_file_reads_per_hour: int = Field(60, ge=1)  # Excel / CSV files read into the lead form, per person
    login_failures_per_ip: int = Field(100, ge=1)  # wrong passwords per network per 15 min (all emails)
    signups_per_ip_per_hour: int = Field(30, ge=1)  # the office shares one address: go-live day
    # false = staff may log in before verifying their email (TEMPORARY, while Firebase's verify emails fail).
    # Admin approval still guards every new account, and an old account is never linked by email without
    # a verified email (that would let anyone take over e.g. the first admin).
    require_verified_email: bool = True
    # Off unless a file or KJS__APP__JOBS_ENABLED says on: a bad or missing app.ini falls back to the
    # defaults, and that must never switch the background jobs (ticket reminders, emails) on by itself (R91)
    jobs_enabled: bool = False
    jobs_interval_seconds: int = Field(60, ge=5)  # how often background checks run
    jobs_hours: str = Field("08:00-21:00", pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")  # IST, Mon-Sat
    job_timeout_seconds: int = Field(300, ge=30, le=1800)  # a stuck job is cancelled after this
    shift_start: str = Field(
        "09:30", pattern=HHMM
    )  # IST; check-in after shift_start + late_after_minutes = late
    shift_end: str = Field("18:30", pattern=HHMM)
    late_after_minutes: int = Field(15, ge=0)

    @field_validator("timezone")
    @classmethod
    def real_timezone(cls, v: str) -> str:
        # A misspelt name raises ZoneInfoNotFoundError (a KeyError, not a ValueError): turned into a
        # ValueError, so pydantic reports it like any bad value and the last good config is kept
        try:
            ZoneInfo(v)
        except Exception as e:
            raise ValueError(f"unknown time zone '{v}'") from e
        return v

    @model_validator(mode="after")
    def shift_order(self):
        if self.shift_start >= self.shift_end:
            raise ValueError("shift_start must be before shift_end")
        return self


class FeaturesIni(BaseModel):
    koko: bool = True
    partners: bool = True
    gated_actions: bool = True
    whatsapp_button: bool = True


class AssignIni(BaseModel):
    batch_size: int = Field(20, ge=1, le=500)
    max_batches_per_day: int = Field(3, ge=1)
    import_max_mb: int = Field(10, ge=1, le=25)  # one Excel / CSV file to auto-assign; nginx caps at 26 MB
    import_max_rows: int = Field(5000, ge=10, le=50000)
    work_start: str = Field("09:30", pattern=HHMM)
    work_end: str = Field("18:30", pattern=HHMM)
    take_back_days: int = Field(
        3, ge=1, le=30
    )  # working days a record may sit with no outcome, then back to pool
    no_reply_tries: int = Field(
        3, ge=1, le=10
    )  # "no reply" this many times: closed as no reply, not given again
    call_back_max_days: int = Field(30, ge=1, le=180)  # furthest call-back date, in days from today
    export_max_rows: int = Field(20000, ge=100, le=100000)  # most records in one Excel download

    @model_validator(mode="after")
    def work_order(self):
        if self.work_start >= self.work_end:
            raise ValueError("work_start must be before work_end")
        return self


class AlertsIni(BaseModel):
    thresholds: list[int] = Field(default_factory=lambda: [50, 85, 100])
    channels: list[str] = Field(default_factory=lambda: ["in_app", "email"])


class KokoIni(BaseModel):
    temperature: float = Field(0.3, ge=0, le=2)
    max_tokens: int = Field(700, ge=50, le=4000)
    daily_limit: int = Field(2000, ge=0, le=100000)  # AI calls per day for ALL visitors together (cost cap)
    prompt_products: int = Field(8, ge=1, le=30)  # products given to the AI per message
    card_products: int = Field(6, ge=1, le=20)  # products on the catalogue card
    prompt_limit: int = Field(8000, ge=2000, le=60000)  # characters of system prompt (about 2,000 tokens)
    timeout_seconds: int = Field(25, ge=5, le=55)  # whole AI call; nginx gives up at 60 s
    http_timeout_seconds: int = Field(20, ge=5, le=55)  # one HTTP request to the AI provider
    message_max: int = Field(2000, ge=200, le=10000)  # characters of one chat line (visitor or Koko)
    chat_max: int = Field(8000, ge=1000, le=60000)  # characters of the whole chat the AI may be sent
    history_lines: int = Field(12, ge=2, le=40)  # chat lines (newest) the AI is sent with each question
    transcript_lines: int = Field(40, ge=10, le=200)  # chat lines kept per conversation (Admin > Koko)
    request_lines: int = Field(60, ge=2, le=400)  # chat lines the widget may send in one request

    @model_validator(mode="after")
    def message_fits_chat(self):
        if self.message_max > self.chat_max:
            raise ValueError(
                "message_max must be at most chat_max (one line can't be longer than the whole chat)"
            )
        return self

    @model_validator(mode="after")
    def timeout_order(self):
        if self.http_timeout_seconds > self.timeout_seconds:
            raise ValueError("http_timeout_seconds must not be more than timeout_seconds")
        return self


LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LoggingIni(BaseModel):
    level: LogLevel = "INFO"  # a typo like "verbose" is refused; the last good config stays
    format: str = "pretty"  # pretty (dev) | json (staging, production)
    show_personal_data: bool = False  # true only on a dev machine
    levels: dict[str, LogLevel] = Field(default_factory=dict)  # [logging.levels] app.services.lead = DEBUG


class StorageIni(BaseModel):
    max_upload_mb: int = Field(25, ge=1, le=25)  # nginx caps uploads at 26 MB: raise both together
    allowed_types: list[str] = Field(
        default_factory=lambda: [
            "pdf",
            "png",
            "jpg",
            "jpeg",
            "webp",
            "xlsx",
            "xls",
            "docx",
            "doc",
            "csv",
            "txt",
            "zip",
            "pptx",
            "ppt",
            "gif",
            "heic",
            "mp4",
            "mov",
        ]
    )


class ComplaintsIni(BaseModel):
    developer_email: str = ""  # gets new complaints by email, once email is set up (not used yet)
    min_title_words: int = Field(3, ge=1, le=20)
    min_description_words: int = Field(15, ge=1, le=100)
    list_limit: int = Field(200, ge=50, le=2000)  # newest first on /admin/complaints (no paging yet)


class TicketsIni(BaseModel):
    """Safe limits for tickets (tickets.ini). What the super admin changes (words, lists, SLA hours, auto-assign,
    P1) is saved in the database from the Ticket settings page, not here."""

    min_title_words: int = Field(3, ge=1, le=20)
    min_description_words: int = Field(5, ge=1, le=100)
    page_size_max: int = Field(100, ge=10, le=500)  # most tickets one list request may ask for
    list_items_max: int = Field(30, ge=5, le=200)  # most items in one settings list (statuses, projects...)
    word_max: int = Field(
        40, ge=10, le=60
    )  # characters in a renamed word or a list item (the columns hold 60)
    reason_max: int = Field(500, ge=50, le=5000)  # characters in the "Why?" reason of a change
    body_max: int = Field(5000, ge=500, le=20000)  # characters in a comment or link-chat message
    comments_max: int = Field(500, ge=50, le=5000)  # newest comments shown on one ticket
    # The ticket panel's width, in parts of a hundred of the screen (phones always get the whole screen)
    panel_width: int = Field(70, ge=30, le=100)  # when it opens
    panel_width_min: int = Field(40, ge=30, le=100)  # the narrowest a person may drag it
    panel_width_max: int = Field(95, ge=30, le=100)  # the widest (the full-width button goes to all of it)

    @model_validator(mode="after")
    def _panel_widths_in_order(self) -> "TicketsIni":
        if not self.panel_width_min <= self.panel_width <= self.panel_width_max:
            raise ValueError("panel_width_min <= panel_width <= panel_width_max")
        return self


class ChatIni(BaseModel):
    send_per_minute: int = Field(30, ge=1, le=600)  # messages one person may send per minute
    page_max: int = Field(100, ge=10, le=500)  # most messages one request may ask for
    body_max: int = Field(4000, ge=100, le=20000)  # characters in one message


class LeadsIni(BaseModel):
    """Lead limits (leads.ini)."""

    file_max_mb: int = Field(10, ge=1, le=25)  # one Excel / CSV file read or imported; nginx caps at 26 MB
    file_preview_rows: int = Field(50, ge=1, le=500)  # rows shown to pick one lead from a file
    import_max_rows: int = Field(500, ge=1, le=5000)  # bulk import: each row becomes a lead
    employee_page_size: int = Field(200, ge=50, le=1000)  # leads per page on My day (own + unassigned)
    hub_page_size: int = Field(100, ge=20, le=500)  # rows per page on the leads page (plan E)
    assign_max: int = Field(500, ge=10, le=2000)  # most leads given in one go from the leads page
    download_max_rows: int = Field(20000, ge=100, le=100000)  # most rows in one Excel download
    # A typed-in lead that went to the buyer's colleague: its creator may add files (the visiting card picked in the
    # same form) for this many minutes after saving, never read them (one buyer, one person)
    creator_file_minutes: int = Field(30, ge=1, le=1440)


class AttendanceIni(BaseModel):
    max_shift_hours: int = Field(16, ge=8, le=24)  # longest believable shift (check-out after midnight)
    max_export_days: int = Field(366, ge=7, le=1100)  # longest date range for the Excel export


class WebsiteBuilderIni(BaseModel):
    """Admin > Website builder (website_builder.ini): the sections of each page and the client packs."""

    client_packs_max: int = Field(24, ge=1, le=60)  # packs that can be on at once (carousel + grid)
    pack_name_max: int = Field(60, ge=10, le=80)  # characters in a pack name (the column holds 80)


class RolesIni(BaseModel):
    """Settings > Roles (roles.ini, Part 3): limits for the roles the super admin makes."""

    roles_max: int = Field(20, ge=5, le=100)  # roles in all, the 5 starting ones included
    name_max: int = Field(40, ge=10, le=40)  # characters in a role name (the column holds 40)


class BreaksIni(BaseModel):
    click_wait_seconds: int = Field(5, ge=2, le=60)  # between starting and ending a break (a double tap)
    remind_minutes: int = Field(
        60, ge=10, le=240
    )  # (well under max_shift_hours) a break this long: remind the person
    manager_minutes: int = Field(
        90, ge=10, le=240
    )  # a break this long: tell the manager (admins if there is none)


class PeopleIni(BaseModel):
    """The Employees window on the attendance page (people.ini): the departments people are placed in, and how far
    ahead Upcoming birthdays looks. The top person (no manager) is in no department."""

    departments: list[str] = Field(default_factory=lambda: ["HR", "Sales", "Operations", "Accounts", "IT"])
    birthday_days: int = Field(30, ge=7, le=90)  # Upcoming birthdays: today and this many days ahead
    birthday_soon_days: int = Field(7, ge=1, le=30)  # within this many days a birthday card is highlighted
    name_max: int = Field(40, ge=10, le=80)  # characters in a department name (users.branch holds 80)

    @field_validator("departments")
    @classmethod
    def departments_ok(cls, v: list[str]) -> list[str]:
        # Trimmed, inner spaces squeezed; the same name twice (letter case, spaces don't count) is refused, never merged
        v = [
            " ".join(d.split()) for d in v if d.strip()
        ]  # "Quality  Control" = "Quality Control", never a second one
        if not v:
            raise ValueError("departments: give at least one department")
        lower = [d.lower() for d in v]
        twice = sorted({d for d in lower if lower.count(d) > 1})
        if twice:
            raise ValueError(f"departments: written twice (letter case doesn't count): {', '.join(twice)}")
        return v

    @model_validator(mode="after")
    def names_fit(self):
        long = [d for d in self.departments if len(d) > self.name_max]
        if long:
            raise ValueError(f"departments: longer than name_max ({self.name_max}): {', '.join(long)}")
        return self


class MonitoringLinkIni(BaseModel):
    """The link to the laptop-monitoring server (services/monitoring_link_service.py)."""

    feed_overlap_seconds: int = Field(60, ge=10, le=600)  # each poll reads this far back (repeats are fine)
    feed_max_rows: int = Field(2000, ge=100, le=10000)  # events per poll; the rest come on the next poll
    auto_out_grace_minutes: int = Field(
        60, ge=15, le=480
    )  # forgotten check-out: monitoring stops at shift end + this
    overtime_auto_out_hours: int = Field(
        4, ge=1, le=12
    )  # a check-in after shift end: monitoring stops this much later
    auto_out_notify_hours: int = Field(
        24, ge=1, le=168
    )  # an auto-out older than this is closed without a notice
    push_timeout_seconds: float = Field(
        3, ge=0.5, le=30
    )  # one push to the monitoring server (then the poll catches up)
    call_timeout_seconds: float = Field(5, ge=1, le=30)  # a monitoring page asking the monitoring server
    alerts_catchup_hours: int = Field(12, ge=1, le=72)  # missed alerts older than this ring no bell
    team_timeout_seconds: float = Field(
        15, ge=1, le=60
    )  # the same for Team today (it builds everyone's numbers)
    person_list_size: int = Field(50, ge=10, le=200)  # leads and tasks shown on One employee
    timeline_page_size: int = Field(10, ge=5, le=200)  # lines per page of One employee's timeline
    history_size: int = Field(30, ge=10, le=200)  # answered unlock requests shown on Laptops and alerts
    report_max_days: int = Field(92, ge=7, le=92)  # the monitoring server's own limit is 92
    team_page_size: int = Field(50, ge=10, le=200)  # people per page on Team today
    page_refresh_seconds: int = Field(
        60, ge=10, le=600
    )  # pages also reload this often (pushes reload them at once)
    stream_ping_seconds: int = Field(
        20, ge=5, le=60
    )  # keep-alive on the live stream (proxies close quiet ones)
    keep_events_days: int = Field(90, ge=31, le=730)  # the monitoring server reads at most 31 days back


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


class BoardsIni(BaseModel):
    max_days: int = Field(730, ge=30, le=1830)  # longest order (start to deadline); longer = slow day plan


class AnalyticsIni(BaseModel):
    attendance_days: int = Field(14, ge=7, le=90)  # attendance chart
    tasks_days: int = Field(30, ge=7, le=365)  # tasks done per person
    top_people: int = Field(15, ge=5, le=100)  # people shown in "tasks done"


BUTTON_NAME = r"^[a-z][a-z0-9_]{1,39}$"  # a tracked button's name: add_to_enquiry, whatsapp, ...


class SiteInsightsIni(BaseModel):
    """Website insights: what visitors view, search and click (no cookie, no IP; see site_insights_service)."""

    keep_days: int = Field(180, ge=30, le=730)  # older visitor events are deleted
    cleanup_every_hours: int = Field(6, ge=1, le=168)  # how often that delete runs
    default_days: int = Field(30, ge=1, le=365)  # range shown when the report opens (at most keep_days)
    day_choices: list[int] = Field(default_factory=lambda: [7, 30, 90])  # buttons above the report
    top_n: int = Field(10, ge=3, le=50)  # rows in each "top" list
    max_events_per_send: int = Field(20, ge=1, le=100)  # events in one request from a browser
    sends_per_minute_per_visit: int = Field(20, ge=5, le=600)  # one tab sends about 6 a minute
    sends_per_minute_per_network: int = Field(600, ge=30, le=10000)  # many visitors can share one network
    send_every_seconds: int = Field(10, ge=2, le=120)  # how often a browser sends what it collected
    search_pause_ms: int = Field(1500, ge=300, le=10000)  # typing pause before a search is recorded
    min_search_chars: int = Field(2, ge=1, le=10)  # shorter searches are not recorded
    # Buttons whose clicks are counted. A button is tagged data-track="<name>" on the website.
    buttons: list[str] = Field(
        default_factory=lambda: [
            # (add_to_enquiry and configurator went with the old site at go-live, D10; old clicks keep their labels)
            "spec_sheet",
            "price_sheet",
            "whatsapp",
            "call",
            "send_enquiry",
            "sample_quote",
        ]
    )
    # Website pages counted by their address. Product and category pages count when the product or category
    # exists. Any other address is saved as "other" (it could carry anything, like an email).
    pages: list[str] = Field(
        default_factory=lambda: ["/", "/products", "/categories", "/contact", "/partners", "/private-label"]
    )
    # Visitors whose browser name contains one of these words are robots and are not counted
    bot_words: list[str] = Field(
        default_factory=lambda: [
            "bot",
            "crawl",
            "spider",
            "slurp",
            "headless",
            "lighthouse",
            "preview",
            "curl",
            "wget",
            "python",
            "httpclient",
            "facebookexternalhit",
        ]
    )

    @field_validator("day_choices")
    @classmethod
    def day_choices_ok(cls, v: list[int]) -> list[int]:
        if not v or any(d < 1 or d > 730 for d in v):
            raise ValueError("day_choices must be 1 to 730 days each")
        return sorted(set(v))

    @field_validator("buttons")
    @classmethod
    def buttons_ok(cls, v: list[str]) -> list[str]:
        bad = [b for b in v if not re.match(BUTTON_NAME, b)]
        if bad or not v:
            raise ValueError(f"button names must be lowercase words joined by _ (bad: {bad})")
        return v

    @field_validator("pages")
    @classmethod
    def pages_ok(cls, v: list[str]) -> list[str]:
        bad = [p for p in v if not re.match(r"^/[a-z0-9\-/]*$", p)]
        if bad:
            raise ValueError(f"pages must be addresses like /contact (bad: {bad})")
        return [p.rstrip("/") or "/" for p in v]

    @model_validator(mode="after")
    def ranges_fit_keep_days(self):
        # A range longer than the days kept would show an error every time the report opens
        if self.default_days > self.keep_days:
            raise ValueError("default_days must be at most keep_days")
        if not any(d <= self.keep_days for d in self.day_choices):
            raise ValueError("at least one of day_choices must be at most keep_days")
        return self

    @field_validator("bot_words")
    @classmethod
    def bot_words_lower(cls, v: list[str]) -> list[str]:
        return [w.lower() for w in v]


SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")  # a category slug: lower-case words joined by "-"


class CatalogueIni(BaseModel):
    """Catalogue layout (catalogue.ini). [catalogue.groups]: a category shown inside another one.
    `confectionery = chocolate-bars, wafers` puts those two inside Confectionery: the API counts and lists
    them under it, hides them with it, and the website menu shows them in its dropdown. A new group needs no code.
    A missing [catalogue.groups] section keeps today's groups; an empty one means no groups at all."""

    model_config = ConfigDict(extra="forbid")

    groups: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "confectionery": ["chocolate-bars", "wafers", "biscuits", "marshmallow-cakes"]
        }
    )
    # A product's pack lists (blends, bulk sizes, pack kinds): characters per entry, entries per list
    pack_word_max: int = Field(default=40, ge=10, le=100)
    pack_words_max: int = Field(default=20, ge=1, le=100)

    @field_validator("groups", mode="before")
    @classmethod
    def split(cls, v):
        # Each line is "parent = child, child" (strings from the file): split, trim, drop empties. The file keeps
        # key case, so "Tea" and "tea" would be two lines for one group: refused, never silently merged.
        if not isinstance(v, dict):
            return v
        out: dict = {}
        for k, c in v.items():
            key = str(k).strip().lower()
            if key in out:
                raise ValueError(f"[catalogue.groups] {key} is written twice (letter case doesn't count)")
            kids = [x.strip().lower() for x in c.split(",") if x.strip()] if isinstance(c, str) else c
            for kid in kids:
                if kids.count(kid) > 1:
                    raise ValueError(f"[catalogue.groups] {kid} is twice in the {key} group")
            out[key] = kids
        return out

    @model_validator(mode="after")
    def valid_groups(self):
        seen: dict[str, str] = {}
        for parent, kids in self.groups.items():
            for slug in [parent, *kids]:
                if not SLUG.match(slug):
                    raise ValueError(
                        f"[catalogue.groups] {slug!r} is not a category slug (lower-case words joined by -)"
                    )
            if parent in kids:
                raise ValueError(f"[catalogue.groups] {parent} can't sit inside itself")
            for kid in kids:
                if kid in seen:
                    raise ValueError(f"[catalogue.groups] {kid} is in two groups ({seen[kid]} and {parent})")
                seen[kid] = parent
        for parent in self.groups:
            if parent in seen:
                raise ValueError(
                    f"[catalogue.groups] {parent} has its own group but also sits inside "
                    f"{seen[parent]}: one level only"
                )
        return self

    @property
    def parent_of(self) -> dict[str, str]:
        """child slug -> the slug of the category it sits inside."""
        return {kid: parent for parent, kids in self.groups.items() for kid in kids}


class SiteUiIni(BaseModel):
    """The website's look and motion (site_ui.ini). Only display settings: everything here is safe for browsers.
    (The old site's keys, from hero slides to the offer box's pop-ups and new_look, went at go-live, D10.)"""

    enabled: bool = True  # off = no ☀/☾ button and no glow (the website's extras)
    glow: bool = True  # soft pulse around the Ask Koko and WhatsApp buttons
    glow_seconds: int = Field(3, ge=1, le=10)  # seconds per pulse
    theme_toggle: bool = True  # ☀/☾ button in the header for a dark website
    dark_follows_system: bool = False  # true = dark website for visitors whose device is in dark mode
    # Admin > Website > Hero (the home page's numbers)
    hero_max_stats: int = Field(4, ge=1, le=6)  # numbers in the numbers section
    image_max_px: int = Field(1600, ge=400, le=4000)  # uploaded pictures: longest side after shrinking
    image_quality: int = Field(82, ge=40, le=95)  # JPEG/WebP quality after shrinking
    # Admin > Website > Partner logos and Pop-up activity
    partners_max: int = Field(12, ge=1, le=40)  # partner logos that can be on at once
    activity_max_age_days: int = Field(60, ge=1, le=365)  # older activity lines stop showing by themselves
    activity_public_max: int = Field(100, ge=5, le=500)  # lines the website loads at most
    # The pages (Dec 2026 redesign)
    products_page_size: int = Field(8, ge=4, le=48)  # products shown before "Show more"
    pack_carousel_seconds: int = Field(
        30, ge=5, le=120
    )  # home pack ring: seconds for RING_SLOTS (10) packs to pass
    featured_ring_seconds: int = Field(40, ge=5, le=120)  # products page featured ring: seconds per turn
    whatsapp_after_px: int = Field(300, ge=0, le=2000)  # the WhatsApp button shows after scrolling this far


MODULE_LEVELS = {"off": 0, "admin": 1, "on": 2}  # on = everyone, admin = admins only, off = nobody
ModuleLevel = Literal["on", "admin", "off"]
# area -> areas it needs, switched on at least as far (batches go only to staff who checked in)
# monitoring: the laptop agent runs only while someone is checked in, so it needs attendance
MODULE_NEEDS = {
    "batches": ("attendance",),
    "site_insights": ("analytics",),
    "monitoring": ("attendance",),  # insights: a tab on Reports
    "breaks": ("attendance",),
    "people": ("attendance",),
}  # people: in the attendance page's bar


class ModulesIni(BaseModel):
    """Portal areas released in phases. Leads, tasks, My day, profile, approvals, users and settings
    have no switch: they are always on."""

    model_config = ConfigDict(extra="forbid")  # a misspelt area is refused, never silently ignored

    batches: ModuleLevel = "on"  # My batches, Auto-assign
    order_boards: ModuleLevel = "on"  # order boards (employee + admin), their files and alerts
    attendance: ModuleLevel = "on"  # attendance, team attendance, holidays, leave, shifts, availability
    website_admin: ModuleLevel = "on"  # All Products, SEO & Partners, Manage KOKO
    analytics: ModuleLevel = "on"
    alerts: ModuleLevel = "on"
    audit: ModuleLevel = "on"
    chat: ModuleLevel = "on"  # Chat: channels, groups, direct messages (API and live connection)
    # Website insights tab on Reports; off = visitors are not recorded. Off when the line is missing, so a
    # modules.ini with analytics = off and no site_insights line stays valid (it needs analytics).
    site_insights: ModuleLevel = "off"
    # Laptop monitoring: the attendance feed for its server (and, later, its pages). Off when the line is missing.
    monitoring: ModuleLevel = "off"
    breaks: ModuleLevel = "off"  # starting a break (ending one always works). Off when the line is missing.
    # Admin > Website builder (page sections, client packs). Off when the line is missing. The public site still
    # reads its layout when off: it then gets the default order.
    website_builder: ModuleLevel = "off"
    roles: ModuleLevel = "on"  # Settings > Roles; on by default: people's access depends on roles
    people: ModuleLevel = "off"  # the Employees window on the attendance page. Off when the line is missing.
    tickets: ModuleLevel = "off"  # Tasks & Track (tickets) and Ticket settings. Off when the line is missing.

    @field_validator("*", mode="before")
    @classmethod
    def lower(cls, v):
        return v.strip().lower() if isinstance(v, str) else v  # "On" and " on" are fine

    @model_validator(mode="after")
    def needs(self):
        for area, needed in MODULE_NEEDS.items():
            for other in needed:
                mine, theirs = getattr(self, area), getattr(self, other)
                if MODULE_LEVELS[mine] > MODULE_LEVELS[theirs]:
                    raise ValueError(
                        f"{area} = {mine} needs {other} switched on at least as far, but {other} = {theirs}"
                    )
        return self


class PortalIni(BaseModel):
    """The staff portal's look (portal.ini). Display only: safe to send to the browser (/auth/me)."""

    # true = the new portal colours, sidebar and top bar (mine.md plan, Phase 1-2); false = today's look.
    # Off when the line is missing, so a broken file never switches the new look on by itself.
    new_look: bool = False
    # true = each person can pick light or dark colours on their Profile page (saved on their account);
    # false = everyone sees light. Off when the line is missing, like new_look.
    theme_toggle: bool = False


class Config(BaseModel):
    app: AppIni = AppIni()
    features: FeaturesIni = FeaturesIni()
    assign: AssignIni = AssignIni()
    alerts: AlertsIni = AlertsIni()
    koko: KokoIni = KokoIni()
    logging: LoggingIni = LoggingIni()
    storage: StorageIni = StorageIni()
    modules: ModulesIni = ModulesIni()
    complaints: ComplaintsIni = ComplaintsIni()
    tickets: TicketsIni = TicketsIni()
    chat: ChatIni = ChatIni()
    leads: LeadsIni = LeadsIni()
    attendance: AttendanceIni = AttendanceIni()
    notifications: NotificationsIni = NotificationsIni()
    boards: BoardsIni = BoardsIni()
    analytics: AnalyticsIni = AnalyticsIni()
    site_insights: SiteInsightsIni = SiteInsightsIni()
    site_ui: SiteUiIni = SiteUiIni()
    catalogue: CatalogueIni = CatalogueIni()
    website_builder: WebsiteBuilderIni = WebsiteBuilderIni()
    roles: RolesIni = RolesIni()
    monitoring_link: MonitoringLinkIni = MonitoringLinkIni()
    breaks: BreaksIni = BreaksIni()
    people: PeopleIni = PeopleIni()
    portal: PortalIni = PortalIni()

    # The values the rules below read, per file (_validate puts these back to their last good values when a
    # rule fails because one of these files is bad; a rule is never waived)
    RULE_FIELDS: typing.ClassVar[dict[str, list[str]]] = {
        "app": ["job_timeout_seconds"],
        "notifications": ["email_time_budget_seconds"],
    }
    RULE_SECTIONS: typing.ClassVar[set[str]] = set(RULE_FIELDS)

    @model_validator(mode="after")
    def job_timeout_covers_email_budget(self):
        # The jobs loop cancels a job at app.job_timeout_seconds; send_emails stops itself at its own budget.
        # A shorter timeout would cut a batch mid-send (rows stuck "sending", an email possibly sent twice).
        if self.app.job_timeout_seconds < self.notifications.email_time_budget_seconds + 30:
            raise ValueError(
                "app.ini job_timeout_seconds must be at least notifications.ini "
                "email_time_budget_seconds + 30"
            )
        return self


# file name -> section it fills
FILES = {name: f"{name}.ini" for name in Config.model_fields}


def _is_list(annotation) -> bool:
    """list[...] or an optional list (list[str] | None)."""
    if typing.get_origin(annotation) is list:
        return True
    return any(typing.get_origin(a) is list for a in typing.get_args(annotation))


def _list_fields() -> set[tuple[str, str]]:
    """(section, key) pairs written as a comma list in the ini ("a, b, c"): every field typed as a list.
    Per section, so a key with the same name in another file is never split by mistake."""
    return {
        (section, name)
        for section, model in Config.model_fields.items()
        for name, field in model.annotation.model_fields.items()
        if _is_list(field.annotation)
    }


LIST_FIELDS = _list_fields()


# ---------- Loading ----------
BROKEN = "__broken__"  # raw[BROKEN] = {section: reason}: files that could not even be read (syntax error)
FROM_ENV = "__from_env__"  # raw[FROM_ENV] = {section: {key: value}}: what the KJS__ env values set
FILE_ONLY = "__file_only__"  # raw[FILE_ONLY] = {section: {key: value}}: each file's own values, before env
FROM_PORTAL = "__from_portal__"  # raw[FROM_PORTAL] = {section: {key: value}}: values set in the portal

# Values set in the portal (Settings > Background jobs; table config_overrides), loaded by
# services/config_override_service.py. Order: default < ini file < portal < KJS__ env. Only the keys that service
# allows ever get here (single values, no secrets, no security limits, no rules between files).
_PORTAL: dict[str, dict[str, str]] = {}
_portal_version = 0
_portal_loaded = False  # the portal values were read at least once in this process


def portal_ready() -> bool:
    """False until the portal values were read once: anything that deletes data by a portal-tunable value (keep
    days) waits for it, else a restart could delete what the portal says to keep."""
    return _portal_loaded


def env_sets(section: str, key: str) -> bool:
    """A KJS__ env value sets this key (any letter case after the prefix, as _read_raw reads them)."""
    if (section, key) in NO_ENV:
        return False
    for name in os.environ:
        if name.startswith(ENV_PREFIX) and name[len(ENV_PREFIX) :].lower().split("__") == [section, key]:
            return True
    return False


def _same(value: object, written: str) -> bool:
    """The value in use is what the portal wrote ("15" and 15, "09:30" and "09:30")."""
    return str(value).strip().lower() == str(written).strip().lower()


def set_portal_values(values: dict[str, dict[str, str]]) -> None:
    """Replace the portal values (called after a save and every few seconds) and re-check the config now."""
    global _PORTAL, _portal_version, _portal_loaded
    _portal_loaded = True
    clean = {s: dict(v) for s, v in values.items() if v}
    if clean == _PORTAL:
        return
    _PORTAL = clean
    _portal_version += 1
    _store.load(force=True)


def portal_values() -> dict[str, dict[str, str]]:
    return {s: dict(v) for s, v in _PORTAL.items()}


def _read_raw() -> dict:
    """Read every ini file into {section: {key: value}} (strings), then apply env overrides.
    A file with a syntax error (a duplicate key, a line outside a [section]) is listed in raw[BROKEN]
    instead of stopping the read, so the other files still apply (R91)."""
    raw: dict[str, dict] = {}
    broken: dict[str, str] = {}
    for section, filename in FILES.items():
        path = CONFIG_DIR / filename
        values: dict = {}
        if path.exists():
            parser = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
            parser.optionxform = str  # keep key case (module names in [logging.levels])
            # Values are read inside the try too: ConfigParser checks % (interpolation) only when a value is
            # read, so "15%" would otherwise escape this handler and stop every file loading
            # utf-8-sig: a file saved "UTF-8 with BOM" (Windows Notepad) reads like plain UTF-8. A file in
            # another encoding (UnicodeDecodeError) is a broken file too, not a reason to drop every file.
            try:
                parser.read(path, encoding="utf-8-sig")
                if parser.has_section(section):
                    values.update(parser[section])
                if section == "logging" and parser.has_section("logging.levels"):
                    values["levels"] = dict(parser["logging.levels"])
                if section == "catalogue":
                    # A strict file: a misnamed groups section ([catalogue.group], [Catalogue.Groups]) would
                    # otherwise be skipped silently and today's groups would come back
                    other = [n for n in parser.sections() if n not in ("catalogue", "catalogue.groups")]
                    if other:
                        raise configparser.Error(
                            f"unknown section [{other[0]}] (allowed: [catalogue], [catalogue.groups])"
                        )
                    if parser.has_section("catalogue.groups"):
                        values["groups"] = dict(parser["catalogue.groups"])
            except (configparser.Error, UnicodeDecodeError) as e:
                broken[section] = f"config/{filename}: {e}"
                values = {}
        raw[section] = values

    # KJS__ASSIGN__BATCH_SIZE=30 overrides [assign] batch_size
    file_only = {
        s: dict(v) for s, v in raw.items()
    }  # each file's own values, before env (for _validate's fallback)
    from_portal = portal_values()  # on top of the files, under env
    for section, values in from_portal.items():
        if section in raw:
            raw[section].update(values)
    from_env: dict[str, dict] = {}
    for key, value in os.environ.items():
        if key.startswith(ENV_PREFIX):
            parts = key[len(ENV_PREFIX) :].lower().split("__")
            if len(parts) == 2 and parts[0] in raw and tuple(parts) not in NO_ENV:
                raw[parts[0]][parts[1]] = value
                from_env.setdefault(parts[0], {})[parts[1]] = value

    for layer in (raw, file_only, from_env):
        for section, k in LIST_FIELDS:
            values = layer.get(section, {})
            if isinstance(values.get(k), str):
                values[k] = [x.strip() for x in values[k].split(",") if x.strip()]
    if broken:
        raw[BROKEN] = broken
    raw[FROM_ENV] = from_env
    raw[FILE_ONLY] = file_only
    raw[FROM_PORTAL] = from_portal
    return raw


def _reason(e: ValidationError, section: str | None = None) -> str:
    """'config/assign.ini: 'batch_size' Input should be a valid integer' from the first error."""
    first = e.errors()[0]
    loc = list(first["loc"])
    if section is None and not loc:  # a rule between files (Config-level): name the files it reads
        return "config/" + " + ".join(FILES[s] for s in sorted(Config.RULE_SECTIONS)) + f": {first['msg']}"
    if section is None:
        section, loc = loc[0], loc[1:]
    where = f" '{loc[0]}'" if loc else ""  # a rule between two keys has no single key
    return f"config/{FILES.get(section, section)}:{where} {first['msg']}"


def _apply_one_by_one(model: type[BaseModel], values: dict, new: dict) -> dict:
    """Put each of `new` into `values` (in place) if the section stays valid with it; repeated until nothing
    more fits, so two values that only work together both get in. Returns the ones left out."""
    left = dict(new)
    changed = True
    while changed:
        changed = False
        for key, value in list(left.items()):
            try:
                model.model_validate({**values, key: value})
            except ValidationError:
                continue
            values[key] = value
            del left[key]
            changed = True
    return left


# What _validate kept for each file it could not apply as written (for the admin Settings page)
REFUSED: dict[str, str] = {}


def _validate(raw: dict, last: Config | None = None, strict: bool = False) -> Config:
    """Check every file. A bad file keeps its last good values (defaults on the first load) and is
    logged; the good files still apply (backlog R91: one bad key used to throw away EVERY file, so e.g.
    jobs_enabled went back on).
    strict=True (CI's check of the repo's own files): raise on the first bad file instead."""
    broken: dict[str, str] = raw.get(BROKEN, {})
    from_env: dict[str, dict] = raw.get(FROM_ENV, {})
    file_only: dict[str, dict] = raw.get(FILE_ONLY, {})
    from_portal: dict[str, dict] = raw.get(FROM_PORTAL, {})
    raw = {k: v for k, v in raw.items() if k not in (BROKEN, FROM_ENV, FILE_ONLY, FROM_PORTAL)}
    if strict and broken:
        raise ValueError(next(iter(broken.values())))
    if not broken:
        try:
            good = Config.model_validate(raw)
            if not strict:
                REFUSED.clear()  # every file is fine: none of them is refused any more
            return good
        except ValidationError as e:
            if strict:
                raise ValueError(_reason(e)) from e
    base = last or Config()
    kept = "its last good values" if last is not None else "the built-in defaults"

    def fallback(section: str) -> tuple[BaseModel, str]:
        """A bad section, and what was kept (for the log). The file on its own (defaults + the file, so a
        deleted key goes back to its default) if it is valid, else its last good values (defaults on the
        first load); then the KJS__ env values on top: all together if they fit, else one at a time, repeated
        until nothing more fits (so two values that only work together are not lost). A bad file is still all
        or nothing (a misspelt switch never half-applies); one bad env value never takes the good env values or
        a good file with it: a good file's jobs_enabled = false and KJS__APP__JOBS_ENABLED=false hold (R91)."""
        model = type(getattr(base, section))
        values, how = getattr(base, section).model_dump(), kept
        if section not in broken:
            try:
                values, how = model.model_validate(file_only.get(section, {})).model_dump(), "the file"
            except ValidationError:
                if last is None:
                    # First start: there are no last good values, and the defaults may switch on what the file
                    # keeps off (modules: chat, batches...). Its valid keys apply one by one instead; only the
                    # bad key keeps its default.
                    left = _apply_one_by_one(model, values, file_only.get(section, {}))
                    how = f"the file's valid keys (refused: {', '.join(sorted(left))})"
                # else: the file itself is bad: its last good values (logged above)
        env = dict(from_env.get(section, {}))
        portal = {k: v for k, v in from_portal.get(section, {}).items() if k not in env}
        try:
            return model.model_validate({**values, **portal, **env}), how + (
                " + its portal and KJS__ env values" if env or portal else ""
            )
        except ValidationError:
            pass
        # Env first (it beats the portal), then the portal values that still fit
        ignored = _apply_one_by_one(model, values, env)
        dropped = _apply_one_by_one(model, values, portal)
        how += f"; ignored env: {', '.join(sorted(ignored))}" if ignored else ""
        how += f"; portal values not used: {', '.join(sorted(dropped))}" if dropped else ""
        return model.model_validate(values), how

    sections, bad, bad_sections, hows = {}, [], set(), {}
    for section, field in Config.model_fields.items():
        if section in broken:
            bad.append((broken[section], section))
            bad_sections.add(section)
            sections[section], how = fallback(section)
            hows[section] = how
            continue
        try:
            sections[section] = field.annotation.model_validate(raw.get(section, {}))
        except ValidationError as e:
            bad.append((_reason(e, section), section))
            bad_sections.add(section)
            sections[section], how = fallback(section)
            hows[section] = how
    for reason, section in bad:
        log.error("config.invalid", extra={"reason": reason, "kept": hows.get(section, kept)})
    REFUSED.clear()
    REFUSED.update({s: hows.get(s, kept) for _, s in bad})
    try:
        return Config(**sections)
    except ValidationError as e:
        # A rule between two files fails. It is never waived (a too-short job timeout cuts an email batch
        # mid-send), and the files are never all thrown away either (on the first load that would bring back
        # every default, e.g. jobs_enabled = true: R91). Only the values the rule reads go back to their last
        # good ones (or the defaults), which met it; every other setting still applies.
        refused = [
            f"{FILES[s]} {k} = {getattr(sections[s], k)}"
            for s, keys in Config.RULE_FIELDS.items()
            for k in keys
            if getattr(sections[s], k) != getattr(getattr(base, s), k)
        ]
        safe = {
            s: sections[s].model_copy(update={k: getattr(getattr(base, s), k) for k in keys})
            for s, keys in Config.RULE_FIELDS.items()
        }
        try:
            new = Config(**{**sections, **safe})
        except ValidationError as e2:
            raise ValueError(
                _reason(e2)
            ) from e2  # can't happen with values that met the rule: keep the old config
        log.error(
            "config.invalid",
            extra={
                "reason": _reason(e),
                "refused": refused or "none",
                "kept": f"{kept} for the job timeout and email budget",
            },
        )
        return new


def env_problems() -> list[str]:
    """KJS__* environment values that are misspelt or out of range (backlog R97.iii). Checked at start-up
    and logged loudly; never stops the app (a bad value only keeps that file's last good values)."""
    problems = []
    sections: set[str] = set()
    for key in os.environ:
        if not key.startswith(ENV_PREFIX):
            continue
        parts = key[len(ENV_PREFIX) :].lower().split("__")
        model = Config.model_fields[parts[0]].annotation if parts[0] in Config.model_fields else None
        if len(parts) != 2 or model is None or (parts[1] not in model.model_fields and parts[0] != "modules"):
            problems.append(f"{key}: no such setting (misspelt?), ignored")
        elif tuple(parts) in NO_ENV:
            problems.append(f"{key}: this setting can only be set in config/{FILES[parts[0]]}, ignored")
        else:
            sections.add(parts[0])
    try:
        raw = _read_raw()
    except Exception as e:  # never stop the start over this check
        return problems + [f"config files could not be read: {e}"]
    file_only = raw.get(FILE_ONLY, {})
    for section in sorted(sections):
        model = Config.model_fields[section].annotation
        try:
            model.model_validate(raw.get(section, {}))
        except ValidationError as e:
            # Blame the env value only when the file on its own is fine (else the mistake is in the file)
            try:
                model.model_validate(file_only.get(section, {}))
                where = "a KJS__ env value is out of range or misspelt"
            except ValidationError:
                where = "the file itself is bad, see config.invalid"
            problems.append(f"{_reason(e, section)} ({where})")
    # The rule between files, when a KJS__ value feeds it (e.g. KJS__APP__JOB_TIMEOUT_SECONDS=60)
    if sections & Config.RULE_SECTIONS:
        try:
            Config.model_validate({k: v for k, v in raw.items() if not k.startswith("__")})
        except ValidationError as e:
            if not e.errors()[0]["loc"]:  # a Config-level rule, not one section's value
                problems.append(
                    f"{_reason(e)} (a KJS__ env value breaks this rule; the last good values are used)"
                )
    return problems


def _flatten(c: Config) -> dict[str, object]:
    return {f"{s}.{k}": v for s, sec in c.model_dump().items() for k, v in sec.items()}


class _Store:
    def __init__(self):
        self.config = Config()
        self.mtimes: dict[str, float] = {}
        self.checked_at = 0.0
        self.lock = (
            threading.RLock()
        )  # re-entrant: a log line written while loading calls cfg() again (logs.mask)
        self.listeners: list[Callable[[Config], None]] = []
        self.loaded_from_files = False
        self.portal_version = 0  # set_portal_values bumps it: a portal change reloads like a file change
        self.tried = False  # the files were read at least once (even if that try failed)

    def _current_mtimes(self) -> dict[str, float]:
        out = {}
        for f in FILES.values():
            try:
                out[f] = (CONFIG_DIR / f).stat().st_mtime
            except OSError:  # missing, or being replaced right now: treat as absent
                pass
        return out

    def load(self, force: bool = False) -> None:
        with self.lock:
            mtimes = self._current_mtimes()
            if (
                not force
                and mtimes == self.mtimes
                and self.loaded_from_files
                and self.portal_version == _portal_version
            ):
                return  # nothing changed since the last good load
            # With no good config yet, a failed load is tried again (on defaults jobs_enabled is true: never
            # settle for them quietly), but its error is logged only once per set of files
            repeat = not force and mtimes == self.mtimes and self.tried
            self.mtimes, self.tried, self.portal_version = mtimes, True, _portal_version
            try:
                new = _validate(_read_raw(), self.config if self.loaded_from_files else None)
            except ValueError as e:
                if not repeat:
                    log.error("config.invalid", extra={"reason": str(e)})
                return  # keep the last good config
            changed = {k: v for k, v in _flatten(new).items() if _flatten(self.config).get(k) != v}
            self.config, first = new, not self.loaded_from_files
            self.loaded_from_files = True
        for fn in self.listeners:
            try:  # a broken listener must never break cfg() for whoever called it
                fn(new)
            except Exception:
                log.exception("config.listener_failed")
        if changed and not first:
            log.info("config.reloaded", extra={"changed": changed})

    def get(self) -> Config:
        now = time.monotonic()
        if now - self.checked_at > CHECK_EVERY_SECONDS:
            self.checked_at = now
            self.load()
        return self.config


_store = _Store()


def cfg() -> Config:
    """The current tunable settings. Cheap: re-checks the files at most every few seconds."""
    return _store.get()


def on_reload(fn: Callable[[Config], None]) -> None:
    """Run fn(config) now and after every successful reload (e.g. to apply log levels)."""
    _store.listeners.append(fn)
    fn(cfg())


def reload_now() -> Config:
    """Force a re-read (tests, admin 'reload' button)."""
    _store.load(force=True)
    return _store.config


def public_config() -> dict:
    """Only values that are safe to show in a browser."""
    c = cfg()
    s = c.site_insights
    # The website's visitor tracker: off when the area is off (then nothing is sent at all)
    insights = {
        "on": c.modules.site_insights != "off",
        "send_every_seconds": s.send_every_seconds,
        "max_events_per_send": s.max_events_per_send,
        "search_pause_ms": s.search_pause_ms,
        "min_search_chars": s.min_search_chars,
        "buttons": s.buttons,
    }
    return {
        "site_name": c.app.site_name,
        "features": c.features.model_dump(),
        "insights": insights,
        "site_ui": c.site_ui.model_dump(),
    }  # display settings only (site_ui.ini)


def effective_with_sources() -> list[dict]:
    """Every tunable setting, its current value and where it came from (env / portal / ini / default).
    For the admin Settings page. Nothing here is secret (secrets live in .env, not ini)."""
    current = _flatten(cfg())
    defaults = _flatten(Config())
    in_files: set[str] = set()
    for section, filename in FILES.items():
        path = CONFIG_DIR / filename
        if path.exists():
            parser = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
            parser.optionxform = str
            try:
                parser.read(path, encoding="utf-8-sig")  # same reading as _read_raw
            except (configparser.Error, UnicodeDecodeError):
                continue
            if parser.has_section(section):
                in_files |= {f"{section}.{k}" for k in parser[section]}
            if section == "logging" and parser.has_section("logging.levels"):
                in_files.add("logging.levels")
            if section == "catalogue" and parser.has_section("catalogue.groups"):
                in_files.add("catalogue.groups")
    out = []
    for key, value in current.items():
        section, name = key.split(".", 1)
        env = f"{ENV_PREFIX}{section.upper()}__{name.upper()}"
        portal_value = _PORTAL.get(section, {}).get(name)
        source = (
            "env"
            if env_sets(section, name)
            else "portal"
            if portal_value is not None and _same(value, portal_value)  # in use; a refused one is not
            else "ini"
            if key in in_files
            else "default"
        )
        # The file (or an env value) of this section was refused at the last load: say what is used instead
        kept = REFUSED.get(section)  # read once: another thread may clear it meanwhile
        note = f"config/{FILES[section]} was refused; using {kept}" if kept else ""
        out.append(
            {
                "key": key,
                "value": value,
                "default": defaults.get(key),
                "source": source,
                "file": f"config/{FILES[section]}",
                "env_var": env,
                "note": note,
            }
        )
    return out
