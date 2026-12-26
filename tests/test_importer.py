import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from sdd.cli import main
from sdd.importer import drafts, read, write
from sdd.spec import parse

DOC = """# Reading room

## Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | The room shall count visitors | P1 |
| FR-2 | The room shall print a \\| sign | P3 |

- **FR-3.1** The lamp shall go off at 22:00. *AC: read the lamp state at 22:01.*
- **US1**: not an ID in this format

## What must never happen

| ID | Must never |
| --- | --- |
| INV-1 | Lose a count |

FR-1 leans on FR-9.

## History

| ID | Status | Replaced by | Reason |
| --- | --- | --- | --- |
| FR-4 | retired | FR-1 | merged |
"""


class Import(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = self.root / "room.md"
        self.doc.write_text(DOC)

    def test_SDD_29_finds_every_requirement(self):
        r = read([self.doc])
        self.assertEqual(
            [(i["id"], i["line"]) for i in r["items"]],
            [("FR-1", 7), ("FR-2", 8), ("FR-3.1", 10), ("INV-1", 17)],
        )
        self.assertEqual(r["items"][1]["text"], "The room shall print a | sign")
        self.assertEqual(
            [i["priority"] for i in r["items"]], ["must", "could", "must", "must"]
        )
        self.assertEqual(
            [(x["id"], x["replaced"]) for x in r["retired"]], [("FR-4", ["FR-1"])]
        )

    def test_SDD_29_the_command_writes_only_with_write(self):
        def run(*more):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["import", str(self.doc), "--root", str(self.root), *more])
            return code, out.getvalue()

        code, text = run()
        self.assertEqual(code, 0)
        self.assertIn("FR-3.1 The lamp shall go off at 22:00.", text)
        self.assertFalse((self.root / "specs").exists())
        self.assertIn("wrote specs/room.md", run("--write")[1])
        self.assertIn("left alone, it exists: specs/room.md", run("--write")[1])
        got = json.loads(run("--write", "--json")[1])
        self.assertEqual((got["written"], got["kept"]), ([], ["specs/room.md"]))

    def test_SDD_29_a_retired_range_keeps_each_id(self):
        self.doc.write_text(
            "| ID | Note |\n| --- | --- |\n| FR-9.08 to FR-9.11, FR-9.20 | Reserved after a scope change |\n"
        )
        r = read([self.doc])
        self.assertEqual(
            sorted(x["id"] for x in r["retired"]),
            ["FR-9.08", "FR-9.09", "FR-9.10", "FR-9.11", "FR-9.20"],
        )
        self.assertEqual((r["items"], r["undefined"]), ([], []))

    def test_SDD_29_a_wrapped_bullet_is_read_whole(self):
        self.doc.write_text(
            "- **FR-1** The library shall record a loan\n  for that member.\n  - a detail\n- **FR-2** The lamp shall go off.\n\n  Prose.\n"
        )
        self.assertEqual(
            [i["text"] for i in read([self.doc])["items"]],
            [
                "The library shall record a loan for that member.",
                "The lamp shall go off.",
            ],
        )

    def test_SDD_29_a_document_with_only_retired_ids_gets_a_draft(self):
        self.doc.write_text(
            "# History\n\n| ID | Status | Replaced by | Reason |\n| --- | --- | --- | --- |\n| FR-4 | retired | FR-1 | merged |\n"
        )
        self.assertEqual(
            list(parse(drafts(read([self.doc]))["room.md"]).retired), ["FR-4"]
        )

    def test_SDD_30_lists_an_id_that_nothing_defines(self):
        self.assertEqual([u["id"] for u in read([self.doc])["undefined"]], ["FR-9"])

    def test_SDD_29_a_draft_keeps_ids_and_text(self):
        s = parse(drafts(read([self.doc]))["room.md"])
        self.assertEqual(s.faults, [])
        self.assertEqual(
            [(i.id, i.kind) for i in s.items],
            [
                ("FR-1", "requirement"),
                ("FR-2", "requirement"),
                ("FR-3.1", "requirement"),
                ("INV-1", "never"),
            ],
        )
        self.assertEqual(list(s.retired), ["FR-4"])

    def test_SDD_29_SDD_34_writes_only_when_told_and_never_over_a_file(self):
        r = read([self.doc])
        self.assertFalse((self.root / "specs").exists())
        self.assertEqual(write(r, self.root), (["specs/room.md"], []))
        (self.root / "specs/room.md").write_text("mine")
        self.assertEqual(write(r, self.root), ([], ["specs/room.md"]))
        self.assertEqual((self.root / "specs/room.md").read_text(), "mine")
