"""Notifications: the bell in the portal header, plus an email copy.

notify() only adds rows to the current transaction (saved with the change that caused
them). The `send_emails` job sends the email copies afterwards, so a slow or broken mail
server never slows a click. WhatsApp copies come after Meta business verification.
"""

import asyncio
import logging
import re
import smtplib
import ssl
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg, portal_ready
from app.core.modules import link_for, visible
from app.core.permissions import effective_permissions
from app.jobs.runner import job
from app.models.chat import ChatMember, ChatMessage
from app.models.notification import Notification
from app.models.user import User

log = logging.getLogger(__name__)


def notify(
    db: AsyncSession,
    user_ids: set[int] | list[int],
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    *,
    email: bool = True,
) -> None:
    """email=False: the bell only (the daily summary: an email twice a day would be noise)."""
    title = " ".join(title.split())[:200]  # one line: titles become email subjects
    status = "pending" if email else "skipped"
    for uid in set(user_ids):
        db.add(Notification(user_id=uid, kind=kind, title=title, body=body, link=link, email_status=status))


async def users_with(db: AsyncSession, permission: str, area: str | None = None) -> list[int]:
    """Active staff who hold a permission (admins hold all) and see that portal area (None = any)."""
    users = (await db.scalars(select(User).where(User.status == "active"))).all()
    return [u.id for u in users if permission in effective_permissions(u) and visible(u, area)]


async def copy_to_admins(
    db: AsyncSession,
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    *,
    actor: int | None = None,
    told: set[int] | list[int] = (),
) -> None:
    """Team activity: admins see what employees are notified about. Say who it is about in the title. Bell only (no
    email, no pop-up). Not for whoever did it (actor) or is told anyway (told). Never for chats (backlog I16)."""
    if not cfg().notifications.admin_gets_all:
        return
    admins = set(
        (await db.scalars(select(User.id).where(User.role == "admin", User.status == "active"))).all()
    )
    title = " ".join(title.split())[:200]
    for uid in admins - set(told) - {actor}:
        db.add(
            Notification(
                user_id=uid,
                kind=kind,
                title=title,
                body=body,
                link=link,
                email_status="skipped",
                team_copy=True,
            )
        )


async def settle(db: AsyncSession, kind: str, link: str, done: str = "") -> None:
    """A request was decided: its bell goes for everyone who got it, and an email not sent yet is not sent (also one that
    send_emails has claimed: it looks again before each email, and before putting one back in the queue).
    done ("Approved by Asha"): the KJS Bot copies of it say so, and their buttons go (bot_service.py, B2)."""
    if done:
        await db.execute(
            update(ChatMessage)
            .where(
                ChatMessage.sender_id.is_(None),
                ChatMessage.meta["kind"].astext == kind,
                ChatMessage.meta["link"].astext == link,
            )
            .values(meta=ChatMessage.meta.op("||")(func.jsonb_build_object("done", done)))
        )
    this = (Notification.kind == kind, Notification.link == link)
    await db.execute(
        update(Notification)
        .where(*this, Notification.email_status.in_(("pending", "sending")))
        .values(email_status="skipped")
    )
    await db.execute(
        update(Notification)
        .where(*this, Notification.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )


async def names_of(db: AsyncSession, ids: set[int] | list[int]) -> str:
    """ "Asha, Ravi" for a copy's text."""
    return ", ".join((await db.scalars(select(User.name).where(User.id.in_(ids)).order_by(User.name))).all())


async def list_mine(
    db: AsyncSession, user: User, limit: int = 30, unread_only: bool = False, team: bool = False
) -> dict:
    """The bell. team: the admin's copies (Team activity) instead of their own, so neither pushes the other out."""
    if team and user.role != "admin":
        return {"unread": 0, "items": []}
    mine = (Notification.user_id == user.id, Notification.team_copy.is_(team))
    q = select(Notification).where(*mine)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = (await db.scalars(q.order_by(Notification.id.desc()).limit(limit))).all()
    unread = await db.scalar(
        select(func.count()).select_from(Notification).where(*mine, Notification.read_at.is_(None))
    )
    muted = await _muted_chats(db, user, rows)
    return {
        "unread": unread,
        "items": [
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": link_for(user, n.link),
                "read": n.read_at is not None,
                "created_at": n.created_at,
                # A mention from a chat you muted: in the bell as always, but no chime or shaking bell
                "quiet": n.kind == "chat.mention" and _chat_of(n.link) in muted,
            }
            for n in rows
        ],
    }


