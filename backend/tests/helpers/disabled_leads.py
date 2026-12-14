"""Moved from tests/test_disabled_leads.py: shared with other test files."""

from datetime import datetime, timezone

from app.models.lead import Lead


def _lead(owner: int | None, status: str) -> Lead:
    return Lead(
        source="enquiry_form",
        name=f"Buyer {status}",
        phone="+91 98765 43210",
        consent=True,
        consent_at=datetime.now(timezone.utc),
        status=status,
        assigned_to=owner,
        outcome="Won" if status == "closed" else "",
    )
