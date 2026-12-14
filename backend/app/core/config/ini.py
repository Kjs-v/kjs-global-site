"""Tunable settings from config/*.ini, applied live (no restart).

Secrets and per-environment values stay in .env (see __init__.py). Everything a person
may want to tune (batch sizes, rate limits, log levels, feature on/off)
lives in the repo-root config/ folder, one file per feature (chat.ini, leads.ini, ...).
A new feature gets its own file and class here; no tunable numbers as constants in the code.
Security limits (zip-bomb sizes, sign-in windows, redirect caps) stay in code on purpose:
a typo in an ini must never weaken a security check.

How to read a value:  cfg().assign.batch_size
Always call cfg() at the moment you need the value. Never copy it into a module-level
constant, or a changed file won't apply.

Order (highest wins): env var KJS__<SECTION>__<KEY>  ->  ini file  ->  default below.
Every few seconds cfg() checks the files' modified-times. On a change it re-reads and
validates every file on its own: a file with an invalid value keeps its old values (logs an
error naming the file and key) while the other files still apply.
"""

import configparser
import logging
import os
import threading
import time
import typing
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, ValidationError

from app.core.config.ini_models import Config

log = logging.getLogger("app.config")

CONFIG_DIR = Path(os.environ.get("CONFIG_DIR") or Path(__file__).resolve().parents[4] / "config")
CHECK_EVERY_SECONDS = 3
ENV_PREFIX = "KJS__"
# Settings a KJS__ env var can't set (a whole table, only in its file): the env value is ignored and reported
NO_ENV = {("catalogue", "groups")}


# file name -> section it fills
FILES = {name: f"{name}.ini" for name in Config.model_fields}


def _is_list(annotation) -> bool:
    """list[...] or an optional list (list[str] | None)."""
    if typing.get_origin(annotation) is list:
        return True
    return any(typing.get_origin(a) is list for a in typing.get_args(annotation))


def _list_fields() -> set[tuple[str, str]]:
    """(section, key) pairs written as a comma list in the ini ("a, b, c"): every field typed as a list.
    Per section, so a key with the same name in another file is never split by mistake."""
    return {
        (section, name)
        for section, model in Config.model_fields.items()
        for name, field in model.annotation.model_fields.items()
        if _is_list(field.annotation)
    }


LIST_FIELDS = _list_fields()


# ---------- Loading ----------
BROKEN = "__broken__"  # raw[BROKEN] = {section: reason}: files that could not even be read (syntax error)
FROM_ENV = "__from_env__"  # raw[FROM_ENV] = {section: {key: value}}: what the KJS__ env values set
FILE_ONLY = "__file_only__"  # raw[FILE_ONLY] = {section: {key: value}}: each file's own values, before env
FROM_PORTAL = "__from_portal__"  # raw[FROM_PORTAL] = {section: {key: value}}: values set in the portal

# Values set in the portal (Settings > Background jobs; table config_overrides), loaded by
# services/config_override_service.py. Order: default < ini file < portal < KJS__ env. Only the keys that service
# allows ever get here (single values, no secrets, no security limits, no rules between files).
_PORTAL: dict[str, dict[str, str]] = {}
_portal_version = 0
_portal_loaded = False  # the portal values were read at least once in this process


def portal_ready() -> bool:
    """False until the portal values were read once: anything that deletes data by a portal-tunable value (keep
    days) waits for it, else a restart could delete what the portal says to keep."""
    return _portal_loaded


def env_sets(section: str, key: str) -> bool:
    """A KJS__ env value sets this key (any letter case after the prefix, as _read_raw reads them)."""
    if (section, key) in NO_ENV:
        return False
    for name in os.environ:
        if name.startswith(ENV_PREFIX) and name[len(ENV_PREFIX) :].lower().split("__") == [section, key]:
            return True
    return False


def _same(value: object, written: str) -> bool:
    """The value in use is what the portal wrote ("15" and 15, "09:30" and "09:30")."""
    return str(value).strip().lower() == str(written).strip().lower()


def set_portal_values(values: dict[str, dict[str, str]]) -> None:
    """Replace the portal values (called after a save and every few seconds) and re-check the config now."""
    global _PORTAL, _portal_version, _portal_loaded
    _portal_loaded = True
    clean = {s: dict(v) for s, v in values.items() if v}
    if clean == _PORTAL:
        return
    _PORTAL = clean
    _portal_version += 1
    _store.load(force=True)


