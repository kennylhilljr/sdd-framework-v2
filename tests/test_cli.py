import json
import re
import subprocess
import sys

from sdd import template
from sdd.check import check
from sdd.spec import load, parse
from tests.helpers import ROOT, Repo


class Commands(Repo):
    def test_SDD_1_new_writes_the_recommended_size(self):
        code, out = self.run_sdd("new", "returns")
        self.assertEqual((code, out["size"]), (0, "small"))
        code, out = self.run_sdd("new", "accounts", "--files", "app/login.py")
        self.assertEqual((code, out["size"]), (0, "standard"))
        self.assertIn("size: standard", (self.root / "specs/accounts.md").read_text())
        self.assertEqual(
            self.run_sdd("new", "store", "--files", "db/migrations/1.sql")[1]["size"],
            "full",
        )

    def test_SDD_2_SDD_34_new_never_overwrites(self):
        self.assertEqual(self.run_sdd("new", "fresh")[0], 0)
        for path in (self.path, self.root / "specs/fresh.md"):
            before = path.read_bytes()
            self.assertGreater(len(before), 100)
            code, out = self.run_sdd("new", path.stem)
            self.assertEqual(code, 2)
            self.assertIn("exists", out["error"])
            self.assertEqual(path.read_bytes(), before)

    def test_SDD_1_the_first_job_names_the_given_files(self):
        self.run_sdd("new", "coats", "--files", "coats.py, tests/test_coats.py")
        job = load(self.root / "specs/coats.md").jobs[0]
        self.assertEqual(
            (job.files, job.run),
            (
                ["coats.py", "tests/test_coats.py"],
                ["python3 -m unittest tests.test_coats"],
            ),
        )

    def test_a_placeholder_in_a_job_is_reported(self):
        self.swap("specs/loans.md", "Return a copy", "TODO title")
        found = self.run_sdd("check")[1]["findings"]
        self.assertEqual([f["rule"] for f in found], ["open-question"])
        self.assertIn('"TODO"', found[0]["message"])

    def test_SDD_1_new_works_in_an_empty_folder(self):
        self.root = self.root / "deep" / "empty"
        code, out = self.run_sdd("new", "book-shelf", "--size", "full")
        self.assertEqual((code, out["size"]), (0, "full"))
        s = load(out["path"])
        self.assertEqual((s.meta["title"], s.size), ("Book shelf", "full"))
        self.run_sdd("new", "other", "--title", "My title")
        self.assertEqual(load(self.root / "specs/other.md").meta["title"], "My title")

    def test_SDD_5_a_format_fault_is_reported_with_its_line(self):
        self.swap("specs/loans.md", "## Must never", "## Never ever")
        code, out = self.run_sdd("check")
        first = out["findings"][0]
        line = self.path.read_text().splitlines().index("## Never ever") + 1
        self.assertEqual((code, first["rule"], first["line"]), (1, "format", line))

    def test_SDD_1_a_template_follows_the_format_and_is_not_ready(self):
        for size in ("small", "standard", "full"):
            s = parse(template.text("loans", "Loans", size))
            self.assertEqual(s.faults, [])
            self.assertEqual({f["rule"] for f in check([s])} - {"open-question"}, set())

    def test_SDD_38_an_untouched_small_template_is_short(self):
        self.assertLessEqual(
            parse(template.text("loans", "Loans", "small")).words(), 250
        )

    def test_SDD_31_every_command_prints_one_json_object(self):
        self.run_sdd("approve", "loans", "--by", "Owner")
        for args in (
            ("check",),
            ("check", "loans"),
            ("jobs", "loans"),
            ("jobs", "loans", "--foreman"),
            ("change", "loans"),
            ("trace", "LEND-1"),
            ("import", str(self.path)),
            ("preflight", "loans", "--weak"),
            ("evidence", "loans", "--weak"),
            ("break", "loans", "--id", "LEND-4", "--weak"),
            ("check", "nothing"),
            ("new", "Bad Name"),
        ):
            with self.subTest(args):
                code, out = self.run_sdd(*args)
                self.assertEqual(out["ok"], code == 0)

    def test_SDD_4_a_bad_spec_ends_with_code_1(self):
        self.swap("specs/loans.md", "refuse the return", "quickly refuse the return")
        code, out = self.run_sdd("check")
        self.assertEqual((code, [f["rule"] for f in out["findings"]]), (1, ["vague"]))

    def test_a_missing_spec_is_wrong_use(self):
        self.assertEqual(self.run_sdd("check", "nothing")[0], 2)

    def test_both_launchers_work(self):
        for cmd in ([sys.executable, "-m", "sdd"], [sys.executable, "bin/sdd"]):
            p = subprocess.run(
                [*cmd, "check", "--json", "--root", str(self.root)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual((p.returncode, json.loads(p.stdout)["ok"]), (0, True))
        self.assertTrue(
            re.match(
                r"2\.",
                subprocess.run(
                    [sys.executable, "-m", "sdd", "--version"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                ).stdout,
            )
        )
