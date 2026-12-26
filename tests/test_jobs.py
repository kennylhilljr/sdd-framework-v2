import json

from sdd.approve import approve
from sdd.jobs import compile_jobs, foreman
from tests.helpers import Repo
from tests.test_repo import fit


class Jobs(Repo):
    def test_SDD_16_a_job_has_every_field(self):
        first, second = compile_jobs(self.spec())
        self.assertEqual(first["title"], "Borrow a copy [LEND-1 LEND-2 LEND-3 LEND-6]")
        self.assertEqual(
            (second["key"], second["depends_on"], second["requirements"]),
            ("give-back", ["borrow"], ["LEND-4", "LEND-5"]),
        )
        self.assertEqual(
            second["acceptance"], ["python3 -m unittest tests.test_return"]
        )
        self.assertEqual(second["files"], ["library/loans.py", "tests/test_return.py"])
        self.assertIn(
            'LEND-5: If the returned copy has no loan, then the library shall refuse the return with "not on loan".',
            second["body"],
        )
        self.assertIn("LEND-6", second["body"].split("These must stay true:")[1])

    def test_SDD_16_jobs_come_after_what_they_need(self):
        text = self.path.read_text()
        head, one, two = (
            text.partition("### borrow")[0],
            "### borrow" + text.split("### borrow")[1].split("### give-back")[0],
            "### give-back" + text.split("### give-back")[1],
        )
        self.path.write_text(head + two + "\n" + one)
        self.assertEqual(
            [j["key"] for j in compile_jobs(self.spec())], ["borrow", "give-back"]
        )

    def test_SDD_17_no_jobs_without_a_valid_approval(self):
        self.assertEqual(self.run_sdd("jobs", "loans")[0], 1)
        approve(self.spec(), "Owner", self.root)
        code, out = self.run_sdd("jobs", "loans")
        self.assertEqual((code, len(out["jobs"])), (0, 2))
        self.swap("specs/loans.md", "Fines.", "Late fines.")
        code, out = self.run_sdd("jobs", "loans")
        self.assertEqual((code, "jobs" in out), (1, False))

    def test_SDD_18_risk_comes_from_paths(self):
        self.assertEqual(compile_jobs(self.spec())[0]["risk"], "normal")
        self.swap(
            "specs/loans.md",
            "library/loans.py, tests/test_return.py",
            "library/loans.py, library/login.py, tests/test_return.py",
        )
        job = compile_jobs(self.spec())[1]
        self.assertEqual((job["risk"], job["categories"]), ("high", ["secrets_auth"]))

    def test_SDD_16_a_plan_of_changed_jobs_stands_alone(self):
        self.swap(
            "specs/loans.md",
            "### give-back",
            "### shelf: Label the shelf\n\n- covers: LEND-6\n- files: library/shelf.py\n- needs: borrow\n- lines: 5\n- run: `false`\n\n### give-back",
        )
        self.swap(
            "specs/loans.md",
            "- needs: borrow\n- lines: 40",
            "- needs: shelf\n- lines: 40",
        )
        plan = foreman(self.spec(), ["give-back"])
        self.assertEqual({k: v for k, v in fit().faults(plan).items() if v}, {})
        self.assertIn(": 1 job from", plan["summary"])
        plan = foreman(self.spec(), ["borrow", "give-back"])
        self.assertEqual(plan["issues"][1]["depends_on"], ["borrow"])
        self.assertEqual({k: v for k, v in fit().faults(plan).items() if v}, {})

    def test_the_foreman_shape_has_exactly_its_fields(self):
        plan = foreman(self.spec())
        self.assertEqual(
            set(plan),
            {
                "summary",
                "contradictions",
                "assumptions",
                "design",
                "acceptance",
                "issues",
            },
        )
        for issue in plan["issues"]:
            self.assertEqual(
                set(issue),
                {"key", "title", "body", "files", "depends_on", "risk", "acceptance"},
            )
        json.dumps(plan)
