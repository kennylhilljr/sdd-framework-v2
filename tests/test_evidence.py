import json
from functools import partial

from sdd.approve import approve
from sdd.evidence import changed, collect, link, read_results, trace, verdict
from sdd.mutate import strength
from sdd.preflight import preflight
from tests.helpers import Repo


class Evidence(Repo):
    def setUp(self):
        super().setUp()
        approve(self.spec(), "Owner", self.root)
        self.commit("approve")

    def row(self, result, rid):
        return next(r for r in result["requirements"] if r["id"] == rid)

    def test_SDD_22_runs_the_tests_and_links_them(self):
        r = collect(self.spec(), self.root)
        self.assertEqual((r["ok"], r["tests_run"], r["unproven"]), (True, 5, []))
        self.assertEqual(self.row(r, "LEND-6")["status"], "passed")
        self.assertEqual(len(self.row(r, "LEND-6")["tests"]), 2)
        self.assertTrue(all(j["done"] for j in r["jobs"]))

    def test_SDD_22_uncommitted_work_does_not_count(self):
        self.swap("library/loans.py", "days=21", "days=2")
        self.commit("break it")
        self.swap("library/loans.py", "days=2)", "days=21)")
        r = collect(self.spec(), self.root)
        self.assertEqual(self.row(r, "LEND-1")["status"], "failed")
        self.assertIn("uncommitted changes are not in the copy", r["notes"])

    def test_SDD_23_a_requirement_without_a_test_is_unproven(self):
        self.swap("tests/test_return.py", "test_LEND_5_", "test_")
        self.commit("lose the link")
        code, out = self.run_sdd("evidence", "loans")
        self.assertEqual((code, out["unproven"]), (1, ["LEND-5"]))
        self.assertEqual([j["done"] for j in out["jobs"]], [True, False])

    def test_SDD_23_no_result_is_not_a_pass(self):
        (self.root / "sdd.json").write_text('{"test": "echo all good"}')
        self.commit("a test command that lies")
        r = collect(self.spec(), self.root)
        self.assertEqual((r["ok"], len(r["unproven"])), (False, 6))

    def test_SDD_22_uses_the_report_file_of_another_runner(self):
        report = '<testsuite><testcase name="LEND-1 lends"/><testcase name="LEND-2"><error/></testcase></testsuite>'
        (self.root / "sdd.json").write_text(
            json.dumps({"test": f"echo '{report}' > out.xml", "report": "out.xml"})
        )
        self.commit("another runner")
        r = collect(self.spec(), self.root)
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
        self.assertEqual(self.run_sdd("evidence", "loans")[0], 0)
        self.assertTrue(strength(self.spec(), self.root, ["LEND-3"])["ok"])
        settings["setup"] = ["echo no such package; exit 3"]
        (self.root / "sdd.json").write_text(json.dumps(settings))
        self.commit("setup that fails")
        for call in (collect, strength, partial(preflight, weak=True)):
            with self.assertRaisesRegex(
                ValueError, "setup failed.*\n.*no such package"
            ):
                call(self.spec(), self.root)

    def test_SDD_22_an_old_report_is_not_a_result(self):
        (self.root / "out.xml").write_text(
            '<testsuite><testcase name="LEND-1"/></testsuite>'
        )
        (self.root / "sdd.json").write_text(
            json.dumps({"test": "true", "report": "out.xml"})
        )
        self.commit("a stale report")
        self.assertEqual(collect(self.spec(), self.root)["tests_run"], 0)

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