_CHAT_LINK = re.compile(r"[?&]c=(\d+)")


def _chat_of(link: str) -> int | None:
    """The chat a mention points to: its link is /employee/chat?c=<id> (chat_service._notify_mentions)."""
    m = _CHAT_LINK.search(link or "")
    return int(m.group(1)) if m else None


async def _muted_chats(db: AsyncSession, user: User, rows) -> set[int]:
    """Which of the chats these mentions come from this person has muted (as of now, not when it was sent)."""
    ids = {c for n in rows if n.kind == "chat.mention" and (c := _chat_of(n.link)) is not None}
    if not ids:
        return set()
    q = select(ChatMember.channel_id).where(
        ChatMember.user_id == user.id, ChatMember.channel_id.in_(ids), ChatMember.muted.is_(True)
    )
    return set((await db.scalars(q)).all())


async def mark_read(
    db: AsyncSession, user: User, ids: list[int] | None, team: bool = False, up_to: int | None = None
) -> None:
    """Without ids: all of that group (see list_mine), up to one id if given (one that came meanwhile stays)."""
    q = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    q = q.where(Notification.id.in_(ids)) if ids else q.where(Notification.team_copy.is_(team))
    if up_to is not None:
        q = q.where(Notification.id <= up_to)
    await db.execute(q.values(read_at=datetime.now(timezone.utc)))
    await db.commit()


# ---------- Email ----------
def email_on() -> bool:
    """Emails are switched on (alerts.ini channels) and there is a mail server to send them."""
    return "email" in cfg().alerts.channels and bool(settings.SMTP_HOST)


def _smtp_connect() -> smtplib.SMTP:
    """One logged-in connection, reused for the whole batch. The server's certificate IS checked
    (without a context, Python's starttls() would accept any certificate and hand our password to
    whoever answers)."""
    ctx = ssl.create_default_context()
    if settings.SMTP_PORT == 465:  # port 465 = TLS from the first byte
        s: smtplib.SMTP = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20, context=ctx)
    else:  # 587 / 25 = plain first, then STARTTLS
        s = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20)
        s.starttls(context=ctx)
    if settings.SMTP_USER:
        s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
    return s


