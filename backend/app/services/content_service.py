"""Website content staff can change without a deploy: page text + SEO,
Koko's facts. Plus partner applications and Koko chat transcripts.

Texts: every key has a default here (so the site always works); a row in `site_texts`
overrides it. "Reset" deletes the row and the default comes back.
"""
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.rate_limit import lead_limiter
from app.models.content import KokoChat, PartnerApplication, SiteText
from app.models.user import User
from app.services import audit_service, notification_service

KOKO_FACTS_FILE = Path(__file__).parent.parent / "knowledge" / "kjs_facts.md"

# key -> (what it is, default). Public = shown to website visitors through /public/texts.
TEXTS: dict[str, tuple[str, str]] = {
    "home.hero_title": ("Home: big headline", "Trusted Co-Manufacturing Partner"),
    # Home texts follow the product catalogue (27 Oct): confectionery first, coffee and tea made to order
    "home.hero_text": ("Home: text under the headline",
                       "Chocolate bars, wafers, biscuits and marshmallow treats, made and packed for your brand. "
                       "Trusted by global leaders like Nestlé, Unilever, Mayora."),
    "seo.home.title": ("Home: page title (Google)",
                       "KJS India | Chocolate Bars, Wafers, Biscuits Manufacturer"),
    "seo.home.description": ("Home: description (Google)",
                             "Co-manufacturer of chocolate bars, wafers, biscuits and marshmallow treats, "
                             "plus coffee in stick packs. Private label, export, FSSC 22000 certified."),
    # Coffee-only versions: used while Coffee is the only category shown (Admin > Products > Categories)
    "coffee.home.hero_text": ("Coffee only: text under the headline",
                              "Agglomerated, spray-dried and freeze-dried instant coffee, made and packed for your "
                              "brand. Trusted by global leaders like Nestlé, Unilever, Mayora."),
    "coffee.seo.home.title": ("Coffee only: home page title (Google)",
                              "KJS India | Instant Coffee Manufacturing and Private Label"),
    "coffee.seo.home.description": ("Coffee only: home description (Google)",
                                    "Agglomerated, spray-dried and freeze-dried instant coffee and 3-in-1 premix in "
                                    "sticks, jars, tins, pouches or bulk. Private label, export, FSSC 22000."),
    "seo.products.title": ("Products: page title (Google)", "Products | KJS India"),
    "seo.products.description": ("Products: description (Google)",
                                 "Coffee, health drink and confectionery products for private label and export."),
    "contact.intro": ("Contact page: intro", "For brands, distributors, retailers and importers. Bulk and export orders."),
    "partners.intro": ("Partners page: intro",
                       "Sales agents, referral partners, freight forwarders and distributors: refer buyers to KJS India "
                       "and grow with us."),
    "koko.facts": ("Koko: facts it may use (everything else it won't claim)", ""),
}
PUBLIC_KEYS = [k for k in TEXTS if not k.startswith("koko.")]


def default(key: str) -> str:
    if key == "koko.facts":
        return KOKO_FACTS_FILE.read_text(encoding="utf-8")
    return TEXTS[key][1]


async def get_text(db: AsyncSession, key: str) -> str:
    row = await db.scalar(select(SiteText.value).where(SiteText.key == key))
    return row if row is not None else default(key)


async def texts(db: AsyncSession, keys: list[str]) -> dict[str, str]:
    rows = dict((await db.execute(select(SiteText.key, SiteText.value).where(SiteText.key.in_(keys)))).all())
    return {k: rows.get(k, default(k)) for k in keys}


async def all_texts_for_admin(db: AsyncSession) -> list[dict]:
    rows = dict((await db.execute(select(SiteText.key, SiteText.value))).all())
    return [{"key": k, "label": label, "value": rows.get(k, default(k)), "changed": k in rows}
            for k, (label, _) in TEXTS.items()]


