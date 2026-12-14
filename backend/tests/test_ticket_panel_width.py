"""The ticket panel's width (config/tickets.ini panel_width, panel_width_min, panel_width_max): sent to the portal
with /auth/me, live, and refused when the three are out of order or out of range (the last good values stay)."""

import pytest

from app.core.config import ini, ini_models
from tests.conftest import login, make_user


def _set(monkeypatch, key: str, value) -> ini_models.Config:
    monkeypatch.setenv(f"KJS__TICKETS__{key.upper()}", str(value))
    return ini.reload_now()


async def test_me_sends_the_panel_widths_and_they_apply_live(client, monkeypatch):
    await make_user("e@kjsindia.com")
    lim = (await login(client, "e@kjsindia.com")).json()["limits"]
    assert (lim["ticket_panel_width"], lim["ticket_panel_width_min"], lim["ticket_panel_width_max"]) == (
        70,
        40,
        95,
    )
    _set(monkeypatch, "panel_width", 60)
    assert (await client.get("/api/v1/auth/me")).json()["limits"]["ticket_panel_width"] == 60


def test_the_repo_file_has_the_widths_in_order():
    t = ini.reload_now().tickets
    assert t.panel_width_min <= t.panel_width <= t.panel_width_max


@pytest.mark.parametrize(
    "key, bad",
    [
        ("panel_width", 20),  # under 30
        ("panel_width", 101),  # over the whole screen
        ("panel_width", 99),  # over the largest (95)
        ("panel_width", 35),  # under the smallest (40)
        ("panel_width_min", 80),  # smallest above the opening width (70)
        ("panel_width_max", 50),  # largest below the opening width
        ("panel_width", "wide"),
        ("panel_width", "70.5"),
        ("panel_width", ""),
    ],
)
def test_a_width_out_of_range_or_order_is_refused(monkeypatch, key, bad):
    before = ini.reload_now().model_dump()
    _set(monkeypatch, key, bad)
    assert ini.cfg().model_dump() == before  # the last good values stay


def test_equal_widths_are_fine(monkeypatch):
    """A fixed width (all three the same) is allowed: the panel just can't be dragged."""
    for k in ("panel_width", "panel_width_min", "panel_width_max"):
        monkeypatch.setenv(f"KJS__TICKETS__{k.upper()}", "80")
    t = ini.reload_now().tickets
    assert (t.panel_width, t.panel_width_min, t.panel_width_max) == (80, 80, 80)
