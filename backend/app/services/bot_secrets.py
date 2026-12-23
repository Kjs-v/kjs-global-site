"""What must not go to the AI a second time: passwords, PINs, OTPs, card, PAN and Aadhaar numbers a person typed.

The first time the AI does read them (it has to read the question). After that each is a label, [hidden-3fa9c1], in
the old questions, the values of old cards and the AI's own replies. The same secret always gets the same label, so when the AI
copies one into a card, unhide() puts exactly that text back. The saved messages, cards and tickets stay as typed.

A filter can't know every way to write a secret. A wrong guess costs little: the label comes back as the real text."""

import hashlib
import hmac
import re
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.chat import ChatMessage

# Also one the AI copied badly: cut off, in capitals, without its brackets
LABEL = re.compile(r"\[hidden-[^\]\s]{0,12}\]?|\bhidden-(?=[a-f]*\d)[0-9a-f]{4,8}\b\]?", re.IGNORECASE)
LOOK_BACK = 60  # messages searched for the text behind a label

_PASS = r"\b(?:passwords?|passcodes?|passwd|pwd|pw|pass(?=\s*(?:[:=]|is\b|hai\b)))\b"
_PIN = r"\b(?:(?:m|t|e|atm|upi|sim)?pins?(?!\s*code)|otps?)\b"
_THINGS = r"(?!\s+(?:(?:the|my|all)\s+)?(?:tickets?|orders?|leads?|messages?|chats?|items?|boards?)\b)"  # "pin orders above 5000"
_NUMBER_OF = (
    r"(?<!#)(?<!ticket )(?<!tickets )(?<!lead )(?<!leads )(?<!order )(?<!orders )"  # not "ticket 1234"
)
_NEAR = r"(?:[^\n.;,]|\.(?=\S)|(?<=\bno)\.){0,40}?"  # the same part of the sentence; the dot of kjs.in does not end it
# Has a digit or a sign, but is no ticket number, date or time
_ODD = (
    _NUMBER_OF
    + r"(?<![^\s:=(\"'/])(?![A-Za-z]{2,10}-\d{1,6}\b(?![^\s.,;)]))(?!\d{1,4}[-/.:]\d{1,2}(?:[-/.:]\d{1,4})?(?![^\s.,;)]))"
    r"(?!(?:#\d+|\d{1,3})(?![^\s.,;)]))(?=[^\s,;]*[\d@#$%&*_])[^\s,;]{3,}"
)
_DIGITS = _NUMBER_OF + r"(?<!\d)(?<!\b\d[-/])(?<!\b\d\d[-/])\d{4,9}\b(?![-/]\d\d?\b)"  # no part of a date
_IS = r"(?:\b(?:is|are|was|hai)\b|[:=])\s*"
_FILL = r"(?:(?:now|still|also|only|changed|reset|set|same|the|to|as)\s+){0,3}"
# After "password is": ordinary talk about it, not the password
_STATE = (
    r"(?:not|no|now|still|very|too|also|only|a|an|the|to|as|by|on|in|for|same|changed|reset|set|expired|expiring|wrong|incorrect|"
    r"invalid|missing|required|needed|locked|blocked|forgotten|lost|being|working|asked|saved|shown|visible|"
    r"hidden|delayed|coming|sent|accepted|rejected|weak|strong|empty|ok|okay|fine|old|new|different|stored|shared)\b"
)


def _many(value: str) -> str:
    """The value, and more of them after a comma, "and" or "or"."""
    return rf"(?P<s>{value}(?:(?:\s*[,/]\s*|\s+(?:and|or)\s+){value})*)"


