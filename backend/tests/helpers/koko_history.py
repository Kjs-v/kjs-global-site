"""Moved from tests/test_koko_history.py: shared with other test files."""

import pytest

from app.services import llm

HDR = {"x-requested-with": "kjs"}


CHAT = "/api/v1/koko/chat"


@pytest.fixture
def sent(monkeypatch):
    """Mock the AI: record the history Koko would send, answer with a numbered reply."""
    calls: list[list[dict]] = []

    async def fake_chat(system, messages, max_tokens=None):
        calls.append(messages)
        return f"Koko reply {len(calls)}"

    monkeypatch.setattr(llm, "chat", fake_chat)
    return calls
