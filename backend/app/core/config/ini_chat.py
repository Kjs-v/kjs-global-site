"""The shape of config/chat.ini (KJS Chat). Kept apart from ini_models.py, which is on the file-size
allow-list and may not grow; Config there uses this class."""

from pydantic import BaseModel, Field


class ChatIni(BaseModel):
    send_per_minute: int = Field(30, ge=1, le=600)  # messages one person may send per minute
    page_max: int = Field(100, ge=10, le=500)  # most messages one request may ask for
    body_max: int = Field(4000, ge=100, le=20000)  # characters in one message
    # The chat page asks again who is online / on a break this often (live events cover most changes)
    presence_refresh_seconds: int = Field(60, ge=15, le=600)
    preview_chars: int = Field(80, ge=20, le=300)  # characters of the last message shown in the chat list
