import json
import re
import subprocess
import sys

from sdd import template
from sdd.check import check
from sdd.spec import parse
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
        before = self.path.read_bytes()
        self.assertEqual(self.run_sdd("new", "loans")[0], 2)
        self.assertEqual(self.path.read_bytes(), before)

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
            ("evidence", "loans"),
            ("break", "loans", "--id", "LEND-4"),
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
