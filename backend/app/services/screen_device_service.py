"""TVs connected with a pairing code (no user account: see models/screen.py ScreenDevice).

1. The TV opens /screen and asks for a code (start): it gets a 6-character code to show and a secret cookie.
2. The super admin types the code and a name in Manage dashboard > TV devices (activate).
3. The TV, still asking (status), gets its own key once, as a cookie. Only the TV that holds the secret can.
4. The key opens the /screen numbers only. Switching the TV off refuses it at once.

The limits here are security limits, so they live in the code, never in an ini (rule 11.iv).
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.models.screen import ScreenDevice, ScreenPairing
from app.models.user import User
from app.services import audit_service

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no O/0 or I/1: easy to read off a TV across the room
CODE_LENGTH = 6
CODE_MINUTES = 10  # a code works this long
KEY_DAYS = (
    400  # the key cookie's life (the longest a browser keeps one); it is renewed while the TV is in use
)
SEEN_EVERY = timedelta(minutes=1)  # last seen (and the cookie renewal) is saved at most this often
NAME_MAX = 60
DEVICES_MAX = 50  # connected TVs at once (a safety stop, far above any office)
LIVE_MAX = 100  # codes waiting at once, from anywhere: nobody can fill the table
REPEAT = timedelta(minutes=2)  # the TV may pick its key up again this long (its first answer was lost)
DEVICE_COOKIE, PAIR_COOKIE = "kjs_screen", "kjs_screen_pair"
# New codes per network, wrong codes per super admin: 10 in 10 minutes each
start_limiter = RateLimiter(limit=lambda: 10, window_seconds=600)
wrong_code_limiter = RateLimiter(limit=lambda: 10, window_seconds=600)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def clean_code(code: str) -> str:
    """What the super admin typed, as stored: capitals, no spaces or dashes ("ab3 k-7q" -> "AB3K7Q")."""
    return "".join(c for c in code.upper() if c.isalnum())


async def start(db: AsyncSession, network: str | None) -> tuple[str, str, datetime]:
    """A new code for a TV: (code, secret, expires_at). `network`: the rate key of the caller's network (a whole
    IPv6 /64 counts once). Old codes are deleted on the way; too many live codes at once (from anywhere) are refused,
    so nobody can fill the table."""
    start_limiter.check(
        network or "unknown", "Too many new codes from this network. Wait 10 minutes and reload."
    )
    now = _now()
    await db.execute(delete(ScreenPairing).where(ScreenPairing.expires_at < now - timedelta(days=1)))
    waiting = and_(ScreenPairing.expires_at > now, ScreenPairing.device_id.is_(None))
    if (await db.scalar(select(func.count()).select_from(ScreenPairing).where(waiting))) >= LIVE_MAX:
        await db.commit()
        raise AppError(
            429, "too_many", "Too many TVs are waiting to be connected. Try again in a few minutes."
        )
    while True:  # two TVs never show the same live code
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        if not await db.scalar(select(ScreenPairing.id).where(waiting, ScreenPairing.code == code).limit(1)):
            break
    secret = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=CODE_MINUTES)
    db.add(ScreenPairing(code=code, secret_hash=_hash(secret), expires_at=expires))
    await db.commit()
    return code, secret, expires


async def status(db: AsyncSession, secret: str | None) -> tuple[str, str | None]:
    """The TV asks how its code is doing: ("waiting", None), ("expired", None) or ("ready", key). If that answer is
    lost, the same TV may ask again for REPEAT and gets a fresh key (the earlier one stops working)."""
    if not secret:
        return "expired", None
    p = await db.scalar(
        select(ScreenPairing).where(ScreenPairing.secret_hash == _hash(secret)).with_for_update()
    )
    now = _now()
    if p is None or (p.picked_up_at is not None and now - p.picked_up_at > REPEAT):
        return "expired", None  # unknown, or picked up a while ago: a code connects one TV once
    if p.device_id is None:
        return ("waiting" if p.expires_at > now else "expired"), None
    device = await db.scalar(select(ScreenDevice).where(ScreenDevice.id == p.device_id).with_for_update())
    if device is None or device.revoked_at is not None or device.last_seen_at is not None:
        return "expired", None  # switched off, or the TV already used its key (no second key for anyone)
    p.picked_up_at = p.picked_up_at or now
    key = secrets.token_urlsafe(32)
    device.key_hash = _hash(key)
    await db.commit()
    return "ready", key


def _name(name: str) -> str:
    text = " ".join(name.replace("\x00", "").split())
    if not text:
        raise AppError(422, "bad_name", "Give the TV a name, like Sales floor.", {"name": "needed"})
    if len(text) > NAME_MAX:
        raise AppError(422, "bad_name", f"A TV name is at most {NAME_MAX} characters.", {"name": "too long"})
    return text


def _out(d: ScreenDevice) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "connected": d.last_seen_at is not None,  # false: activated, the TV hasn't used its key yet
        "created_at": d.created_at,
        "last_seen_at": d.last_seen_at,
        "switched_off_at": d.revoked_at,
    }


async def activate(db: AsyncSession, user: User, code: str, name: str) -> dict:
    """The super admin connects the TV showing `code`. A wrong or expired code counts towards the limit."""
    key = f"user:{user.id}"
    if wrong_code_limiter.blocked(key):  # only wrong codes count (hit below), never a right one
        raise AppError(
            429, "too_many", "Too many wrong codes. Wait 10 minutes, then try the code on the TV again."
        )
    name = _name(name)
    p = await db.scalar(
        select(ScreenPairing)
        .where(
            ScreenPairing.code == clean_code(code),
            ScreenPairing.device_id.is_(None),
            ScreenPairing.expires_at > _now(),
        )
        .with_for_update()
    )
    if p is None:
        wrong_code_limiter.hit(key)
        raise AppError(404, "wrong_code", "That code is wrong or has expired. Check the code on the TV.")
    live = await db.scalars(select(ScreenDevice.id).where(ScreenDevice.revoked_at.is_(None)))
    if len(live.all()) >= DEVICES_MAX:
        raise AppError(
            409, "too_many_tvs", f"At most {DEVICES_MAX} TVs at once. Switch an old one off first."
        )
    device = ScreenDevice(name=name, created_by=user.id)
    db.add(device)
    await db.flush()
    p.device_id = device.id
    audit_service.record(
        db,
        actor=user,
        action="screen_device.connect",
        entity_type="screen_device",
        entity_id=device.id,
        before=None,
        after={"name": name},
    )
    await db.commit()
    return _out(device)


async def list_devices(db: AsyncSession) -> list[dict]:
    rows = await db.scalars(
        select(ScreenDevice).order_by(ScreenDevice.revoked_at.is_not(None), ScreenDevice.id)
    )
    return [_out(d) for d in rows]


async def switch_off(db: AsyncSession, user: User, device_id: int) -> dict:
    """The TV's key stops working at once (the next request gets "not connected" and shows a new code)."""
    d = await db.scalar(select(ScreenDevice).where(ScreenDevice.id == device_id).with_for_update())
    if d is None:
        raise AppError(404, "not_found", "That TV is not on the list.")
    if d.revoked_at is None:
        d.revoked_at, d.revoked_by, d.key_hash = _now(), user.id, None
        audit_service.record(
            db,
            actor=user,
            action="screen_device.switch_off",
            entity_type="screen_device",
            entity_id=d.id,
            before={"name": d.name},
            after=None,
        )
        await db.commit()
    return _out(d)


async def by_key(db: AsyncSession, key: str) -> tuple[ScreenDevice | None, bool]:
    """(the connected TV with this key, renew = its last seen was just saved: renew the cookie too)."""
    d = await db.scalar(
        select(ScreenDevice).where(ScreenDevice.key_hash == _hash(key), ScreenDevice.revoked_at.is_(None))
    )
    if d is None:
        return None, False
    now = _now()
    if d.last_seen_at is None or now - d.last_seen_at >= SEEN_EVERY:
        d.last_seen_at = now
        await db.commit()
        return d, True
    return d, False
