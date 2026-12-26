import os
import unittest
from pathlib import Path
from unittest import mock

from sdd import preflight as p
from sdd.preflight import preflight, sort
from sdd.sandbox import clean_copy, isolation, run
from tests.helpers import Repo


class Sorting(unittest.TestCase):
    def test_SDD_20_sorts_each_kind_of_failure(self):
        files = {"library/loans.py", "tests/test_loans.py"}
        for code, out, want in (
            (0, "", "already passing"),
            (1, "ModuleNotFoundError: No module named 'library'", "feature missing"),
            (
                1,
                "ModuleNotFoundError: No module named 'tests.test_loans'",
                "feature missing",
            ),
            (1, "AssertionError: 1 != 2\nFAILED (failures=1)", "feature missing"),
            (
                2,
                "python3: can't open file '/x/repo/library/loans.py': [Errno 2]",
                "feature missing",
            ),
            (1, "ModuleNotFoundError: No module named 'flask'", "cannot run here"),
            (127, "bash: pytest: command not found", "cannot run here"),
            (
                1,
                "curl: (6) Could not resolve host: example.invalid\nFAILED",
                "cannot run here",
            ),
            (1, "something odd", "unclear"),
            (124, "", "unclear"),
        ):
            with self.subTest(out or code):
                self.assertEqual(sort(code, out, files)[0], want)

    def test_SDD_20_an_empty_submodule_cannot_run_here(self):
        self.assertEqual(
            sort(1, "FAILED vendor/data/x.json", set(), ["vendor/data"])[0],
            "cannot run here",
        )


class Preflight(Repo):
    def without_code(self):
        for name in (
            "library/loans.py",
            "library/__init__.py",
            "tests/test_borrow.py",
            "tests/test_return.py",
            "tests/__init__.py",
        ):
            (self.root / name).unlink()
        self.commit("only the spec")

    def test_SDD_20_a_new_feature_is_ready_to_start(self):
        self.without_code()
        r = preflight(self.spec(), self.root, weak=True)
        self.assertEqual(
            [(j["key"], j["ok"], j["commands"][0]["verdict"]) for j in r["jobs"]],
            [
                ("borrow", True, "feature missing"),
                ("give-back", True, "feature missing"),
            ],
        )
        self.assertTrue(r["ok"])

    def test_SDD_42_a_command_that_already_passes_is_not_ready(self):
        self.assertEqual(self.run_sdd("preflight", "loans", "--weak")[0], 1)

    def test_SDD_42_a_command_that_cannot_run_is_not_ready(self):
        self.without_code()
        self.swap(
            "specs/loans.md",
            "python3 -m unittest tests.test_return",
            "no-such-tool-here tests",
        )
        r = preflight(self.spec(), self.root, weak=True)
        self.assertEqual([j["ok"] for j in r["jobs"]], [True, False])
        self.assertFalse(r["ok"])

    def test_SDD_21_without_isolation_it_fails_unless_told(self):
        self.without_code()
        with mock.patch.object(p, "isolation", return_value=None):
            r = preflight(self.spec(), self.root)
            self.assertEqual((r["ok"], r["isolated"], r["jobs"]), (False, False, []))
            self.assertTrue(preflight(self.spec(), self.root, weak=True)["ok"])

    def test_SDD_35_the_working_copy_stays_as_it_is(self):
        self.swap(
            "specs/loans.md",
            "python3 -m unittest tests.test_return",
            "echo x > library/loans.py; rm -r tests; false",
        )
        self.commit("a command that writes")
        before = self.files()
        preflight(self.spec(), self.root, weak=True)
        self.run_sdd("break", "loans", "--id", "LEND-4", "--weak")
        self.assertEqual(self.files(), before)

    def test_SDD_20_the_home_folder_is_empty(self):
        with clean_copy(self.root) as (work, _):
            self.assertEqual(run("ls -A ~", work), (0, ""))

    @unittest.skipUnless(
        isolation(),
        "this system cannot block the network, or a sandbox is already active",
    )
    def test_SDD_20_the_network_and_the_real_home_are_blocked(self):
        with clean_copy(self.root) as (work, _):
            code, out = run(
                "python3 -c 'import socket; socket.create_connection((\"192.0.2.1\", 80), 3)'",
                work,
            )
            self.assertNotEqual(code, 0)
            self.assertRegex(out, "not permitted|unreachable")
            server = "import socket; s = socket.create_server(('127.0.0.1', 0)); socket.create_connection(s.getsockname(), 3)"
            self.assertEqual(run(f'python3 -c "{server}"', work), (0, ""))
            if isolation() == "sandbox-exec":
                self.assertNotEqual(
                    run(f"ls {Path(os.path.expanduser('~'), 'Documents')}", work)[0], 0
                )

    def test_a_command_that_hangs_is_stopped(self):
        with clean_copy(self.root) as (work, _):
            self.assertEqual(run("sleep 30", work, timeout=1)[0], 124)
