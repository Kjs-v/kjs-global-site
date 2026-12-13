"""Fail when a code file is longer than LIMIT lines (run by CI; no dependencies, Python 3 only).

Checked: .py under backend/app, .ts / .tsx under frontend/src.
Files that were already longer when this check came in are listed in scripts/file-size-allow.txt with their line
count on that day: they may shrink but never grow. When one gets under the limit (after its split), the check asks
to take it off the list, so the list only ever gets shorter.

Run from the repo root:  python scripts/check_file_size.py
"""

from __future__ import annotations

import sys
from pathlib import Path

LIMIT = 400
ROOTS = {"backend/app": (".py",), "frontend/src": (".ts", ".tsx")}
ALLOW_FILE = Path("scripts/file-size-allow.txt")


def count_lines(path: Path) -> int:
    # Same number as `wc -l` for a file ending in a newline; CRLF and LF count the same.
    return len(path.read_text(encoding="utf-8", errors="replace").splitlines())


def load_allow(text: str) -> dict[str, int]:
    allow: dict[str, int] = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        path, _, ceiling = line.rpartition(" ")
        if not path or not ceiling.isdigit():
            raise SystemExit(f"{ALLOW_FILE}:{n}: expected '<path> <lines>', got {raw!r}")
        allow[path.strip()] = int(ceiling)
    return allow


def code_files(root: Path) -> list[str]:
    found = []
    for base, exts in ROOTS.items():
        for p in sorted((root / base).rglob("*")):
            if p.is_file() and p.suffix in exts:
                found.append(p.relative_to(root).as_posix())
    return found


def check(root: Path, allow: dict[str, int]) -> list[str]:
    problems = []
    seen = set()
    for rel in code_files(root):
        lines = count_lines(root / rel)
        ceiling = allow.get(rel)
        if ceiling is None:
            if lines > LIMIT:
                problems.append(f"{rel}: {lines} lines (limit {LIMIT}). Split it into smaller files.")
            continue
        seen.add(rel)
        if lines > ceiling:
            problems.append(f"{rel}: {lines} lines, was {ceiling} (on the allow-list, it may not grow). Split it.")
        elif lines <= LIMIT:
            problems.append(f"{rel}: {lines} lines, now under {LIMIT}: remove it from {ALLOW_FILE}.")
    for rel in sorted(set(allow) - seen):
        problems.append(f"{rel}: on {ALLOW_FILE} but not found: remove the line.")
    return problems


def main() -> int:
    root = Path.cwd()
    allow = load_allow((root / ALLOW_FILE).read_text(encoding="utf-8"))
    problems = check(root, allow)
    for p in problems:
        print(p)
    print(f"file size check: {len(problems)} problem(s), {len(allow)} file(s) on the allow-list")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
