"""Every route of the portal that changes something is either done by KJS Bot or marked "page only", with the reason.
A new route in neither list fails here: decide which, and add it."""

import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from app.main import app
from app.services.bot_ai import ACTIONS
from app.services.bot_pages import PAGES

# What the bot does -> the routes it stands for (it calls their service, not the route)
BOT = {
    "raise_ticket": ["POST /tickets", "POST /tasks", "POST /employee/leads/{lead_id}/tasks"],
    "comment_on_ticket": ["POST /tickets/{ticket_id}/comments"],
    "change_ticket": ["PATCH /tickets/{ticket_id}", "POST /tickets/{ticket_id}/take"],
    "ask_leave": ["POST /attendance/leaves"],
    "cancel_leave": ["POST /attendance/leaves/{leave_id}/cancel"],
    "change_lead": [
        "PATCH /employee/leads/{lead_id}",
        "POST /employee/leads/{lead_id}/notes",
        "POST /employee/leads/{lead_id}/handover",
        "POST /admin/leads/{lead_id}/assign",
    ],
    "decide_request": [
        "POST /attendance/leaves/approvals/{leave_id}",
        "POST /attendance/leaves/approvals/{leave_id}/cancel",
        "POST /attendance/approvals/{reg_id}",
        "POST /attendance/meetings/{meeting_id}/decision",
    ],
    "fix_punch": ["POST /attendance/regularizations"],
    "add_holiday": ["POST /admin/holidays"],
}