def portal_values() -> dict[str, dict[str, str]]:
    return {s: dict(v) for s, v in _PORTAL.items()}


def _read_raw() -> dict:
    """Read every ini file into {section: {key: value}} (strings), then apply env overrides.
    A file with a syntax error (a duplicate key, a line outside a [section]) is listed in raw[BROKEN]
    instead of stopping the read, so the other files still apply (R91)."""
    raw: dict[str, dict] = {}
    broken: dict[str, str] = {}
    for section, filename in FILES.items():
        path = CONFIG_DIR / filename
        values: dict = {}
        if path.exists():
            parser = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
            parser.optionxform = str  # keep key case (module names in [logging.levels])
            # Values are read inside the try too: ConfigParser checks % (interpolation) only when a value is
            # read, so "15%" would otherwise escape this handler and stop every file loading
            # utf-8-sig: a file saved "UTF-8 with BOM" (Windows Notepad) reads like plain UTF-8. A file in
            # another encoding (UnicodeDecodeError) is a broken file too, not a reason to drop every file.
            try:
                parser.read(path, encoding="utf-8-sig")
                if parser.has_section(section):
                    values.update(parser[section])
                if section == "logging" and parser.has_section("logging.levels"):
                    values["levels"] = dict(parser["logging.levels"])
                if section == "catalogue":
                    # A strict file: a misnamed groups section ([catalogue.group], [Catalogue.Groups]) would
                    # otherwise be skipped silently and today's groups would come back
                    other = [n for n in parser.sections() if n not in ("catalogue", "catalogue.groups")]
                    if other:
                        raise configparser.Error(
                            f"unknown section [{other[0]}] (allowed: [catalogue], [catalogue.groups])"
                        )
                    if parser.has_section("catalogue.groups"):
                        values["groups"] = dict(parser["catalogue.groups"])
            except (configparser.Error, UnicodeDecodeError) as e:
                broken[section] = f"config/{filename}: {e}"
                values = {}
        raw[section] = values

    # KJS__ASSIGN__BATCH_SIZE=30 overrides [assign] batch_size
    file_only = {
        s: dict(v) for s, v in raw.items()
    }  # each file's own values, before env (for _validate's fallback)
    from_portal = portal_values()  # on top of the files, under env
    for section, values in from_portal.items():
        if section in raw:
            raw[section].update(values)
    from_env: dict[str, dict] = {}
    for key, value in os.environ.items():
        if key.startswith(ENV_PREFIX):
            parts = key[len(ENV_PREFIX) :].lower().split("__")
            if len(parts) == 2 and parts[0] in raw and tuple(parts) not in NO_ENV:
                raw[parts[0]][parts[1]] = value
                from_env.setdefault(parts[0], {})[parts[1]] = value

    for layer in (raw, file_only, from_env):
        for section, k in LIST_FIELDS:
            values = layer.get(section, {})
            if isinstance(values.get(k), str):
                values[k] = [x.strip() for x in values[k].split(",") if x.strip()]
    if broken:
        raw[BROKEN] = broken
    raw[FROM_ENV] = from_env
    raw[FILE_ONLY] = file_only
    raw[FROM_PORTAL] = from_portal
    return raw


def _reason(e: ValidationError, section: str | None = None) -> str:
    """'config/assign.ini: 'batch_size' Input should be a valid integer' from the first error."""
    first = e.errors()[0]
    loc = list(first["loc"])
    if section is None and not loc:  # a rule between files (Config-level): name the files it reads
        return "config/" + " + ".join(FILES[s] for s in sorted(Config.RULE_SECTIONS)) + f": {first['msg']}"
    if section is None:
        section, loc = loc[0], loc[1:]
    where = f" '{loc[0]}'" if loc else ""  # a rule between two keys has no single key
    return f"config/{FILES.get(section, section)}:{where} {first['msg']}"


def _apply_one_by_one(model: type[BaseModel], values: dict, new: dict) -> dict:
    """Put each of `new` into `values` (in place) if the section stays valid with it; repeated until nothing
    more fits, so two values that only work together both get in. Returns the ones left out."""
    left = dict(new)
    changed = True
    while changed:
        changed = False
        for key, value in list(left.items()):
            try:
                model.model_validate({**values, key: value})
            except ValidationError:
                continue
            values[key] = value
            del left[key]
            changed = True
    return left


