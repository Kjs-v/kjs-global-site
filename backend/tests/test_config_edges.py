"""Edge cases for R91 / R97.iii: odd ini files and env values never throw away the other files."""

import os
import time

from app.core.config import ini
from tests.helpers.config import config_dir, write  # noqa: F401 (fixture)


def write_bytes(path, data: bytes):
    path.write_bytes(data)
    t = time.time() + 1
    os.utime(path, (t, t))


def test_a_file_saved_with_a_bom_still_applies(config_dir):
    # Windows Notepad can save "UTF-8 with BOM": the first line is then not "[app]" to the parser
    write_bytes(config_dir / "app.ini", "﻿[app]\njobs_enabled = false\n".encode("utf-8"))
    assert ini.reload_now().app.jobs_enabled is False


def test_a_file_not_in_utf8_spoils_only_itself(config_dir):
    write(config_dir / "app.ini", "[app]\njobs_enabled = false\n")
    write_bytes(config_dir / "leads.ini", "[leads]\n; caf\xe9\nhub_page_size = 50\n".encode("cp1252"))
    c = ini.reload_now()
    assert c.app.jobs_enabled is False  # the good file still applied
    assert c.leads.hub_page_size == 100  # the unreadable one: defaults on the first load


def test_a_duplicate_section_or_percent_sign_spoils_only_itself(config_dir):
    write(config_dir / "app.ini", "[app]\njobs_enabled = false\n")
    write(config_dir / "leads.ini", "[leads]\nhub_page_size = 50\n[leads]\nassign_max = 900\n")
    write(config_dir / "koko.ini", "[koko]\ndaily_limit = 15%\n")
    c = ini.reload_now()
    assert c.app.jobs_enabled is False and c.leads.hub_page_size == 100


def test_env_problems_names_odd_keys(config_dir, monkeypatch):
    for k in ("KJS__LEADS", "KJS__NOPE__X", "KJS__LEADS__HUB_PAGE_SIZE__X", "KJS____"):
        monkeypatch.setenv(k, "1")
    monkeypatch.setenv("KJS__LEADS__HUB_PAGE_SIZE", "-5")
    problems = ini.env_problems()
    for k in ("KJS__LEADS:", "KJS__NOPE__X", "KJS__LEADS__HUB_PAGE_SIZE__X", "KJS____"):
        assert any(p.startswith(k) for p in problems), k
    assert any("leads.ini" in p and "hub_page_size" in p for p in problems)


def test_a_log_line_written_while_loading_does_not_hang():
    """load() logs under its lock; the log formatter calls cfg(), which may call load() again. Must not deadlock."""
    import threading

    from app.core.config import ini

    def inside_load():
        with ini._store.lock:  # as if load() were running and writing a log line
            ini._store.checked_at = 0.0  # make cfg() want to re-check the files
            ini.cfg()

    t = threading.Thread(target=inside_load, daemon=True)
    t.start()
    t.join(10)
    assert not t.is_alive(), "cfg() called while loading hung on the config lock"
