"""The shape of config/announcements.ini: limits of announcements to all staff."""

from pydantic import BaseModel, Field


class AnnouncementsIni(BaseModel):
    title_max: int = Field(
        120, ge=20, le=180
    )  # (the column holds 200; the bell puts "Announcement: " before it)
    body_max: int = Field(4000, ge=200, le=20_000)
    daily_max: int = Field(10, ge=1, le=100)  # sent per India-time day, by everyone together
    page_size: int = Field(20, ge=5, le=100)  # past announcements shown at once