def _message(to: str, subject: str, text: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, to, subject
    msg.set_content(text)
    return msg


def _close(conn: smtplib.SMTP | None) -> None:
    if conn is not None:
        try:
            conn.quit()
        except Exception:
            pass


# Tries, time per run and the stuck-email wait: config/notifications.ini
# Visitor text reaches staff inboxes from our own address, so say clearly that it isn't ours.
VISITOR_TEXT_NOTE = (
    "\n\n--\nThis alert may include text typed by a website visitor. "
    "Don't open links or attachments you didn't expect."
)


def typed_by_visitor(kind: str) -> bool:
    return kind.startswith(("lead.", "partner.", "staff."))


DELETE_BATCH = 5_000  # per run: a first clean-up after a long time off must not hold the table


@job("notification_copies_purge", any_time=True)
async def delete_old_copies(db: AsyncSession) -> dict:
    if not portal_ready():  # admin_copy_days may be changed in the portal: never delete on the file's value
        return {"skipped": "portal settings not read yet"}
    before = datetime.now(timezone.utc) - timedelta(days=cfg().notifications.admin_copy_days)
    old = (
        select(Notification.id)
        .where(Notification.team_copy, Notification.created_at < before)
        .limit(DELETE_BATCH)
    )
    n = (await db.execute(delete(Notification).where(Notification.id.in_(old)))).rowcount
    await db.commit()
    return {"deleted": n}


async def _put_back(db: AsyncSession, n: Notification) -> None:
    """A claimed email goes back in the queue, unless settle() has cancelled it meanwhile."""
    await db.execute(
        update(Notification)
        .where(Notification.id == n.id, Notification.email_status == "sending")
        .values(email_status="pending"),
        execution_options={"synchronize_session": False},
    )
    await db.commit()


@job("send_emails", any_time=True)  # also at night and on Sundays: a lead shouldn't wait till Monday
async def send_emails(db: AsyncSession) -> dict:
    """Each email is saved as sent the moment it goes out (commit per email), so a crash or restart
    never sends the same email twice. A failed send is retried on the next runs, up to 3 tries."""
    n_cfg = cfg().notifications
    # Rows left in "sending" by a crash 15+ minutes ago (stuck_retry_minutes) go back in the queue.
    await db.execute(
        update(Notification)
        .where(
            Notification.email_status == "sending",
            Notification.updated_at
            < datetime.now(timezone.utc) - timedelta(minutes=n_cfg.stuck_retry_minutes),
        )
        .values(email_status="pending")
    )
    rows = (
        await db.execute(
            select(Notification, User)
            .join(User, User.id == Notification.user_id)
            .where(Notification.email_status == "pending")
            .order_by(Notification.id)
            .limit(50)
            .with_for_update(of=Notification, skip_locked=True)
        )
    ).all()
    sent = skipped = failed = 0
    on = email_on()
    for n, u in rows:  # claim the whole batch first, so nobody else picks these rows
        if on and u.notify_email and u.status == "active":
            n.email_status = "sending"
        else:
            n.email_status = "skipped"
            skipped += 1
    await db.commit()
    conn, started, server_down = None, time.monotonic(), False
    try:
        for n, u in rows:
            if n.email_status != "sending":
                continue
            if server_down or time.monotonic() - started > n_cfg.email_time_budget_seconds:
                await _put_back(db, n)  # not tried: back in the queue for the next run
                continue
            if conn is None:
                try:
                    conn = await asyncio.to_thread(_smtp_connect)
                except Exception as e:
                    # Can't reach or log in to the mail server: not this email's fault (CR10). It goes back
                    # in the queue WITHOUT using up an attempt, the rest of the batch too, and the next run
                    # tries again. (Counting it lost about one email every 3 minutes during an outage.)
                    server_down = True
                    await _put_back(db, n)
                    log.warning("email.server_down", extra={"reason": f"{type(e).__name__}: {str(e)[:200]}"})
                    continue
            now_status = await db.scalar(select(Notification.email_status).where(Notification.id == n.id))
            await db.commit()  # no open transaction while the mail server takes its time
            if now_status != "sending":  # settled (or deleted) while this run was sending
                skipped += 1
                continue
            # no link to a portal area hidden from this person (config/modules.ini)
            link = f"\n\nOpen: {settings.PUBLIC_BASE_URL}{n.link}" if link_for(u, n.link) else ""
            note = VISITOR_TEXT_NOTE if typed_by_visitor(n.kind) else ""
            try:
                await asyncio.to_thread(
                    conn.send_message, _message(u.email, f"[KJS] {n.title}", f"{n.body}{link}{note}")
                )
                n.email_status = "sent"
                sent += 1
            except Exception as e:  # any error stays with this one email; the rest still go out
                _close(conn)
                conn = None  # the connection may be broken: open a fresh one for the next email
                n.email_attempts += 1
                n.email_status = "failed" if n.email_attempts >= n_cfg.email_attempts else "pending"
                failed += 1
                log.warning(
                    "email.failed",
                    extra={
                        "notification_id": n.id,
                        "attempt": n.email_attempts,
                        "reason": f"{type(e).__name__}: {str(e)[:200]}",
                    },
                )
            await db.commit()
    finally:
        await asyncio.to_thread(_close, conn)
    return {"sent": sent, "skipped": skipped, "failed": failed}