# What _validate kept for each file it could not apply as written (for the admin Settings page)
REFUSED: dict[str, str] = {}


def _validate(raw: dict, last: Config | None = None, strict: bool = False) -> Config:
    """Check every file. A bad file keeps its last good values (defaults on the first load) and is
    logged; the good files still apply (backlog R91: one bad key used to throw away EVERY file, so e.g.
    jobs_enabled went back on).
    strict=True (CI's check of the repo's own files): raise on the first bad file instead."""
    broken: dict[str, str] = raw.get(BROKEN, {})
    from_env: dict[str, dict] = raw.get(FROM_ENV, {})
    file_only: dict[str, dict] = raw.get(FILE_ONLY, {})
    from_portal: dict[str, dict] = raw.get(FROM_PORTAL, {})
    raw = {k: v for k, v in raw.items() if k not in (BROKEN, FROM_ENV, FILE_ONLY, FROM_PORTAL)}
    if strict and broken:
        raise ValueError(next(iter(broken.values())))
    if not broken:
        try:
            good = Config.model_validate(raw)
            if not strict:
                REFUSED.clear()  # every file is fine: none of them is refused any more
            return good
        except ValidationError as e:
            if strict:
                raise ValueError(_reason(e)) from e
    base = last or Config()
    kept = "its last good values" if last is not None else "the built-in defaults"

    def fallback(section: str) -> tuple[BaseModel, str]:
        """A bad section, and what was kept (for the log). The file on its own (defaults + the file, so a
        deleted key goes back to its default) if it is valid, else its last good values (defaults on the
        first load); then the KJS__ env values on top: all together if they fit, else one at a time, repeated
        until nothing more fits (so two values that only work together are not lost). A bad file is still all
        or nothing (a misspelt switch never half-applies); one bad env value never takes the good env values or
        a good file with it: a good file's jobs_enabled = false and KJS__APP__JOBS_ENABLED=false hold (R91)."""
        model = type(getattr(base, section))
        values, how = getattr(base, section).model_dump(), kept
        if section not in broken:
            try:
                values, how = model.model_validate(file_only.get(section, {})).model_dump(), "the file"
            except ValidationError:
                if last is None:
                    # First start: there are no last good values, and the defaults may switch on what the file
                    # keeps off (modules: chat, batches...). Its valid keys apply one by one instead; only the
                    # bad key keeps its default.
                    left = _apply_one_by_one(model, values, file_only.get(section, {}))
                    how = f"the file's valid keys (refused: {', '.join(sorted(left))})"
                # else: the file itself is bad: its last good values (logged above)
        env = dict(from_env.get(section, {}))
        portal = {k: v for k, v in from_portal.get(section, {}).items() if k not in env}
        try:
            return model.model_validate({**values, **portal, **env}), how + (
                " + its portal and KJS__ env values" if env or portal else ""
            )
        except ValidationError:
            pass
        # Env first (it beats the portal), then the portal values that still fit
        ignored = _apply_one_by_one(model, values, env)
        dropped = _apply_one_by_one(model, values, portal)
        how += f"; ignored env: {', '.join(sorted(ignored))}" if ignored else ""
        how += f"; portal values not used: {', '.join(sorted(dropped))}" if dropped else ""
        return model.model_validate(values), how

    sections, bad, bad_sections, hows = {}, [], set(), {}
    for section, field in Config.model_fields.items():
        if section in broken:
            bad.append((broken[section], section))
            bad_sections.add(section)
            sections[section], how = fallback(section)
            hows[section] = how
            continue
        try:
            sections[section] = field.annotation.model_validate(raw.get(section, {}))
        except ValidationError as e:
            bad.append((_reason(e, section), section))
            bad_sections.add(section)
            sections[section], how = fallback(section)
            hows[section] = how
    for reason, section in bad:
        log.error("config.invalid", extra={"reason": reason, "kept": hows.get(section, kept)})
    REFUSED.clear()
    REFUSED.update({s: hows.get(s, kept) for _, s in bad})
    try:
        return Config(**sections)
    except ValidationError as e:
        # A rule between two files fails. It is never waived (a too-short job timeout cuts an email batch
        # mid-send), and the files are never all thrown away either (on the first load that would bring back
        # every default, e.g. jobs_enabled = true: R91). Only the values the rule reads go back to their last
        # good ones (or the defaults), which met it; every other setting still applies.
        refused = [
            f"{FILES[s]} {k} = {getattr(sections[s], k)}"
            for s, keys in Config.RULE_FIELDS.items()
            for k in keys
            if getattr(sections[s], k) != getattr(getattr(base, s), k)
        ]
        safe = {
            s: sections[s].model_copy(update={k: getattr(getattr(base, s), k) for k in keys})
            for s, keys in Config.RULE_FIELDS.items()
        }
        try:
            new = Config(**{**sections, **safe})
        except ValidationError as e2:
            raise ValueError(
                _reason(e2)
            ) from e2  # can't happen with values that met the rule: keep the old config
        log.error(
            "config.invalid",
            extra={
                "reason": _reason(e),
                "refused": refused or "none",
                "kept": f"{kept} for the job timeout and email budget",
            },
        )
        return new


