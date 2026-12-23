"""Job settings changed in the portal (plan B2, Settings > Background jobs). Needs `jobs.manage`.

Order: default < ini file < portal < KJS__ env. The same checks as the ini file (type, range, rules between two keys
of a file and between files); a value the server env sets can't be changed here (it would do nothing). Reset deletes
the portal value, so the file's value is back. Every change and reset goes in the audit log.

Only the keys below, per job: single values that tune that job. Never lists, secrets, security limits (rule 11.iv)
or values a rule between files reads (job timeout, email budget)."""

import asyncio
import logging
import zlib

from pydantic import ValidationError
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ini, ini_models
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.jobs import runner
from app.models.config_override import ConfigOverride
from app.models.user import User
from app.services import audit_service, bot_settings_service, protected_service

log = logging.getLogger(__name__)
REFRESH_SECONDS = 10  # other API processes pick up a portal change within this

JOB_KEYS: dict[str, list[tuple[str, str]]] = {
    "auto_assign": [
        ("assign", "batch_size"),
        ("assign", "max_batches_per_day"),
        ("assign", "work_start"),
        ("assign", "work_end"),
        ("assign", "take_back_days"),
    ],
    "send_emails": [("notifications", "email_attempts"), ("notifications", "stuck_retry_minutes")],
    "error_alerts": [("notifications", "error_repeat_minutes")],
    "notification_copies_purge": [("notifications", "admin_copy_days")],
    "break_reminders": [("breaks", "remind_minutes"), ("breaks", "manager_minutes")],
    "break_limit": [("breaks", "daily_limit_minutes"), ("breaks", "limit_grace_minutes")],
    "meeting_approval": [("meetings", "approval_after_minutes")],
    "meeting_mom_reminders": [("meetings", "mom_remind_hours")],
    "monitoring_auto_out": [
        ("monitoring_link", "auto_out_grace_minutes"),
        ("monitoring_link", "overtime_auto_out_hours"),
        ("monitoring_link", "auto_out_notify_hours"),
    ],
    "monitoring_events_purge": [("monitoring_link", "keep_events_days")],
    "monitoring_alerts_catchup": [("monitoring_link", "alerts_catchup_hours")],
    "site_events_cleanup": [("site_insights", "keep_days"), ("site_insights", "cleanup_every_hours")],
}
ALLOWED = {k for keys in JOB_KEYS.values() for k in keys}


def _field(section: str, key: str):
    return ini_models.Config.model_fields[section].annotation.model_fields[key]


def _bounds(section: str, key: str) -> dict:
    out: dict = {"type": _field(section, key).annotation.__name__}
    for m in _field(section, key).metadata:
        for name in ("ge", "gt", "le", "lt", "pattern"):
            if getattr(m, name, None) is not None:
                out[name] = getattr(m, name)
    return out


_load_lock = asyncio.Lock()  # read + apply as one step: an older read never lands after a newer one


async def load(db: AsyncSession | None = None) -> None:
    """Read the portal values and hand them to the config (only allowed keys: a stray row is ignored)."""

    async def _read(s: AsyncSession) -> dict:
        out: dict[str, dict[str, str]] = {}
        for r in (await s.scalars(select(ConfigOverride))).all():
            if (r.section, r.key) in ALLOWED:
                out.setdefault(r.section, {})[r.key] = r.value
        return out

    async with _load_lock:
        if db is not None:
            values = await _read(db)
        else:
            async with AsyncSessionLocal() as s:
                values = await _read(s)
        ini.set_portal_values(values)


loaded = asyncio.Event()  # set once the portal values were read at least once (jobs wait for it at start)


async def refresh_loop() -> None:
    """Every few seconds: the portal values, so every API process uses the same settings. Never ends on its own."""
    while True:
        try:
            await load()
            loaded.set()
        except Exception:
            log.exception("config_overrides.refresh_failed")
        try:
            await protected_service.load()  # the protected permissions list (plan F), same rhythm
        except Exception:
            log.exception("protected_permissions.refresh_failed")
        try:
            await bot_settings_service.load()  # KJS Bot paused, its instructions and limits, same rhythm
        except Exception:
            log.exception("bot_settings.refresh_failed")
        await asyncio.sleep(REFRESH_SECONDS)


def _keys_of(job: str) -> list[tuple[str, str]]:
    if job not in runner.JOBS:
        raise AppError(404, "not_found", "No background job by that name.")
    return JOB_KEYS.get(job, [])


def _split(job: str, setting: str) -> tuple[str, str]:
    section, _, key = setting.partition(".")
    if (section, key) not in _keys_of(job):
        raise AppError(404, "not_found", "This job has no setting by that name that can be changed here.")
    return section, key


async def list_for_job(db: AsyncSession, job: str) -> list[dict]:
    keys = _keys_of(job)
    sources = {r["key"]: r for r in ini.effective_with_sources()}
    portal = ini.portal_values()
    out = []
    for section, key in keys:
        r = sources[f"{section}.{key}"]
        out.append(
            {
                "setting": f"{section}.{key}",
                "value": r["value"],
                "default": r["default"],
                "source": r["source"],  # env | portal | ini | default
                "portal_value": portal.get(section, {}).get(key),
                "file": r["file"],
                "locked_by_env": r["source"] == "env",
                "note": r["note"],
                **_bounds(section, key),
            }
        )
    return out


