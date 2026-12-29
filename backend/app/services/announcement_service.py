"""Announcements to all staff: one message to everyone active, by bell (and email), and who has read it.

- Sending saves the announcement, its people, their notifications and the audit row in one transaction. The emails go
  out afterwards (notification_service.send_emails). The email and the bell carry only the title and a link: "read"
  means opened in the portal.
- Never sent twice: the page makes one send_key per message, and a second send with it answers with the first one.
- Results: a sender sees their own announcements, the super admin all of them.
"""

import zlib
from datetime import datetime, timezone

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, to_utc
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.announcement import Announcement, AnnouncementPerson
from app.models.notification import Notification
from app.models.user import User
from app.services import audit_service, notification_service, role_service

SEND = "announcements.send"
AREA = "announcements"
PAGE = "/employee/announcements"
NOTICE = "announcement.new"  # the notification's kind
ASK = {
    "read": "Please open it in the portal to read it.",
    "ack": 'Please open it in the portal and press "I have read this".',
}


async def _recipients(db: AsyncSession, sender: User) -> list[int]:
    """Every active person who can open it (with the switch on `admin`: admins only), except the sender."""
    users = (await db.scalars(select(User).where(User.status == "active", User.id != sender.id))).all()
    return [u.id for u in users if visible(u, AREA)]


def _text(value: str, field: str, longest: int) -> str:
    if not value:
        raise AppError(422, "empty", f"Please write the {field}.", {"field": field})
    if len(value) > longest:
        raise AppError(
            422, "too_long", f"Keep the {field} to {longest} characters or fewer.", {"field": field}
        )
    return value


async def send(
    db: AsyncSession, user: User, title: str, body: str, kind: str, email: bool, send_key: str
) -> dict:
    c = cfg().announcements
    title = _text(" ".join(title.replace("\x00", "").split()), "title", c.title_max)
    body = _text(body.replace("\x00", "").strip(), "message", c.body_max)
    # One at a time: two clicks at once, and the daily limit
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"announcements")})
    old = await db.scalar(select(Announcement).where(Announcement.send_key == send_key))
    if old is not None:
        if (old.sent_by, old.title, old.body, old.kind, old.email) == (user.id, title, body, kind, email):
            return await _one(db, old.id)
        raise AppError(
            409, "already_sent", "This was already sent, before your last change. Reload the page to see it."
        )
    today = to_utc(local_day(datetime.now(timezone.utc)), "00:00")
    if await db.scalar(select(func.count()).where(Announcement.created_at >= today)) >= c.daily_max:
        raise AppError(
            409, "daily_limit", f"No more than {c.daily_max} announcements a day. Please send it tomorrow."
        )
    people = await _recipients(db, user)
    if not people:
        raise AppError(409, "nobody", "There is nobody to send it to.")
    a = Announcement(title=title, body=body, kind=kind, email=email, sent_by=user.id, send_key=send_key)
    db.add(a)
    await db.flush()
    db.add_all([AnnouncementPerson(announcement_id=a.id, user_id=uid) for uid in people])
    notification_service.notify(
        db,
        people,
        NOTICE,
        f"Announcement: {title}",
        f"From {user.name}. {ASK[kind]}",
        f"{PAGE}/{a.id}",
        email=email,
    )
    audit_service.record(
        db,
        actor=user,
        action="announcement.sent",
        entity_type="announcement",
        entity_id=a.id,
        after={"title": title, "kind": kind, "email": email, "people": len(people)},
    )
    await db.commit()
    return await _one(db, a.id)


# ---------- For the sender ----------
def _rows():
    p = AnnouncementPerson
    return (
        select(Announcement, User.name, func.count(p.user_id), func.count(p.read_at), func.count(p.acked_at))
        .outerjoin(User, User.id == Announcement.sent_by)
        .outerjoin(p, p.announcement_id == Announcement.id)
        .group_by(Announcement.id, User.name)
    )


def _out(row) -> dict:
    a, sender, people, read, acked = row
    return {
        "id": a.id,
        "title": a.title,
        "kind": a.kind,
        "email": a.email,
        "sent_at": a.created_at,
        "sender": sender,
        "people": people,
        "read": read,
        "acked": acked,
    }