def env_problems() -> list[str]:
    """KJS__* environment values that are misspelt or out of range (backlog R97.iii). Checked at start-up
    and logged loudly; never stops the app (a bad value only keeps that file's last good values)."""
    problems = []
    sections: set[str] = set()
    for key in os.environ:
        if not key.startswith(ENV_PREFIX):
            continue
        parts = key[len(ENV_PREFIX) :].lower().split("__")
        model = Config.model_fields[parts[0]].annotation if parts[0] in Config.model_fields else None
        if len(parts) != 2 or model is None or (parts[1] not in model.model_fields and parts[0] != "modules"):
            problems.append(f"{key}: no such setting (misspelt?), ignored")
        elif tuple(parts) in NO_ENV:
            problems.append(f"{key}: this setting can only be set in config/{FILES[parts[0]]}, ignored")
        else:
            sections.add(parts[0])
    try:
        raw = _read_raw()
    except Exception as e:  # never stop the start over this check
        return problems + [f"config files could not be read: {e}"]
    file_only = raw.get(FILE_ONLY, {})
    for section in sorted(sections):
        model = Config.model_fields[section].annotation
        try:
            model.model_validate(raw.get(section, {}))
        except ValidationError as e:
            # Blame the env value only when the file on its own is fine (else the mistake is in the file)
            try:
                model.model_validate(file_only.get(section, {}))
                where = "a KJS__ env value is out of range or misspelt"
            except ValidationError:
                where = "the file itself is bad, see config.invalid"
            problems.append(f"{_reason(e, section)} ({where})")
    # The rule between files, when a KJS__ value feeds it (e.g. KJS__APP__JOB_TIMEOUT_SECONDS=60)
    if sections & Config.RULE_SECTIONS:
        try:
            Config.model_validate({k: v for k, v in raw.items() if not k.startswith("__")})
        except ValidationError as e:
            if not e.errors()[0]["loc"]:  # a Config-level rule, not one section's value
                problems.append(
                    f"{_reason(e)} (a KJS__ env value breaks this rule; the last good values are used)"
                )
    return problems


def _flatten(c: Config) -> dict[str, object]:
    return {f"{s}.{k}": v for s, sec in c.model_dump().items() for k, v in sec.items()}


