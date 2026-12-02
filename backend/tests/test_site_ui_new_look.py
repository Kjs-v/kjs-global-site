"""config/site_ui.ini: the new website look's settings (Dec 2026 redesign). Normal values, the edges of each range,
and deliberately bad files: a bad value refuses the whole file and the last good values stay."""
import logging
import os
import time

import pytest

from app.core.config import ini

DEFAULTS = {"new_look": False, "products_page_size": 8, "pack_carousel_seconds": 30,
            "featured_ring_seconds": 40, "whatsapp_after_px": 300}


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    # A developer may have KJS__SITE_UI__NEW_LOOK=true exported to try the new look: env beats files, so clear them
    for key in [k for k in os.environ if k.startswith("KJS__SITE_UI__")]:
        monkeypatch.delenv(key)
    monkeypatch.setattr(ini, "CONFIG_DIR", tmp_path)
    ini.reload_now()
    yield tmp_path
    monkeypatch.undo()
    ini.reload_now()


def write(path, text):
    path.write_text(text, encoding="utf-8")
    t = time.time() + 1
    os.utime(path, (t, t))


def ui():
    return ini.reload_now().site_ui


def test_defaults_when_the_lines_are_missing(config_dir):
    write(config_dir / "site_ui.ini", "[site_ui]\n")
    assert {k: getattr(ui(), k) for k in DEFAULTS} == DEFAULTS


def test_the_repo_file_keeps_the_new_look_off(monkeypatch):
    # config/site_ui.ini as shipped: visitors see today's website until go-live (a developer's own
    # KJS__SITE_UI__NEW_LOOK, used to try the new look, must not decide this test)
    monkeypatch.delenv("KJS__SITE_UI__NEW_LOOK", raising=False)
    try:
        assert ini.reload_now().site_ui.new_look is False
    finally:
        monkeypatch.undo()
        ini.reload_now()


@pytest.mark.parametrize("key, low, high", [
    ("products_page_size", 4, 48), ("pack_carousel_seconds", 5, 120),
    ("featured_ring_seconds", 5, 120), ("whatsapp_after_px", 0, 2000),
])
def test_the_edges_of_each_range_are_accepted(config_dir, key, low, high):
    for value in (low, high):
        write(config_dir / "site_ui.ini", f"[site_ui]\n{key} = {value}\n")
        assert getattr(ui(), key) == value


@pytest.mark.parametrize("line, why", [
    ("products_page_size = 3", "products_page_size"),        # just below the range
    ("products_page_size = 49", "products_page_size"),       # just above
    ("pack_carousel_seconds = 0", "pack_carousel_seconds"),  # would spin endlessly fast
    ("featured_ring_seconds = 121", "featured_ring_seconds"),
    ("whatsapp_after_px = -1", "whatsapp_after_px"),
    ("products_page_size = eight", "products_page_size"),     # not a number
    ("products_page_size = 8.5", "products_page_size"),       # not a whole number
    ("new_look = maybe", "new_look"),                         # not true/false
])
def test_a_bad_value_refuses_the_file_and_the_last_good_stays(config_dir, caplog, line, why):
    write(config_dir / "site_ui.ini", "[site_ui]\nnew_look = true\nproducts_page_size = 12\n")
    assert ui().new_look is True and ui().products_page_size == 12
    # The bad line is the ONLY line for its key (a repeated key would be refused as a syntax error instead,
    # and the test would pass for the wrong reason)
    keep = "" if line.startswith("new_look") else "new_look = true\n"
    write(config_dir / "site_ui.ini", f"[site_ui]\n{keep}{line}\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        u = ui()
    assert u.new_look is True and u.products_page_size == 12  # last good values, not the defaults
    reasons = [getattr(r, "reason", "") for r in caplog.records]
    assert any("site_ui.ini" in r and why in r for r in reasons), reasons
    assert not any("already exists" in r or "Duplicate" in r for r in reasons), "refused for a repeated key, not the value"


@pytest.mark.parametrize("text, expected", [("true", True), ("True", True), ("yes", True), ("false", False), ("0", False)])
def test_switch_spellings(config_dir, text, expected):
    write(config_dir / "site_ui.ini", f"[site_ui]\nnew_look = {text}\n")
    assert ui().new_look is expected


def test_an_env_var_beats_the_file(config_dir, monkeypatch):
    write(config_dir / "site_ui.ini", "[site_ui]\nnew_look = false\n")
    monkeypatch.setenv("KJS__SITE_UI__NEW_LOOK", "true")
    assert ui().new_look is True


def test_the_public_config_carries_the_new_settings_to_the_website(config_dir):
    write(config_dir / "site_ui.ini", "[site_ui]\nnew_look = true\nproducts_page_size = 16\n")
    ini.reload_now()
    public = ini.public_config()["site_ui"]
    assert public["new_look"] is True and public["products_page_size"] == 16
    assert set(DEFAULTS) <= set(public)
