"""The shape of config/chat.ini (KJS Chat). Kept apart from ini_models.py, which is on the file-size
allow-list and may not grow; Config there uses this class."""

from pydantic import BaseModel, Field, model_validator


class ChatIni(BaseModel):
    send_per_minute: int = Field(30, ge=1, le=600)  # messages one person may send per minute
    page_max: int = Field(100, ge=10, le=500)  # most messages one request may ask for
    body_max: int = Field(4000, ge=100, le=20000)  # characters in one message
    # The chat page asks again who is online / on a break this often (live events cover most changes)
    presence_refresh_seconds: int = Field(60, ge=15, le=600)
    preview_chars: int = Field(80, ge=20, le=300)  # characters of the last message shown in the chat list
    # "Vineet is typing…": the page tells the server at most once per typing_send_seconds while someone types,
    # and the others hide it typing_show_seconds after the last signal (so it must be the longer of the two)
    typing_send_seconds: int = Field(3, ge=1, le=10)
    typing_show_seconds: int = Field(6, ge=2, le=30)
    reactions_per_minute: int = Field(60, ge=5, le=600)  # reactions one person may add or remove per minute
    reaction_kinds_max: int = Field(20, ge=1, le=50)  # different emojis on one message
    files_per_message: int = Field(10, ge=1, le=20)  # files sent with one message (size: storage.ini)

    @model_validator(mode="after")
    def typing_shows_longer_than_it_is_sent(self):
        if self.typing_show_seconds <= self.typing_send_seconds:
            raise ValueError("chat.ini typing_show_seconds must be more than typing_send_seconds")
        return self