class _Store:
    def __init__(self):
        self.config = Config()
        self.mtimes: dict[str, float] = {}
        self.checked_at = 0.0
        self.lock = (
            threading.RLock()
        )  # re-entrant: a log line written while loading calls cfg() again (logs.mask)
        self.listeners: list[Callable[[Config], None]] = []
        self.loaded_from_files = False
        self.portal_version = 0  # set_portal_values bumps it: a portal change reloads like a file change
        self.tried = False  # the files were read at least once (even if that try failed)

    def _current_mtimes(self) -> dict[str, float]:
        out = {}
        for f in FILES.values():
            try:
                out[f] = (CONFIG_DIR / f).stat().st_mtime
            except OSError:  # missing, or being replaced right now: treat as absent
                pass
        return out

    def load(self, force: bool = False) -> None:
        with self.lock:
            mtimes = self._current_mtimes()
            if (
                not force
                and mtimes == self.mtimes
                and self.loaded_from_files
                and self.portal_version == _portal_version
            ):
                return  # nothing changed since the last good load
            # With no good config yet, a failed load is tried again (on defaults jobs_enabled is true: never
            # settle for them quietly), but its error is logged only once per set of files
            repeat = not force and mtimes == self.mtimes and self.tried
            self.mtimes, self.tried, self.portal_version = mtimes, True, _portal_version
            try:
                new = _validate(_read_raw(), self.config if self.loaded_from_files else None)
            except ValueError as e:
                if not repeat:
                    log.error("config.invalid", extra={"reason": str(e)})
                return  # keep the last good config
            changed = {k: v for k, v in _flatten(new).items() if _flatten(self.config).get(k) != v}
            self.config, first = new, not self.loaded_from_files
            self.loaded_from_files = True
        for fn in self.listeners:
            try:  # a broken listener must never break cfg() for whoever called it
                fn(new)
            except Exception:
                log.exception("config.listener_failed")
        if changed and not first:
            log.info("config.reloaded", extra={"changed": changed})

    def get(self) -> Config:
        now = time.monotonic()
        if now - self.checked_at > CHECK_EVERY_SECONDS:
            self.checked_at = now
            self.load()
        return self.config


_store = _Store()


def cfg() -> Config:
    """The current tunable settings. Cheap: re-checks the files at most every few seconds."""
    return _store.get()


def on_reload(fn: Callable[[Config], None]) -> None:
    """Run fn(config) now and after every successful reload (e.g. to apply log levels)."""
    _store.listeners.append(fn)
    fn(cfg())


def reload_now() -> Config:
    """Force a re-read (tests, admin 'reload' button)."""
    _store.load(force=True)
    return _store.config


def public_config() -> dict:
    """Only values that are safe to show in a browser."""
    c = cfg()
    s = c.site_insights
    # The website's visitor tracker: off when the area is off (then nothing is sent at all)
    insights = {
        "on": c.modules.site_insights != "off",
        "send_every_seconds": s.send_every_seconds,
        "max_events_per_send": s.max_events_per_send,
        "search_pause_ms": s.search_pause_ms,
        "min_search_chars": s.min_search_chars,
        "buttons": s.buttons,
    }
    return {
        "site_name": c.app.site_name,
        "features": c.features.model_dump(),
        "insights": insights,
        "site_ui": c.site_ui.model_dump(),
    }  # display settings only (site_ui.ini)


def effective_with_sources() -> list[dict]:
    """Every tunable setting, its current value and where it came from (env / portal / ini / default).
    For the admin Settings page. Nothing here is secret (secrets live in .env, not ini)."""
    current = _flatten(cfg())
    defaults = _flatten(Config())
    in_files: set[str] = set()
    for section, filename in FILES.items():
        path = CONFIG_DIR / filename
        if path.exists():
            parser = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
            parser.optionxform = str
            try:
                parser.read(path, encoding="utf-8-sig")  # same reading as _read_raw
            except (configparser.Error, UnicodeDecodeError):
                continue
            if parser.has_section(section):
                in_files |= {f"{section}.{k}" for k in parser[section]}
            if section == "logging" and parser.has_section("logging.levels"):
                in_files.add("logging.levels")
            if section == "catalogue" and parser.has_section("catalogue.groups"):
                in_files.add("catalogue.groups")
    out = []
    for key, value in current.items():
        section, name = key.split(".", 1)
        env = f"{ENV_PREFIX}{section.upper()}__{name.upper()}"
        portal_value = _PORTAL.get(section, {}).get(name)
        source = (
            "env"
            if env_sets(section, name)
            else "portal"
            if portal_value is not None and _same(value, portal_value)  # in use; a refused one is not
            else "ini"
            if key in in_files
            else "default"
        )
        # The file (or an env value) of this section was refused at the last load: say what is used instead
        kept = REFUSED.get(section)  # read once: another thread may clear it meanwhile
        note = f"config/{FILES[section]} was refused; using {kept}" if kept else ""
        out.append(
            {
                "key": key,
                "value": value,
                "default": defaults.get(key),
                "source": source,
                "file": f"config/{FILES[section]}",
                "env_var": env,
                "note": note,
            }
        )
    return out
