"""Moved from tests/test_config.py: shared with other test files."""

import os
import time

import pytest

from app.core.config import ini


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ini, "CONFIG_DIR", tmp_path)
    ini.reload_now()
    yield tmp_path
    monkeypatch.undo()
    ini.reload_now()  # back to the real files


def write(path, text):
    path.write_text(text, encoding="utf-8")
    # make sure the modified-time changes even on fast file systems
    t = time.time() + 1
    os.utime(path, (t, t))
