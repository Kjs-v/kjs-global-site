"""The office TV screen (/screen): the shape of config/screen.ini.

Only how the screen runs (timings, checks, quiet hours). What it shows (pages, pop-ups, sales targets, people) is
saved by the super admin in Super admin > Manage dashboard (services/screen_settings_service.py), not here.
Pairing codes and their wrong-try limits are security limits: they live in the code, never in an ini (rule 11.iv).
"""

from pydantic import BaseModel, Field

from app.core.config.ini_attendance import HHMM

URL = r"^https?://[^\s;]+$"  # a full address; no spaces (a ; would start a note in the file)


class ScreenIni(BaseModel):
    refresh_seconds: int = Field(30, ge=10, le=300)  # the TV asks for new numbers this often
    popup_check_seconds: int = Field(10, ge=5, le=120)  # the TV asks for new pop-ups this often
    # numbers count up from 0 this long when a page shows (0 = no count-up)
    count_up_ms: int = Field(2000, ge=0, le=5000)
    # the server reuses a page's numbers this long (many TVs, one database read)
    cache_seconds: int = Field(15, ge=5, le=120)
    people_max: int = Field(40, ge=5, le=200)  # most people in the "Working on now" list
    chart_days: int = Field(
        14, ge=7, le=31
    )  # days in the per-day charts (new leads, tickets opened and closed)
    on_time_days: int = Field(7, ge=1, le=31)  # the Support page's on-time numbers count this many days back
    breach_soon_hours: int = Field(
        2, ge=1, le=24
    )  # "About to miss its time": tickets due within this many hours
    popup_max_age_minutes: int = Field(
        10, ge=1, le=60
    )  # a TV back after a while skips pop-ups older than this
    keep_events_days: int = Field(7, ge=1, le=90)  # pop-ups are deleted after this many days
    site_check_seconds: int = Field(60, ge=30, le=3600)  # the website and the portal are checked this often
    site_check_timeout_seconds: int = Field(10, ge=2, le=60)  # a check slower than this counts as a failure
    site_down_after: int = Field(2, ge=1, le=10)  # failed checks in a row before the "down" pop-up
    website_url: str = Field("https://www.kjsindia.com/", pattern=URL)
    portal_url: str = Field("https://www.kjsindia.com/api/health/ready", pattern=URL)
    night_from: str = Field("21:00", pattern=HHMM)  # the TV dims from this time (IST) ...
    night_to: str = Field("08:00", pattern=HHMM)  # ... until this time. The same time twice = never dims
    reload_at: str = Field("06:00", pattern=HHMM)  # the TV reloads the page once a day at this time (IST)