def _file_ok(section: str) -> None:
    """While the file itself has a mistake, its last good values (which may hold an old portal value) are in use: a
    change or a Reset here would not do what the page says. Fix the file first."""
    raw = ini._read_raw()  # the file on its own (a clash with a portal value is fine: Reset is how to fix it)
    model = ini_models.Config.model_fields[section].annotation
    try:
        broken = section in raw.get(ini.BROKEN, {})
        if not broken:
            model.model_validate(raw.get(ini.FILE_ONLY, {}).get(section, {}))
    except ValidationError:
        broken = True
    if broken and ini.REFUSED.get(section):  # and really not in use (with the portal values it may be fine)
        raise AppError(
            409,
            "file_refused",
            f"config/{ini.FILES[section]} has a mistake and is not in use right now. Fix the file first.",
        )


async def _one_at_a_time(db: AsyncSession) -> None:
    """Lock (until this save commits), then read the saved portal values afresh: the check below then sees what
    another save has just stored, in this process or another."""
    # Wait at most 10 s for another save: a stuck one never freezes every later save (an error instead)
    await db.execute(text("SET LOCAL lock_timeout = '10s'"))
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"config_overrides")})
    await load(db)
    ini.reload_now()  # and the files as they are now (cfg() re-checks them only every few seconds)


def _check(section: str, key: str, value: str) -> str:
    """The same checks as the ini file: this key's type and range, the rules of its file, the rules between files."""
    current = ini.cfg()
    model = ini_models.Config.model_fields[section].annotation
    try:
        new_section = model.model_validate({**getattr(current, section).model_dump(), key: value})
    except ValidationError as e:
        raise AppError(422, "bad_value", ini._reason(e, section)) from e
    try:
        ini_models.Config(
            **{**{s: getattr(current, s) for s in ini_models.Config.model_fields}, section: new_section}
        )
    except ValidationError as e:
        raise AppError(422, "bad_value", ini._reason(e)) from e
    return str(getattr(new_section, key))  # its clean form: "017" is saved as "17"


def _check_reset(section: str, key: str) -> None:
    """Without this portal value, the file's value comes back: refused only when that is what breaks the other
    saved values (with it they fit, without it they don't). A clash that is there anyway is not this reset's."""
    raw = ini._read_raw()
    mine = ini.portal_values().get(section, {})
    rest = {k: v for k, v in mine.items() if k != key}
    file_vals = raw.get(ini.FILE_ONLY, {}).get(section, {})
    env_vals = raw.get(ini.FROM_ENV, {}).get(section, {})
    model = ini_models.Config.model_fields[section].annotation
    current = ini.cfg()

    def fits(portal: dict) -> ValidationError | None:
        try:
            new_section = model.model_validate({**file_vals, **portal, **env_vals})
            ini_models.Config(
                **{**{s: getattr(current, s) for s in ini_models.Config.model_fields}, section: new_section}
            )
        except ValidationError as e:
            return e
        return None

    without = fits(rest)
    if without is not None and fits(mine) is None:
        raise AppError(
            422,
            "reset_clash",
            f"Resetting this would clash with {', '.join(sorted(rest)) or 'the file'} "
            f"({ini._reason(without, section)}). Change or reset that first.",
        ) from without


async def set_value(db: AsyncSession, actor: User, job: str, setting: str, value: str) -> list[dict]:
    section, key = _split(job, setting)
    if ini.env_sets(section, key):
        raise AppError(
            409, "set_by_env", "The server's environment sets this one; a change here would do nothing."
        )
    value = value.strip()
    await _one_at_a_time(db)  # two saves at once (start and end time) are checked one after the other
    _file_ok(section)
    value = _check(section, key, value)
    before = ini.portal_values().get(section, {}).get(key)
    await db.execute(
        insert(ConfigOverride)
        .values(section=section, key=key, value=value, updated_by=actor.id)
        .on_conflict_do_update(
            index_elements=["section", "key"], set_={"value": value, "updated_by": actor.id}
        )
    )
    audit_service.record(
        db,
        actor=actor,
        action="config.portal_set",
        entity_type="config",
        entity_id=f"{section}.{key}",
        before={"portal_value": before, "in_use": str(getattr(getattr(ini.cfg(), section), key))},
        after={"portal_value": value},
    )
    await db.commit()
    await load(db)
    return await list_for_job(db, job)


async def reset(db: AsyncSession, actor: User, job: str, setting: str) -> list[dict]:
    section, key = _split(job, setting)
    await _one_at_a_time(db)
    _file_ok(section)
    _check_reset(section, key)
    before = ini.portal_values().get(section, {}).get(key)
    gone = (
        await db.execute(
            delete(ConfigOverride).where(ConfigOverride.section == section, ConfigOverride.key == key)
        )
    ).rowcount
    if gone:
        audit_service.record(
            db,
            actor=actor,
            action="config.portal_reset",
            entity_type="config",
            entity_id=f"{section}.{key}",
            before={"portal_value": before},
            after={"portal_value": None},
        )
    await db.commit()
    await load(db)
    return await list_for_job(db, job)
