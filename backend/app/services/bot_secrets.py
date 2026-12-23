"""What must not go to the AI a second time: passwords, PINs, OTPs, card, PAN and Aadhaar numbers a person typed.

The first time the AI does read them (it has to read the question). After that they are "(hidden)" in the old questions,
in the values of old cards and in the AI's own replies. The saved messages, cards and tickets stay as typed, so when
the AI copies "(hidden)" into a corrected card, unhide() puts the person's own text back."""

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatMessage

HIDDEN = "(hidden)"
LOOK_BACK = 20  # answers of the bot searched for the text behind "(hidden)"

_PASS = r"\b(?:passwords?|passcodes?|pwd)\b"
_NO = r"(?:(?:no|number|is)\b\W{0,3}){0,3}"
# What follows "password is" in ordinary talk: then it is no password
_STATE = (
    r"(?!\s*(?:not|no|still|now|very|too|expired|wrong|incorrect|invalid|missing|required|needed|locked|blocked|reset|"
    r"changed|forgotten|lost|same|the|being|working|asked|saved|also|only)\b)"
)


_SMALL = r"(?:(?:now|still|not|the|same|changed|reset|to)\s+){0,3}"  # "is now changed to Kjs@123"


def _listed(value: str) -> str:
    """The value, and more of them after a comma, "and" or "or"."""
    return rf"(?P<s>{value}(?:(?:\s*,\s*|\s+(?:and|or)\s+){value})*)"


def _after(key: str, value: str) -> list[str]:
    """The value straight after its word, or later in the sentence after "is", "to" or a colon."""
    v = _listed(value)
    return [
        rf"{key}\W{{0,3}}{_NO}{v}",
        rf"{key}[^\n.;]{{0,40}}?(?:\b(?:is|are|was|to|as)\b|[:=])\s*{_SMALL}{v}",
    ]


_WORDS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        # "password is tiger": whatever follows, up to the end of the sentence
        rf"(?:{_PASS}|\b(?:otps?|pin)\b)\s*(?:(?:is|are|was)\b|[:=]){_STATE}\s*(?P<s>(?=\S)(?:[^\n.;,]|[.;,](?=\S))+)",
        # "password Kjs@123", not "password reset": it has a digit or a sign
        *_after(_PASS, r"(?=[^\s,]*[\d@#$%&*_])[^\s,]{3,}"),
        *_after(r"\b(?:pins?(?!\s*code)|otps?(?:\s+code)?)\b", r"\d{4,8}\b"),
        *_after(r"\bpin\s*code\b", r"\d{4}\b"),  # six digits after "PIN code" are an area
        *_after(r"\bcvv\b", r"\d{3,4}\b"),
        r"\b(?P<s>[a-z]{5}\d{4}[a-z])\b",  # a PAN; inside a GST number it is the company's, and stays
        rf"\b(?:aadhaar|aadhar|adhaar|cards?)\b\W{{0,3}}{_NO}(?P<s>\d(?:[\s-]?\d){{11,18}})\b",
        r"(?<![\d+])(?P<s>\d{4}([ -])\d{4}\2\d{4}\2\d{4})(?!\d)",  # a card, in groups of four
    )
]
_BARE = re.compile(r"(?<![\d+])(?:\d{4}([ -])\d{4}\1\d{4}|\d{12}|\d{16})(?!\d)")

# Verhoeff, the check digit of an Aadhaar number: else three ticket numbers in a row would look like one
_D = [[(i + j) % 5 if j < 5 else (i + j) % 5 + 5 for j in range(10)] for i in range(5)] + [
    [(i - j) % 5 + 5 if j < 5 else (i - j) % 5 for j in range(10)] for i in range(5, 10)
]
_P = [list(range(10)), [1, 5, 7, 6, 2, 8, 3, 0, 9, 4]]
for _ in range(6):
    _P.append([_P[-1][_P[1][i]] for i in range(10)])


def _aadhaar(n: str) -> bool:
    if n[0] in "01" or re.match(r"91[6-9]", n):  # 91 98765 43210 is a phone
        return False
    c = 0
    for i, d in enumerate(reversed(n)):
        c = _D[c][_P[i % 8][int(d)]]
    return c == 0


def _card(n: str) -> bool:
    twice = [int(d) * (2 if i % 2 else 1) for i, d in enumerate(reversed(n))]
    return sum(x - 9 if x > 9 else x for x in twice) % 10 == 0


def _spans(text: str) -> list[tuple[int, int]]:
    found = [m.span("s") for p in _WORDS for m in p.finditer(text)]
    for m in _BARE.finditer(text):
        n = re.sub(r"\D", "", m[0])
        if (_card if len(n) == 16 else _aadhaar)(n):
            found.append(m.span())
    out: list[tuple[int, int]] = []
    for a, b in sorted(found):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


def secrets_in(text: str) -> list[str]:
    return [text[a:b] for a, b in _spans(text)]


def without_secrets(text: str) -> str:
    """Text of an earlier question as it goes to the AI again: "my PIN 4321" without the 4321."""
    for a, b in reversed(_spans(text)):
        text = text[:a] + HIDDEN + text[b:]
    return text


def hide(values: dict) -> dict:
    return {k: without_secrets(v) if isinstance(v, str) else v for k, v in values.items()}


def filled(new: str, old: str) -> str | None:
    """`new`, a copy the AI made of `old` with its secrets hidden, with them back in; None if it is not a copy."""
    secrets = secrets_in(old)
    if not secrets or new.count(HIDDEN) != len(secrets):
        return None
    for s in secrets:
        new = new.replace(HIDDEN, s, 1)
    return new


async def unhide(db: AsyncSession, chat_id: int, name: str, values: dict) -> dict | None:
    """The values of a change with the person's own text where the AI copied "(hidden)". None: it can't be found."""
    left = [k for k, v in values.items() if isinstance(v, str) and HIDDEN in v]
    if not left:
        return values
    metas = await db.scalars(
        select(ChatMessage.meta)
        .where(
            ChatMessage.channel_id == chat_id,
            ChatMessage.sender_id.is_(None),
            ChatMessage.meta["calls"].astext.is_not(None),
        )
        .order_by(ChatMessage.id.desc())
        .limit(LOOK_BACK)
    )
    olds = [args for meta in metas for n, args, *_ in meta["calls"] if n == name]
    out = dict(values)
    for k in left:
        texts = [o[k] for o in olds if isinstance(o.get(k), str) and HIDDEN not in o[k]]
        # The same text in any earlier card, else the newest card's, changed around the secret
        same = next((t for t in texts if without_secrets(t) == out[k]), None)
        text = same or (filled(out[k], texts[0]) if texts else None)
        if text is None:
            return None
        out[k] = text
    return out
