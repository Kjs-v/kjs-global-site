"""What the changes KJS Bot can prepare have in common: the correction flag, words of the ticket lists, finding a
colleague by name."""

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.services import ticket_settings_service
from app.services.bot_action import Ask

NAMES_MAX = 5  # people named in "which one do you mean?"


def one_line(text: str) -> str:
    """Text someone else wrote, for a card: with its line breaks it could pass for a line of the card ("Checked by: HR")."""
    return " ".join(text.split())


class Change(BaseModel):
    """Lengths are loose here: prepare says in words what is too long."""

    correction: bool = Field(
        False,
        description="true only when this corrects the card shown just before; false for a new, separate request",
    )


LISTS = {"severity": "severities", "type": "types", "project": "projects"}


async def _ticket_words(db: AsyncSession, u: User) -> dict[str, list[str]]:
    s = await ticket_settings_service.get_settings(db)
    # Two items may be renamed to the same word: once in the list, or the AI could refuse it
    return {
        k: list(dict.fromkeys(s["terms"].get(x["key"], x["key"]) for x in s[name]))
        for k, name in LISTS.items()
    }


def _key(settings: dict, name: str, said: str) -> str | None:
    """The saved key of a word. The words on screen first: one may be renamed to what another is saved as."""
    want, terms = said.strip().casefold(), settings["terms"]
    keys = [x["key"] for x in settings[name]]
    shown = next((k for k in keys if terms.get(k, k).casefold() == want), None)
    return shown or next((k for k in keys if k.casefold() == want), None)


async def _person(db: AsyncSession, u: User, said: str) -> User | Ask | None:
    want = " ".join(said.split()).casefold()
    if not want:
        return None
    if want in ("me", "myself"):  # not their own name: a colleague may have the same one
        return u
    people = (await db.scalars(select(User).where(User.status == "active").order_by(User.name))).all()
    same = [p for p in people if p.name.casefold() == want]
    # Else every word said is the start of a word of the name: "asha" or "asha r" for Asha Rao
    found = same or [
        p
        for p in people
        if all(any(n.startswith(w) for n in p.name.casefold().split()) for w in want.split())
    ]
    if len(found) == 1:
        return found[0]
    if not found:
        return Ask(
            f"I can't find {said.strip()} among the staff. Who should get it?", "Asked who: name not found."
        )
    # Two people with one name: only the page's own list can tell them apart
    names = list(dict.fromkeys(p.name for p in found))
    if len(names) == 1:
        text = f"There is more than one {names[0]}. Do it on its page to pick the right one."
        return Ask(text, "Two people have this name: must be done on the page.")
    more = ", ..." if len(names) > NAMES_MAX else ""
    return Ask(
        f"Which one: {', '.join(names[:NAMES_MAX])}{more}?", "Asked which person: several match the name."
    )
