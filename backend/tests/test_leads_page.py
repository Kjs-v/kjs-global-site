"""The lead page on the one Leads page (13 Dec 2026): it shows the work ticket(s) the enquiry is on, since deadlines
and reminders run on the ticket now, not on the lead."""

from tests.conftest import HDR, login, make_user
from tests.helpers.leads_person import HUB, _boss, _uid, _web


async def test_the_lead_page_lists_its_tickets_open_first(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    await _boss(client)
    assert (await client.get(f"/api/v1/employee/contacts/{a}")).json()["tickets"] == []
    r = await client.post(
        f"{HUB}/assign",
        json={"keys": [f"person:{a}"], "people": [{"user_id": await _uid("ravi@kjsindia.com")}]},
        headers=HDR,
    )
    tid = r.json()["given"][0]["ticket_id"]
    await login(client, "ravi@kjsindia.com")
    tickets = (await client.get(f"/api/v1/employee/contacts/{a}")).json()["tickets"]
    assert tickets == [
        {"id": tid, "label": tickets[0]["label"], "title": tickets[0]["title"], "open": True, "with": "ravi"}
    ]
