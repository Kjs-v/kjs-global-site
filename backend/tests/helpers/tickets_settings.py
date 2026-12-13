"""Moved from tests/test_tickets_settings.py: shared with other test files."""

from tests.conftest import HDR, login
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import T

S = f"{T}/settings"


async def boss(client) -> dict:
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    return (await client.get(S)).json()


def body(cur: dict, **change) -> dict:
    keep = ("version", "prefix", "terms", "statuses", "severities", "types", "projects", "hidden_tabs")
    out = {k: cur[k] for k in keep} | {
        "auto_assign": cur["auto_assign"],
        "p1_alert_user_ids": cur["p1_alert_user_ids"],
        "report": cur["report"],
    }
    return out | change


async def save(client, data: dict):
    return await client.put(S, json=data, headers=HDR)
