"""config/site_ui.ini: the website's page settings (the Dec 2026 new look; new_look itself went at go-live, D10). Normal values, the edges of each range,
and deliberately bad files: a bad value refuses the whole file and the last good values stay."""

import logging
import os
import time

import pytest

from app.core.config import ini

DEFAULTS = {
    "theme_toggle": True,
    "products_page_size": 8,
    "pack_carousel_seconds": 30,
    "featured_ring_seconds": 40,
    "whatsapp_after_px": 300,
}


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    # A developer may have KJS__SITE_UI__* exported: env beats files, so clear them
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


@pytest.mark.parametrize(
    "key, low, high",
    [
        ("products_page_size", 4, 48),
        ("pack_carousel_seconds", 5, 120),
        ("featured_ring_seconds", 5, 120),
        ("whatsapp_after_px", 0, 2000),
    ],
)
def test_the_edges_of_each_range_are_accepted(config_dir, key, low, high):
    for value in (low, high):
        write(config_dir / "site_ui.ini", f"[site_ui]\n{key} = {value}\n")
        assert getattr(ui(), key) == value


@pytest.mark.parametrize(
    "line, why",
    [
        ("products_page_size = 3", "products_page_size"),  # just below the range
        ("products_page_size = 49", "products_page_size"),  # just above
        ("pack_carousel_seconds = 0", "pack_carousel_seconds"),  # would spin endlessly fast
        ("featured_ring_seconds = 121", "featured_ring_seconds"),
        ("whatsapp_after_px = -1", "whatsapp_after_px"),
        ("products_page_size = eight", "products_page_size"),  # not a number
        ("products_page_size = 8.5", "products_page_size"),  # not a whole number
        ("theme_toggle = maybe", "theme_toggle"),  # not true/false
    ],
)
def test_a_bad_value_refuses_the_file_and_the_last_good_stays(config_dir, caplog, line, why):
    write(config_dir / "site_ui.ini", "[site_ui]\ntheme_toggle = false\nproducts_page_size = 12\n")
    assert ui().theme_toggle is False and ui().products_page_size == 12
    # The bad line is the ONLY line for its key (a repeated key would be refused as a syntax error instead,
    # and the test would pass for the wrong reason)
    keep = "" if line.startswith("theme_toggle") else "theme_toggle = false\n"
    write(config_dir / "site_ui.ini", f"[site_ui]\n{keep}{line}\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        u = ui()
    assert u.theme_toggle is False and u.products_page_size == 12  # last good values, not the defaults
    reasons = [getattr(r, "reason", "") for r in caplog.records]
    assert any("site_ui.ini" in r and why in r for r in reasons), reasons
    assert not any("already exists" in r or "Duplicate" in r for r in reasons), (
        "refused for a repeated key, not the value"
    )


@pytest.mark.parametrize(
    "text, expected", [("true", True), ("True", True), ("yes", True), ("false", False), ("0", False)]
)
def test_switch_spellings(config_dir, text, expected):
    write(config_dir / "site_ui.ini", f"[site_ui]\ntheme_toggle = {text}\n")
    assert ui().theme_toggle is expected


def test_an_env_var_beats_the_file(config_dir, monkeypatch):
    write(config_dir / "site_ui.ini", "[site_ui]\nproducts_page_size = 8\n")
    monkeypatch.setenv("KJS__SITE_UI__PRODUCTS_PAGE_SIZE", "20")
    assert ui().products_page_size == 20


def test_the_public_config_carries_the_new_settings_to_the_website(config_dir):
    write(config_dir / "site_ui.ini", "[site_ui]\nproducts_page_size = 16\n")
    ini.reload_now()
    public = ini.public_config()["site_ui"]
    assert public["products_page_size"] == 16 and "new_look" not in public
    assert set(DEFAULTS) <= set(public)
