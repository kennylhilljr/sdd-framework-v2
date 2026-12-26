import ast
import sys
import unittest
from pathlib import Path

from sdd.spec import parse

ROOT = Path(__file__).resolve().parent.parent

SPEC = """---
sdd: 1
id: lend
title: Lend books
size: small
prefix: LEND
---

# Lend books

## Why

Loans are kept on paper and get lost.

## Values

- loan period: 21 days

## Requirements

- **LEND-1** When a member borrows an available book, the library shall record a loan
  for that member.
  - fails: LEND-2
- **LEND-2** If the book is on loan, then the library shall refuse with the message "already on loan".
  - priority: should
  - allow: vague: the desk staff know this word

## Questions

- [x] May staff borrow? Answer: yes, as members.
- [ ] Who may cancel a loan?

## Jobs

### loans: Record loans

Keep it in memory.

- covers: LEND-1, LEND-2
- files: library/loans.py, tests/test_loans.py
- lines: 120
- run: `python3 -m unittest tests.test_loans`

## Retired

- **LEND-9** dropped: never needed
"""


class Parse(unittest.TestCase):
    def test_reads_every_part(self):
        s = parse(SPEC)
        self.assertEqual(s.faults, [])
        one, two = s.items
        self.assertEqual(
            one.text,
            "When a member borrows an available book, the library shall record a loan for that member.",
        )
        self.assertEqual(
            (one.fails, two.priority, two.allow),
            (["LEND-2"], "should", {"vague": "the desk staff know this word"}),
        )
        self.assertEqual(s.jobs[0].files, ["library/loans.py", "tests/test_loans.py"])
        self.assertEqual(
            (s.jobs[0].body, s.jobs[0].run),
            ("Keep it in memory.", ["python3 -m unittest tests.test_loans"]),
        )
        self.assertEqual([bool(q[2]) for q in s.questions], [True, False])
        self.assertEqual(s.values["loan period"][1], "21 days")
        self.assertIn("LEND-9", s.retired)

    def test_a_note_does_not_change_the_hash_and_the_text_does(self):
        base = parse(SPEC).items[1].digest()
        noted = (
            parse(
                SPEC.replace(
                    "  - priority: should",
                    "  - priority: should\n  - note: ask the desk",
                )
            )
            .items[1]
            .digest()
        )
        self.assertEqual(base, noted)
        self.assertNotEqual(
            base, parse(SPEC.replace("refuse with", "refuse and log")).items[1].digest()
        )

    def test_SDD_5_each_format_fault_has_a_line(self):
        broken = SPEC.replace("## Why", "## Background").replace(
            "  - fails: LEND-2", "  - fail: LEND-2"
        )
        broken = broken.replace("sdd: 1", "sdd: 1\nstatus: approved")
        faults = parse(broken).faults
        lines = broken.splitlines()
        self.assertEqual(len(faults), 3)
        for (line, _), text in zip(
            sorted(faults), ("status: approved", "## Background", "  - fail: LEND-2")
        ):
            self.assertEqual(lines[line - 1], text)

    def test_a_heading_inside_a_code_fence_is_text(self):
        s = parse(
            SPEC.replace("Loans are kept", "```\n## Not a section\n```\nLoans are kept")
        )
        self.assertEqual(s.faults, [])

    def test_imported_id_shapes(self):
        for rid in ("FR-27.1", "ABC-SEC-002", "NFR-1.60", "AM-PRIV-001-AC1"):
            text = SPEC.replace("LEND-1", rid).replace("prefix: LEND\n", "")
            self.assertEqual(parse(text).items[0].id, rid)


class Imports(unittest.TestCase):
    def test_SDD_41_only_the_standard_library(self):
        for path in (ROOT / "sdd").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module]
                for name in names:
                    self.assertIn(
                        name.split(".")[0], sys.stdlib_module_names, path.name
                    )


if __name__ == "__main__":
    unittest.main()
