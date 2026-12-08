## What does this PR do?
Backlog: R__ (or "none"). One or two sentences on the problem and the change.

## Why this approach?
Options considered and why this one. Link the docs/memory.md decision if any.

## How to test
- Config / env needed:
- Steps:
- Expected result:

## What was run / not run
- Run: (pytest, npm test, tsc, manual check in browser...)
- Not run:

## After merging
- [ ] Nothing extra
- [ ] Run `alembic upgrade head` (has a migration)
- [ ] Update config / deploy files on the server:

## Checklist
- [ ] I self-reviewed the diff line by line
- [ ] Tests added: allowed + forbidden cases (docs/prompt.md section 3)
- [ ] New feature: module switch + permission added
- [ ] Tunable values live in config/<feature>.ini, not in code
- [ ] Migration checked: upgrade and downgrade both work
- [ ] Under ~500 changed lines and ~10 files, or split
- [ ] Notes only in my temp file (tempS.md / tempV.md)
- [ ] Screenshots attached for UI changes

## Reviewer focus
The one or two places to look at carefully.