_WORDS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        # "password is tiger": all of that part of the sentence, unless it only tells how the password is
        rf"{_PASS}\s*{_IS}{_FILL}(?!{_STATE})(?P<s>(?=\S)(?:[^\n.;,]|[.;,](?=\S))+)",
        # "OTP is AB12CD", "PIN: 43 21"
        rf"{_PIN}\s*{_IS}(?P<s>(?=[^\s,;]*\d)[^\s,;]+(?:[ \t-]\d{{1,8}}\b)*)",
        rf"{_PASS}{_NEAR}{_many(_ODD)}",  # "password for wifi Kjs@123", not "password reset"
        rf"{_PIN}{_THINGS}\s{{0,3}}{_NEAR}{_many(_DIGITS)}",
        rf"\bpin\s*code\b{_NEAR}{_many(_DIGITS.replace('{4,9}', '{4}'))}",  # six digits there are an area
        rf"\bcvv\b{_NEAR}(?P<s>\d{{3,4}})\b",
        # "4321 is my PIN"
        rf"(?P<s>{_ODD}|{_DIGITS})\s+(?:is|was|hai)\s+(?:(?:my|the|our|his|her)\s+)?(?:\w+\s+){{0,2}}?(?:{_PASS}|{_PIN})",
        r"\b(?P<s>[a-z]{5}\d{4}[a-z])\b",  # a PAN; inside a GST number it is the company's, and stays
        rf"\b(?:aadhaar|aadhar|adhaar|cards?)\b{_NEAR}(?P<s>\d(?:[\s-]?\d){{11,18}})\b",
        r"(?<![\d+])(?P<s>\d{4}([ -])\d{4}\2\d{4}\2\d{4})(?!\d)",  # a card, in groups of four
    )
]
_VALUE = re.compile(rf"{_ODD}|{_DIGITS}", re.IGNORECASE)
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


def _spans(text: str, known: Iterable[str] = ()) -> list[tuple[int, int]]:
    found = []
    for m in (m for p in _WORDS for m in p.finditer(text)):
        a, b = m.span("s")
        if LABEL.search(text[a:b]):  # hidden already; what stands beside it may not be
            found += [x.span() for x in _VALUE.finditer(text, a, b) if not LABEL.search(x[0])]
        else:
            found.append((a, b))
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
    taken = out + [m.span() for m in LABEL.finditer(text)]
    for secret in sorted((k for k in known if len(k) >= 4), key=len, reverse=True):
        for m in re.finditer(rf"(?<!\w){re.escape(secret)}(?!\w)", text):
            if all(m.end() <= a or m.start() >= b for a, b in taken):
                out.append(m.span())
                taken.append(m.span())
    return sorted(out)


def secrets_in(text: str) -> list[str]:
    return [text[a:b] for a, b in _spans(text)]


def known_in(texts: Iterable[str], calls: Iterable[dict]) -> set[str]:
    """Every secret of a talk: found once beside its word, it is hidden wherever it stands."""
    values = (v for args in calls for v in args.values() if isinstance(v, str))
    return {s for text in (*texts, *values) for s in secrets_in(text)}


def _label(secret: str) -> str:
    """Made with the server's key: a PIN can't be found by trying all of them."""
    key = settings.SECRET_KEY.encode()
    return f"[hidden-{hmac.new(key, b'bot-secret:' + secret.encode(), hashlib.sha256).hexdigest()[:6]}]"


def without_secrets(text: str, known: Iterable[str] = ()) -> str:
    """Text of an earlier question as it goes to the AI again: "my PIN 4321" with a label for the 4321."""
    for a, b in reversed(_spans(text, known)):
        text = text[:a] + _label(text[a:b]) + text[b:]
    return text


def hide(values: dict, known: Iterable[str] = ()) -> dict:
    return {k: without_secrets(v, known) if isinstance(v, str) else v for k, v in values.items()}


async def _own(db: AsyncSession, chat_id: int) -> dict[str, str]:
    """{label: the person's own text}, from the last messages of the chat."""
    rows = await db.execute(
        select(ChatMessage.body, ChatMessage.meta)
        .where(ChatMessage.channel_id == chat_id, ChatMessage.deleted_at.is_(None))
        .order_by(ChatMessage.id.desc())
        .limit(LOOK_BACK)
    )
    rows = rows.all()
    calls = [args for _, meta in rows for _, args, *_ in (meta or {}).get("calls", [])]
    return {_label(s): s for s in known_in((body for body, _ in rows), calls)}


def _back(text: str, own: dict[str, str]) -> str:
    return LABEL.sub(lambda m: own.get(f"[{m[0].strip('[]').lower()}]", m[0]), text)


async def unhide(db: AsyncSession, chat_id: int, values: dict) -> dict | None:
    """The values of a change with the person's own text for each label. None: one can't be found."""
    if not any(LABEL.search(v) for v in values.values() if isinstance(v, str)):
        return values
    own = await _own(db, chat_id)
    out = {k: _back(v, own) if isinstance(v, str) else v for k, v in values.items()}
    return None if any(LABEL.search(v) for v in out.values() if isinstance(v, str)) else out


async def for_person(chat_id: int, text: str) -> str:
    """The AI's own words with the person's text for the labels: to them a label means nothing."""
    if not LABEL.search(text):
        return text
    async with AsyncSessionLocal() as db:
        return LABEL.sub("...", _back(text, await _own(db, chat_id)))