async def set_text(db: AsyncSession, user: User, key: str, value: str | None) -> None:
    """value None = back to the default."""
    if key not in TEXTS:
        raise AppError(404, "not_found", "Unknown text.")
    row = await db.scalar(select(SiteText).where(SiteText.key == key))
    before = row.value if row else None
    if value is None:
        await db.execute(delete(SiteText).where(SiteText.key == key))
    elif row:
        row.value, row.updated_by = value, user.id
    else:
        db.add(SiteText(key=key, value=value, updated_by=user.id))
    audit_service.record(db, actor=user, action="text.changed" if value is not None else "text.reset",
                         entity_type="site_text", entity_id=key,
                         before={"value": (before or "")[:500]}, after={"value": (value or "")[:500]})
    await db.commit()


# ---------- Partner programme ----------
# What staff see for each saved partner type ("broker" is shown as "Referral partner"; the value stays)
PARTNER_LABELS = {"agent": "Sales agent", "broker": "Referral partner", "forwarder": "Freight forwarder",
                  "distributor": "Distributor", "other": "Other"}


async def apply_partner(db: AsyncSession, data, ip_hash: str | None, rate_key: str | None = None) -> None:
    if data.website:  # honeypot
        return
    if not cfg().features.partners:  # partner page switched off: the API is closed too (CR8)
        raise AppError(404, "feature_off", "Partner applications are closed right now.")
    lead_limiter.check(rate_key or ip_hash)
    p = PartnerApplication(name=data.name.strip(), company=data.company.strip(), partner_type=data.partner_type,
                           country=data.country.strip(), email=data.email, phone=data.phone.strip(),
                           message=data.message.strip(), status="new", ip_hash=ip_hash,
                           consent_at=datetime.now(timezone.utc))
    db.add(p)
    await db.flush()
    audit_service.record(db, actor=None, action="partner.applied", entity_type="partner", entity_id=p.id,
                         after={"type": p.partner_type, "country": p.country}, ip_hash=ip_hash)
    label = PARTNER_LABELS.get(p.partner_type, p.partner_type)
    notification_service.notify(db, await notification_service.users_with(db, "leads.view_all"), "partner.applied",
                                f"Partner application: {p.name} ({label}, {p.country})", p.message[:300],
                                "/admin/website")
    await db.commit()


async def list_partners(db: AsyncSession) -> list[dict]:
    rows = (await db.scalars(select(PartnerApplication).order_by(PartnerApplication.id.desc()).limit(200))).all()
    return [{"id": p.id, "name": p.name, "company": p.company, "partner_type": p.partner_type, "country": p.country,
             "email": p.email, "phone": p.phone, "message": p.message, "status": p.status, "created_at": p.created_at}
            for p in rows]


async def set_partner_status(db: AsyncSession, user: User, partner_id: int, status: str) -> None:
    p = await db.get(PartnerApplication, partner_id)
    if p is None:
        raise AppError(404, "not_found", "Application not found.")
    before = p.status
    p.status = status
    audit_service.record(db, actor=user, action="partner.status", entity_type="partner", entity_id=p.id,
                         before={"status": before}, after={"status": status})
    await db.commit()


# ---------- Koko transcripts ----------
# A chat id this long is a random secret the widget made (crypto.randomUUID): knowing it is the proof that the
# chat is yours, so a phone that changes network keeps its chat. Shorter ids (the old widget made ~20 weak
# characters) still need the same hashed IP as well. A security rule, not a tunable.
STRONG_CHAT_ID = 32


def _owns(row: KokoChat, chat_id: str, ip_hash: str | None) -> bool:
    if len(chat_id) >= STRONG_CHAT_ID:
        return True
    return ip_hash is not None and row.ip_hash == ip_hash


async def stored_chat(db: AsyncSession, chat_id: str, ip_hash: str | None) -> list[dict] | None:
    """This visitor's saved transcript, or None. What Koko really said comes from here, never from the
    browser (R71). Yours = a strong chat id, or a weak one from the same hashed IP (_owns)."""
    if not chat_id:
        return None
    row = await db.scalar(select(KokoChat).where(KokoChat.chat_id == chat_id))
    return list(row.messages) if row is not None and _owns(row, chat_id, ip_hash) else None