PAGE_ONLY = {
    # Decided with Vineet, 23 Dec: the bot never does these, whoever asks
    "never: roles, permissions, passwords, who works here": [
        "POST /admin/roles",
        "PATCH /admin/roles/{role_id}",
        "DELETE /admin/roles/{role_id}",
        "PUT /admin/roles/people/{user_id}",
        "PUT /admin/protected-permissions/{key}",
        "PUT /admin/users/{user_id}/permissions",
        "PUT /people/{user_id}/access",
        "POST /auth/password",
        "POST /admin/users",
        "PATCH /admin/users/{user_id}",
        "POST /admin/users/{user_id}/approve",
        "POST /admin/users/{user_id}/reject",
        "POST /admin/users/{user_id}/status",
        "PATCH /people/{user_id}",
        "POST /people/{user_id}/remove",
        "POST /people/{user_id}/restore",
        "POST /admin/job-titles",
    ],
    "never: deletes for good": [
        "DELETE /admin/holidays/{holiday_id}",
        "DELETE /admin/site-builder/packs/{pack_id}",
        "DELETE /attendance/leaves/{leave_id}/documents/{file_id}",
        "DELETE /boards/{code}/people/{user_id}",
        "DELETE /chat/channels/{channel_id}/members/{user_id}",
        "DELETE /chat/messages/{message_id}",
        "DELETE /content/hero/stats/{stat_id}",
        "DELETE /content/showcase/activity/{line_id}",
        "DELETE /content/showcase/partners/{partner_id}",
        "DELETE /leave/policies/{policy_id}",
        "DELETE /tickets/{ticket_id}",
        "DELETE /tickets/{ticket_id}/comments/{comment_id}",
        "POST /files/{file_id}/delete-decision",
        "POST /files/{file_id}/delete-request",
    ],
    "never: ticket settings, laptop monitoring, the bot's own settings, jobs and config": [
        "PUT /tickets/settings",
        "POST /monitoring/alerts/{alert_id}/done",
        "POST /monitoring/laptop-links/{link_id}/cancel",
        "POST /monitoring/laptops",
        "POST /monitoring/laptops/{laptop_id}/lock",
        "POST /monitoring/laptops/{laptop_id}/remove",
        "POST /monitoring/laptops/{laptop_id}/restore",
        "POST /monitoring/laptops/{laptop_id}/unlock",
        "POST /monitoring/unlock-requests/{request_id}/decision",
        "PUT /bot/settings",
        "POST /admin/config/reload",
        "POST /admin/jobs/{name}/run",
        "PUT /admin/jobs/{name}",
        "PUT /admin/jobs/{name}/settings/{setting}",
        "DELETE /admin/jobs/{name}/settings/{setting}",
    ],
    "one press on the page, or it needs the person's place or a file": [
        "POST /attendance/check-in",
        "POST /attendance/check-out",
        "POST /attendance/break/start",
        "POST /attendance/break/end",
        "POST /attendance/availability",
        "POST /attendance/meeting/start",
        "POST /attendance/meeting/end",
        "POST /attendance/leaves/{leave_id}/documents",
        "POST /files",
        "PATCH /auth/profile",
        "POST /employee/notifications/read",
        "POST /announcements/{announcement_id}/read",
        "POST /announcements/{announcement_id}/ack",
        "POST /tickets/{ticket_id}/comments/seen",
        "PATCH /tasks/{task_id}",
    ],
    "a buyer's phone and email, which must not go to the AI": [
        "POST /employee/leads",
        "POST /employee/leads/import",
        "POST /employee/leads/import/preview",
        "POST /employee/leads/read-file",
        "POST /assign/records/{record_id}/make-lead",
        "PATCH /assign/records/{record_id}",
    ],
    "many things at once, or a form with a preview: safer to see on the page": [
        "POST /announcements",
        "POST /attendance/meetings/{meeting_id}/mom",
        "POST /attendance/leaves/{leave_id}/change",
        "POST /attendance/leaves/approvals/{leave_id}/reassign",
        "POST /attendance/shifts",
        "POST /attendance/shifts/assign",
        "POST /admin/holidays/import",
        "POST /admin/holidays/import/preview",
        "POST /assign/import",
        "POST /assign/preview",
        "POST /assign/run",
        "POST /assign/staff/{user_id}/categories",
        "POST /admin/leads-hub/assign",
        "POST /leave/grants",
        "POST /leave/runs",
        "POST /leave/people/{user_id}/adjust",
        "POST /leave/types",
        "PATCH /leave/types/{type_id}",
        "POST /leave/types/{type_id}/policies",
        "PUT /leave/settings",
        "POST /boards",
        "POST /boards/preview",
        "POST /boards/{code}/finish",
        "POST /boards/{code}/people",
        "POST /boards/{code}/plan-lock",
        "POST /boards/{code}/steps/{step_id}/checklist",
        "POST /boards/{code}/steps/{step_id}/done",
        "PUT /boards/{code}/plan",
        "PUT /boards/{code}/steps/{step_id}/people",
        "PATCH /tickets/{ticket_id}/comments/{comment_id}",
        "POST /tickets/{ticket_id}/link-messages",
        "POST /tickets/{ticket_id}/links",
        "DELETE /tickets/{ticket_id}/links/{other_id}",
    ],
    "the public website and the office TV": [
        "PATCH /admin/categories/{category_id}",
        "POST /admin/products",
        "PATCH /admin/products/{product_id}",
        "POST /content/partners/{partner_id}/status",
        "PUT /content/texts/{key}",
        "POST /content/hero/stats",
        "PATCH /content/hero/stats/{stat_id}",
        "POST /content/showcase/activity",
        "PATCH /content/showcase/activity/{line_id}",
        "POST /content/showcase/partners",
        "PATCH /content/showcase/partners/{partner_id}",
        "POST /admin/site-builder/packs",
        "PATCH /admin/site-builder/packs/{pack_id}",
        "PUT /admin/site-builder/pages/{page}",
        "POST /screen/devices",
        "POST /screen/devices/{device_id}/off",
        "PUT /screen/people",
        "PUT /screen/settings",
    ],
    "chat itself: the person is there already": [
        "POST /chat/bot",
        "POST /chat/bot/cards/{message_id}",
        "POST /chat/channels",
        "PATCH /chat/channels/{channel_id}",
        "POST /chat/channels/{channel_id}/members",
        "POST /chat/channels/{channel_id}/messages",
        "POST /chat/channels/{channel_id}/read",
        "POST /chat/dm/{user_id}",
        "PATCH /chat/messages/{message_id}",
        "POST /chat/messages/{message_id}/reactions",
        "DELETE /chat/messages/{message_id}/reactions",
    ],
    "not a staff action: visitors, login, other programs": [
        "POST /auth/login",
        "POST /auth/logout",
        "POST /auth/signup",
        "POST /complaints",
        "POST /koko/chat",
        "POST /public/leads",
        "POST /public/partners",
        "POST /public/insights/events",
        "POST /screen/pair/start",
        "POST /integrations/lead-agent/records",
        "POST /integrations/monitoring/api/monitoring/push",
        "DELETE /lead-harvest/api",
        "PATCH /lead-harvest/api",
        "POST /lead-harvest/api",
        "PUT /lead-harvest/api",
        "DELETE /lead-harvest/api/{path:path}",
        "PATCH /lead-harvest/api/{path:path}",
        "POST /lead-harvest/api/{path:path}",
        "PUT /lead-harvest/api/{path:path}",
    ],
}


