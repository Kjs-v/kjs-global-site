"""What KJS Bot's AI can choose (services/bot_ai.py): a lookup runs at once; a change only prepares a card, saved when
the person presses Confirm (bot_cards.py)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.user import User


@dataclass(frozen=True)
class Ask:
    """The change can't be prepared yet: `text` asks the person. `hint` is what the AI may know of it (text can hold
    names from our data)."""

    text: str
    hint: str


@dataclass(frozen=True)
class Card:
    title: str
    rows: list[
        tuple[str, str]
    ]  # what the person reads before pressing Confirm: everything that will be saved
    values: dict  # what is saved then (ids already looked up)


@dataclass(frozen=True)
class Action:
    description: str  # what the AI reads to choose it
    run: Callable[..., Awaitable[str]] | None = (
        None  # a lookup: (db, user, now), and the values of `takes` by name
    )
    area: str | None = None
    permission: str | None = None
    may: Callable[[User], bool] | None = None  # a rule that is more than one permission
    takes: type[BaseModel] | None = None  # the values the AI fills in; checked here again
    # A change instead of a lookup:
    prepare: Callable[..., Awaitable["Ask | Card"]] | None = None  # (db, user, values): nothing is saved
    save: Callable[..., Awaitable[tuple[str, str]]] | None = (
        None  # (db, user, values) -> (what was done, its link)
    )
    words: Callable[..., Awaitable[dict[str, list[str]]]] | None = (
        None  # (db, user): the allowed words per value
    )

    # (values) -> may it be done again after Confirm ("make it Low instead")? Not where that adds a second one
    again: Callable[[dict], bool] | None = None
    guided: bool = False  # the portal can also fill this form in step by step ("Show me")

    def allowed(self, u: User) -> bool:
        return (
            visible(u, self.area)
            and (self.permission is None or self.permission in effective_permissions(u))
            and (self.may is None or self.may(u))
        )
