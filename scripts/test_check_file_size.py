"""Edge cases for check_file_size.py. Run: python -m unittest discover -s scripts -p "test_*.py" """

import tempfile
import unittest
from pathlib import Path

import check_file_size as c


def write(root: Path, rel: str, lines: int, newline: str = "\n") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(("x" + newline).encode() * lines)


class FileSizeCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "backend/app").mkdir(parents=True)
        (self.root / "frontend/src").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_limit_exactly_and_one_over(self):
        write(self.root, "backend/app/a.py", c.LIMIT)
        write(self.root, "backend/app/b.py", c.LIMIT + 1)
        problems = c.check(self.root, {})
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("backend/app/b.py: 401 lines"))

    def test_crlf_counts_like_lf(self):
        write(self.root, "frontend/src/a.tsx", c.LIMIT + 1, "\r\n")
        self.assertTrue(c.check(self.root, {})[0].startswith("frontend/src/a.tsx: 401 lines"))

    def test_only_checked_types_and_folders(self):
        write(self.root, "frontend/src/data.json", 900)
        write(self.root, "frontend/src/a.mjs", 900)
        write(self.root, "backend/tests/test_big.py", 900)
        write(self.root, "backend/app/x.ts", 900)  # .ts only counts under frontend/src
        self.assertEqual(c.check(self.root, {}), [])

    def test_brackets_and_parentheses_in_path(self):
        rel = "frontend/src/app/[locale]/(employee)/p/page.tsx"
        write(self.root, rel, 500)
        self.assertEqual(c.check(self.root, {rel: 500}), [])
        self.assertIn("may not grow", c.check(self.root, {rel: 499})[0])

    def test_allowed_file_may_shrink_not_grow(self):
        write(self.root, "backend/app/big.py", 600)
        self.assertEqual(c.check(self.root, {"backend/app/big.py": 700}), [])
        self.assertIn("may not grow", c.check(self.root, {"backend/app/big.py": 599})[0])

    def test_allowed_file_under_limit_must_leave_list(self):
        write(self.root, "backend/app/big.py", c.LIMIT)
        self.assertIn("remove it from", c.check(self.root, {"backend/app/big.py": 900})[0])

    def test_stale_allow_entry(self):
        self.assertIn("not found", c.check(self.root, {"backend/app/gone.py": 900})[0])

    def test_allow_file_format(self):
        allow = c.load_allow("# note\n\nfrontend/src/app/[locale]/(x)/a b.tsx 500\nbackend/app/a.py 401\n")
        self.assertEqual(allow, {"frontend/src/app/[locale]/(x)/a b.tsx": 500, "backend/app/a.py": 401})
        for bad in ("backend/app/a.py\n", "backend/app/a.py many\n", "500\n"):
            with self.assertRaises(SystemExit):
                c.load_allow(bad)

    def test_empty_file_and_no_trailing_newline(self):
        (self.root / "backend/app/empty.py").write_text("")
        (self.root / "backend/app/tail.py").write_text("x\n" * c.LIMIT + "y")  # 401 lines, last without newline
        problems = c.check(self.root, {})
        self.assertEqual(len(problems), 1)
        self.assertIn("tail.py: 401", problems[0])


if __name__ == "__main__":
    unittest.main()
