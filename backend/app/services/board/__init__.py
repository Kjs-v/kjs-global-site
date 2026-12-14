"""Order boards: plan steps on working days, run them, alert when a step uses up its time.

Planning (pure functions, unit tested):
- The board has a start date and a deadline. Working days = Mon–Sat minus holidays.
- percent mode: each step gets its % of the board's working days (at least 1 day);
  rounding is fixed on the last step so the plan ends exactly on the deadline.
- days mode: each step gets a fixed number of working days, one after another. If they
  don't fit before the deadline the plan says so (`plan_late`), it doesn't refuse.

People (migration 0016):
- The owner is the person who created the board. The owner and `boards.manage` add and remove
  people, change a step's assignees and head, finish the board, and approve file deletes.
- Everyone on the board sees it and updates it (checklists, files). Only a step's assignees
  (its head included), the owner or `boards.manage` mark that step done.
- The plan (dates, step sizes, adding / renaming / removing / reordering steps) can change at any
  time: by anyone on the board while it is unlocked, only by the owner or boards.manage once the
  owner locks it. Only steps that haven't started can be removed or moved.
- Every step keeps at least one assignee. Nothing is deleted for good: removing someone only ends
  their access (their uploads and the history stay), and every change is in the audit log.

Running:
- Creating a board starts step 1. Marking a step done starts the next one.
- Starting a step gives each of its members the step's task templates as tasks.
- The `board_alerts` job tells the step members and board managers when a running step has
  used 50 / 85 / 100 % of its planned time (thresholds in config/alerts.ini), once each.
"""

# Importing these registers the board's file rules (access) and its background job (alerts):
# any import of app.services.board.<x> runs this first.
from app.services.board import access, alerts  # noqa: F401