def is_retry_of(messages: list[dict], turn: str) -> bool:
    """The saved chat already ends with this turn's question and an answer: the same request sent again."""
    return bool(turn) and len(messages) >= 2 and messages[-1].get("role") == "assistant" \
        and messages[-2].get("role") == "user" and messages[-2].get("turn") == turn


async def append_chat(db: AsyncSession, chat_id: str, page: str, question: dict, reply: dict, suggested: bool,
                      ip_hash: str | None) -> None:
    """Add one question and Koko's reply to the saved transcript. The row is locked and the pair appended to
    what is there NOW, so two requests at the same moment both keep their turn. A repeated request of the same
    turn (its answer never reached the browser) replaces its own earlier pair instead of being saved twice;
    checked here under the lock, so a retry that overtakes the first request is caught too."""
    exists = await db.scalar(select(KokoChat.id).where(KokoChat.chat_id == chat_id))
    if exists is None:
        if len(chat_id) < STRONG_CHAT_ID and ip_hash is None:
            # A weak id with no IP: nobody could ever prove it is theirs, so it isn't saved (known: such a chat,
            # from a very old browser behind an IP-hiding proxy, has no transcript and its lead summary uses the
            # visitor's own lines only)
            return
        # Two first messages at the same moment: one creates the row, the other's insert is simply skipped
        # (chat_id is unique), never an error after the AI answer was already made
        await db.execute(pg_insert(KokoChat).values(chat_id=chat_id, page=page[:255], messages=[],
                                                    suggested_enquiry=False, ip_hash=ip_hash)
                         .on_conflict_do_nothing(index_elements=["chat_id"]))
    # Locked and read fresh from the database (populate_existing): the copy this session loaded before the
    # slow AI call may be out of date, and appending to it would drop a turn saved meanwhile
    row = await db.scalar(select(KokoChat).where(KokoChat.chat_id == chat_id).with_for_update()
                          .execution_options(populate_existing=True))
    if row is None or not _owns(row, chat_id, ip_hash):
        await db.rollback()
        return  # someone else's chat id: never touch another visitor's transcript
    messages = [m for m in (row.messages or []) if isinstance(m, dict)]
    if is_retry_of(messages, question.get("turn", "")):
        messages = messages[:-2]
    reply = {**reply, "content": str(reply.get("content", ""))[:cfg().koko.message_max]}  # saved within the limit
    row.messages = (messages + [question, reply])[-cfg().koko.transcript_lines:]
    row.suggested_enquiry = row.suggested_enquiry or suggested
    await db.commit()


async def save_chat(db: AsyncSession, chat_id: str, page: str, messages: list[dict], suggested: bool,
                    ip_hash: str | None) -> None:
    """Replace a whole transcript (seeding and tests only). The chat endpoint uses append_chat, which locks
    the row: replacing without the lock could drop a turn saved meanwhile."""
    row = await db.scalar(select(KokoChat).where(KokoChat.chat_id == chat_id))
    if row is not None and not _owns(row, chat_id, ip_hash):
        return  # someone else's chat id: never overwrite another visitor's transcript
    if row is None:
        row = KokoChat(chat_id=chat_id, page=page[:255], messages=[], suggested_enquiry=False, ip_hash=ip_hash)
        db.add(row)
    row.messages = messages[-40:]
    row.suggested_enquiry = row.suggested_enquiry or suggested
    await db.commit()


async def list_chats(db: AsyncSession, limit: int = 50) -> dict:
    rows = (await db.scalars(select(KokoChat).order_by(KokoChat.updated_at.desc()).limit(limit))).all()
    total = await db.scalar(select(func.count()).select_from(KokoChat))
    return {"total": total, "items": [{"id": c.id, "page": c.page, "messages": c.messages,
                                       "suggested_enquiry": c.suggested_enquiry, "updated_at": c.updated_at}
                                      for c in rows]}