def _routes() -> set[str]:
    out = set()

    def walk(routes):
        for r in routes:
            if isinstance(r, APIRoute):
                path = r.path.removeprefix("/api/v1")
                out.update(f"{m} {path}" for m in r.methods - {"GET", "HEAD", "OPTIONS"})
            elif hasattr(r, "routes"):
                walk(r.routes)

    walk(app.routes)
    return out


def test_every_route_that_changes_something_is_in_exactly_one_list():
    listed = [r for lists in (BOT, PAGE_ONLY) for rs in lists.values() for r in rs]
    twice = {r for r in listed if listed.count(r) > 1}
    assert not twice, f"In two lists: {sorted(twice)}"
    new, gone = _routes() - set(listed), set(listed) - _routes()
    assert not new, f"New routes: add each to BOT (and build it) or to PAGE_ONLY: {sorted(new)}"
    assert not gone, f"No such route any more: {sorted(gone)}"


def test_the_bot_has_each_action_and_no_other_change():
    assert set(BOT) == {name for name, a in ACTIONS.items() if a.prepare}


def test_a_link_needs_the_same_permission_as_the_menu():
    nav = Path(__file__).parents[2] / "frontend/src/shells/portal/nav.ts"
    text = nav.read_text(encoding="utf-8")
    lists = {n: re.findall(r"'([^']+)'", v) for n, v in re.findall(r"const (\w+_PERMS) = \[([^\]]*)\]", text)}
    rules = {}
    for path, one, many, name in re.findall(
        r"\{ path: '([^']+)', perm: (?:'([^']+)'|\[([^\]]*)\]|(\w+))", text
    ):
        rules[path] = {one} if one else set(re.findall(r"'([^']+)'", many)) if many else set(lists[name])
    rules["/admin/lead-harvest/prospects"] = set(lists["HARVEST_PERMS"])  # made in a loop there
    menu = set(re.findall(r"href: '(/[^']+)'", text))
    assert len(menu) > 20 and not menu - {link for link, _ in PAGES.values()}, (
        "in the menu, unknown to the bot"
    )
    for page, (link, needs) in PAGES.items():
        if link.startswith("/admin"):
            assert rules[link] == set(needs), page


@pytest.mark.parametrize("page", PAGES)
def test_every_link_is_a_page(page):
    path = PAGES[page][0].strip("/")
    pages = Path(__file__).parents[2] / "frontend/src/app/[locale]"
    have = {
        "/".join(x for x in p.parent.relative_to(pages).parts if not x.startswith("("))
        for p in pages.rglob("page.tsx")
    }
    assert any(re.fullmatch(re.sub(r"\\\[.*?\\\]", "[^/]+", re.escape(h)), path) for h in have), path
