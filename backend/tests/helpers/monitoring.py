"""The monitoring server, faked for tests."""

import httpx

from app.core.config import settings
from app.services import monitoring_link_service as link

KEY = "k" * 40  # the monitoring feed key


def use_fake_monitoring(monkeypatch, fake):
    """Point the monitoring client at `fake` (a MockTransport handler). The body of each file's `mon` fixture."""
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://mon-api:8000")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "mon-key")
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="http://mon-api:8000"),
    )
    return fake
