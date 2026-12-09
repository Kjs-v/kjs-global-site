"""A developer's .env has real addresses and keys: conftest blanks them, so tests never use them."""

import os

from app.core.config import settings


def test_monitoring_is_blank_in_tests():
    names = ("MONITORING_BASE_URL", "MONITORING_API_KEY", "MONITORING_FEED_KEY")
    # Set to "" by conftest, not just missing: so this fails in CI too. Names only: a failure never prints a key.
    not_blank = [n for n in names if os.environ.get(n) != "" or getattr(settings, n)]
    assert not_blank == []
