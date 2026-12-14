"""Moved from tests/test_board_plan.py: shared with other test files."""

from tests.helpers.board_people import _create_as_plain_owner

START, DEADLINE = "2026-10-26", "2026-11-07"


def plan(steps: list[dict], start=START, deadline=DEADLINE, mode="percent") -> dict:
    return {"start": start, "deadline": deadline, "split_mode": mode, "steps": steps}


def keep(step: dict, **change) -> dict:
    return {"id": step["id"], "name": step["name"], "size": step["percent"] or step["days"]} | change


async def _board(client, ids):
    b = await _create_as_plain_owner(client, ids)  # Blending 50% (running, blend), Packing 50% (pack)
    return b["steps"][0], b["steps"][1]
