"""Moved from tests/test_complaints.py: shared with other test files."""

PNG = ("screen.png", b"\x89PNG\r\n\x1a\n..IEND\xaeB`\x82", "image/png")


GOOD = {
    "kind": "bug",
    "title": "Import button does nothing",
    "description": "I picked an Excel file with ten rows and pressed Import, but nothing happened "
    "and no message was shown on the screen.",
    "page_path": "/employee/internal-leads",
}
