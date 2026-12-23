"""Every background job and file owner is registered once the app is loaded (guards the service splits:
a job lives in a package module that only registers when something imports it)."""

import app.main  # noqa: F401  (loads every router and service, as the server does)
from app.jobs.runner import JOBS
from app.services import file_service

EXPECTED_JOBS = {
    "auto_assign",
    "board_alerts",
    "bot_copy",
    "bot_purge",
    "break_limit",
    "break_reminders",
    "daily_summary",
    "error_alerts",
    "leads_take_back",
    "leave_credits",
    "meeting_approval",
    "meeting_mom_reminders",
    "meetings_from_unlocks",
    "monitoring_alerts_catchup",
    "monitoring_auto_out",
    "monitoring_events_purge",
    "notification_copies_purge",
    "punch_reminders",
    "purge_deleted_files",
    "screen_site_check",
    "send_emails",
    "sent_once_purge",
    "site_events_cleanup",
    "ticket_due_reminders",
    "ticket_watch",
}


def test_every_job_is_registered():
    assert set(JOBS) == EXPECTED_JOBS


def test_every_file_owner_is_registered():
    assert set(file_service.OWNERS) == {
        "board",
        "chat",
        "chat_draft",
        "complaint",
        "lead",
        "leave",
        "product",
        "ticket",
        "user",
        "website",
    }