async def _one(db: AsyncSession, announcement_id: int) -> dict:
    return _out((await db.execute(_rows().where(Announcement.id == announcement_id))).one())


async def page(db: AsyncSession, user: User, before: int | None = None) -> dict:
    """The Announcements page: what the form needs, and the past ones, newest first."""
    c = cfg().announcements
    q = _rows().order_by(Announcement.id.desc()).limit(c.page_size + 1)
    if not role_service.is_super_admin(user):
        q = q.where(Announcement.sent_by == user.id)
    if before is not None:
        q = q.where(Announcement.id < before)
    rows = (await db.execute(q)).all()
    return {
        "title_max": c.title_max,
        "body_max": c.body_max,
        "people": len(await _recipients(db, user)),
        "email_works": notification_service.email_on(),
        "items": [_out(r) for r in rows[: c.page_size]],
        "more": len(rows) > c.page_size,
    }


def _not_found() -> AppError:
    return AppError(404, "not_found", "This announcement isn't available to you.")


def _may_see_results(user: User, a: Announcement) -> bool:
    return SEND in effective_permissions(user) and (a.sent_by == user.id or role_service.is_super_admin(user))


async def people(db: AsyncSession, user: User, announcement_id: int) -> list[dict]:
    """Who has read it and who has not: the ones still missing first."""
    a = await db.get(Announcement, announcement_id)
    if a is None or not _may_see_results(user, a):
        raise _not_found()
    p = AnnouncementPerson
    done = p.acked_at if a.kind == "ack" else p.read_at
    rows = await db.execute(
        select(User.id, User.name, p.read_at, p.acked_at)
        .join(p, p.user_id == User.id)
        .where(p.announcement_id == a.id)
        .order_by(done.is_not(None), func.lower(User.name), User.id)
    )
    return [{"id": i, "name": n, "read_at": r, "acked_at": k} for i, n, r, k in rows]


# ---------- For the people it was sent to ----------
async def _mine(db: AsyncSession, user: User, announcement_id: int) -> AnnouncementPerson | None:
    return await db.get(AnnouncementPerson, (announcement_id, user.id), populate_existing=True)


async def get(db: AsyncSession, user: User, announcement_id: int) -> dict:
    """The full message: for someone it was sent to, its sender and the super admin. Looking changes nothing."""
    a = await db.get(Announcement, announcement_id)
    mine = await _mine(db, user, announcement_id) if a is not None else None
    if a is None or (mine is None and not _may_see_results(user, a)):
        raise _not_found()
    return {
        "id": a.id,
        "title": a.title,
        "body": a.body,
        "kind": a.kind,
        "sent_at": a.created_at,
        "sender": await db.scalar(select(User.name).where(User.id == a.sent_by)),
        "for_me": mine is not None,
        "read_at": mine.read_at if mine else None,
        "acked_at": mine.acked_at if mine else None,
    }


async def mark(db: AsyncSession, user: User, announcement_id: int, ack: bool = False) -> dict:
    """I opened it (or pressed "I have read this"). The first time counts; again changes nothing."""
    a = await db.get(Announcement, announcement_id)
    if a is None or await _mine(db, user, announcement_id) is None:
        raise _not_found()
    if ack and a.kind != "ack":
        raise AppError(409, "no_ack", "This announcement doesn't ask for an answer.")
    now = datetime.now(timezone.utc)
    p = AnnouncementPerson
    new = {"read_at": func.coalesce(p.read_at, now)}
    if ack:
        new["acked_at"] = func.coalesce(p.acked_at, now)
    await db.execute(
        update(p)
        .where(p.announcement_id == a.id, p.user_id == user.id)
        .values(new)
        .execution_options(synchronize_session=False)
    )
    # Its bell goes too (it may have been opened from the email or the KJS Bot chat)
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.kind == NOTICE,
            Notification.link == f"{PAGE}/{a.id}",
            Notification.read_at.is_(None),
        )
        .values(read_at=now)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return await get(db, user, announcement_id)
