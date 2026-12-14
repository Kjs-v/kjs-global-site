"""Helpers shared by the board modules."""

import logging

log = logging.getLogger("app.services.board_service")  # the name it had before the split


def _names_of(ids: list | None, names: dict[int, str]) -> str:
    return ", ".join(names.get(i, f"#{i}") for i in ids or []) or "nobody"
