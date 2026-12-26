import json
import shutil
from unittest import mock

from sdd import sandbox
from sdd.approve import approve
from sdd.evidence import changed, collect, link, read_results, trace, verdict
from sdd.links import scan
from sdd.mutate import strength
from sdd.preflight import preflight
from tests.helpers import Repo, git


class Evidence(Repo):
    def setUp(self):
        super().setUp()
        approve(self.spec(), "Owner", self.root)
        self.commit("approve")

    def row(self, result, rid):
        return next(r for r in result["requirements"] if r["id"] == rid)

    def test_SDD_22_runs_the_tests_and_links_them(self):
        r = collect(self.spec(), self.root, weak=True)
        self.assertEqual((r["ok"], r["tests_run"], r["unproven"]), (True, 5, []))
        self.assertEqual(self.row(r, "LEND-6")["status"], "passed")
        self.assertEqual(len(self.row(r, "LEND-6")["tests"]), 2)
        self.assertTrue(all(j["done"] for j in r["jobs"]))

    def test_SDD_22_uncommitted_work_does_not_count(self):
        self.swap("library/loans.py", "days=21", "days=2")
        self.commit("break it")
        self.swap("library/loans.py", "days=2)", "days=21)")
        r = collect(self.spec(), self.root, weak=True)
        self.assertEqual(self.row(r, "LEND-1")["status"], "failed")
        self.assertIn("uncommitted changes are not in the copy", r["notes"])

    def test_SDD_23_a_requirement_without_a_test_is_unproven(self):
        self.swap("tests/test_return.py", "test_LEND_5_", "test_")
        self.commit("lose the link")
        code, out = self.run_sdd("evidence", "loans", "--weak")
        self.assertEqual((code, out["unproven"]), (1, ["LEND-5"]))
        self.assertEqual([j["done"] for j in out["jobs"]], [True, False])

    def test_SDD_23_no_result_is_not_a_pass(self):
        (self.root / "sdd.json").write_text('{"test": "echo all good"}')
        self.commit("a test command that lies")
        r = collect(self.spec(), self.root, weak=True)
        self.assertEqual((r["ok"], len(r["unproven"])), (False, 6))

    def test_SDD_22_uses_the_report_file_of_another_runner(self):
        report = '<testsuite><testcase name="LEND-1 lends"/><testcase name="LEND-2"><error/></testcase></testsuite>'
        (self.root / "sdd.json").write_text(
            json.dumps({"test": f"echo '{report}' > out.xml", "report": "out.xml"})
        )
        self.commit("another runner")
        r = collect(self.spec(), self.root, weak=True)
        self.assertEqual(
            [x["status"] for x in r["requirements"]][:3],
            ["passed", "failed", "no test"],
        )

    def test_SDD_22_SDD_25_setup_runs_first_and_its_failure_is_reported(self):
        settings = {
            "setup": ["touch ready"],
            "test": "test -f ready && python3 -m unittest -v",
        }
        (self.root / "sdd.json").write_text(json.dumps(settings))
        self.commit("tests that need setup")
        self.assertEqual(self.run_sdd("evidence", "loans", "--weak")[0], 0)
        self.assertTrue(strength(self.spec(), self.root, ["LEND-3"], weak=True)["ok"])
        settings["setup"] = ["echo no such package; exit 3"]
        (self.root / "sdd.json").write_text(json.dumps(settings))
        self.commit("setup that fails")
        for call in (collect, strength, preflight):
            with self.assertRaisesRegex(
                ValueError, "setup failed.*\n.*no such package"
            ):
                call(self.spec(), self.root, weak=True)

    def test_SDD_22_an_old_report_is_not_a_result(self):
        (self.root / "out.xml").write_text(
            '<testsuite><testcase name="LEND-1"/></testsuite>'
        )
        (self.root / "sdd.json").write_text(
            json.dumps({"test": "true", "report": "out.xml"})
        )
        self.commit("a stale report")
        self.assertEqual(collect(self.spec(), self.root, weak=True)["tests_run"], 0)

    def test_SDD_22_reads_a_junit_report(self):
        rows = read_results(
            '<testsuites><testsuite><testcase classname="a" name="LEND-1 records"/><testcase classname="a" name="LEND-2"><failure/></testcase><testcase name="LEND-10"><skipped/></testcase></testsuite></testsuites>'
        )
        got = {
            k: verdict(v)
            for k, v in link(["LEND-1", "LEND-2", "LEND-3", "LEND-10"], rows).items()
        }
        self.assertEqual(
            got,
            {
                "LEND-1": "passed",
                "LEND-2": "failed",
                "LEND-3": "no test",
                "LEND-10": "skipped",
            },
        )

    def test_SDD_22_reads_failures_with_output_between(self):
        rows = read_results(
            "test_LEND_1_x (t.T.test_LEND_1_x) ... noise\nFAIL\n\nFAIL: test_LEND_1_x (t.T.test_LEND_1_x)\n"
        )
        self.assertEqual([r["status"] for r in rows], ["failed"])

    def test_SDD_22_reads_a_pass_with_output_between(self):
        noisy = "test_LEND_1_x (t.T.test_LEND_1_x) ... WARNING:root:slow\nok\ntest_LEND_2_x (t.T.test_LEND_2_x) ... okay so far\nskipped 'later'\n"
        end = f"\n{'-' * 70}\nRan 2 tests in 0.001s\n\nOK\n"
        self.assertEqual(
            [r["status"] for r in read_results(noisy + end)], ["passed", "skipped"]
        )
        self.assertEqual(read_results(noisy), [], "a run that died proves nothing")

    def test_SDD_23_a_broken_report_is_not_a_result(self):
        (self.root / "sdd.json").write_text(
            json.dumps({"test": "echo '<testsuite><testc' > o.xml", "report": "o.xml"})
        )
        self.commit("a report that is cut short")
        code, out = self.run_sdd("evidence", "loans", "--weak")
        self.assertEqual((code, out["tests_run"]), (1, 0))
        self.assertIn("o.xml cannot be read", out["output"])

    def test_SDD_21_without_isolation_nothing_runs_unless_told(self):
        with mock.patch.object(sandbox, "isolation", return_value=None):
            for args in (("evidence", "loans"), ("break", "loans", "--id", "LEND-4")):
                with self.subTest(args):
                    code, out = self.run_sdd(*args)
                    self.assertEqual((code, out.get("isolated")), (1, False))
                    self.assertIn("not isolated", out["error"])
                    code, out = self.run_sdd(*args, "--weak")
                    self.assertEqual(code, 0)
                    self.assertIn("not isolated", " ".join(out["notes"]))

    def test_an_unknown_job_or_id_is_wrong_use(self):
        for args in (
            ("evidence", "loans", "--job", "typo"),
            ("preflight", "loans", "--job", "typo"),
            ("break", "loans", "--id", "LEND-99"),
        ):
            with self.subTest(args):
                code, out = self.run_sdd(*args, "--weak")
                self.assertEqual(code, 2)
                self.assertIn(args[-1], out["error"])

    def test_a_failed_clone_is_explained(self):
        with mock.patch.object(sandbox, "_git", return_value=str(self.root / "gone")):
            code, out = self.run_sdd("evidence", "loans", "--weak")
        self.assertEqual(code, 2)
        self.assertIn("does not exist", out["error"])

    def test_SDD_36_a_base_that_does_not_exist_is_an_error(self):
        code, out = self.run_sdd("evidence", "loans", "--weak", "--base", "typo")
        self.assertEqual(code, 2)
        self.assertIn("typo", out["error"])

    def test_SDD_36_a_missing_default_branch_is_noted(self):
        r = collect(self.spec(), self.root, weak=True)
        self.assertIsNone(r["change"])
        self.assertIn("no default branch", " ".join(r["notes"]))

    def test_SDD_36_a_file_name_outside_ascii_keeps_its_risk(self):
        path = self.root / f".github/workflows/caf{chr(233)}.yml"
        path.parent.mkdir(parents=True)
        path.write_text("on: push\n")
        self.commit("add a workflow")
        c = changed(self.spec(), self.root, "HEAD~1")
        self.assertEqual((c["risk"], c["categories"]), ("high", ["workflow_change"]))

    def test_SDD_22_links_tests_in_a_file_name_outside_ascii(self):
        path = self.root / f"tests/test_caf{chr(233)}.py"
        path.write_text("def test_LEND_1_x(): pass\n")
        names = [x["name"] for x in scan(self.root, ["LEND-1"])["LEND-1"]["tests"]]
        self.assertIn("test_LEND_1_x", names)

    def test_a_root_in_a_subfolder_uses_its_own_paths(self):
        top = self.root.parent / "top"
        top.mkdir()
        shutil.rmtree(self.root / ".git")
        self.root = self.root.rename(top / "library")
        self.path = self.root / "specs" / "loans.md"
        git(top, "init", "-q", "-b", "main")
        self.commit("start")
        self.swap("library/loans.py", "days=21", "days=20")
        (self.root / "extra.py").write_text("x = 1\n")
        (top / "deploy.sh").write_text("true\n")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "change")
        c = changed(self.spec(), self.root, "HEAD~1")
        self.assertEqual(c["outside_plan"], ["deploy.sh", "library/extra.py"])
        self.assertEqual(c["categories"], ["production_deploy"])

    def test_SDD_24_categories_come_from_paths(self):
        (self.root / "library/login.py").write_text("x = 1\n")
        self.commit("add a file")
        c = changed(
            self.spec(), self.root, "HEAD~1", claims=["migration", "secrets_auth"]
        )
        self.assertEqual(
            (
                c["categories"],
                c["risk"],
                c["unsupported_claims"],
                c["outside_plan"],
                c["lines"],
            ),
            (["secrets_auth"], "high", ["migration"], ["library/login.py"], 1),
        )

    def test_SDD_32_follows_an_id_everywhere(self):
        self.commit("Return a copy [LEND-4 LEND-5] (#12)")
        t = trace([self.spec()], "LEND-4", self.root)
        self.assertEqual(
            (t["jobs"], t["pull_requests"], len(t["commits"])), (["give-back"], [12], 1)
        )
        self.assertEqual(
            [x["name"] for x in t["tests"]], ["test_LEND_4_deletes_only_this_loan"]
        )
        self.assertEqual(t["code"][0]["file"], "library/loans.py")

    def test_SDD_33_an_unknown_id_ends_with_code_1(self):
        self.assertEqual(self.run_sdd("trace", "LEND-99")[0], 1)
