"""Auto-assign: import buyer records (Excel/CSV), then hand them out in batches.

Rules (config/assign.ini):
- Only to staff who are active, checked in today, have "receiving tasks" on, and have at
  least one category (backlog D10).
- One open batch per person at a time; at most max_batches_per_day per day.
- A batch is up to batch_size records from the person's categories, oldest first.
- Fair: people with fewer batches today go first.
- Fresh records (never given out) go first; records taken back come after, and never to the person they came from.
- Take-back: a record with no outcome after take_back_days working days goes back to the pool. Its person gets a
  bell the working day before. A batch with nothing left to work becomes "returned", so its person can get a new one.
- Call back: a record marked "call back" gets a date and status call_back. It stays with its person (its batch no
  longer waits for it); that day they get a bell, and with no outcome take_back_days working days later it goes
  back to the pool like any other.
- The `auto_assign` job runs between work_start and work_end; "Run now" works any time.
Records are locked with FOR UPDATE SKIP LOCKED, so two runs can never give one record twice.

- record_import: reading an Excel / CSV file of buyers, saving the new ones
- pool: who may get a batch, the preview, the run, the `auto_assign` job
- reclaim: take-back of records with no outcome, call-backs due
- work: my batches / call-backs, saving a record's result, giving back an open batch
- admin: the overview, a person's categories
- to_lead: make a lead from a worked record
"""

# Importing this registers the `auto_assign` job (pool): any import of app.services.assign.<x> runs this first.
pass  # BREAK 1: auto_assign job no longer registered
