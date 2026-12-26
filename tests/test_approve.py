import json
import shutil
import subprocess

from sdd import approve as approval
from sdd.approve import approve, change, old_tests, record_path, state
from tests.helpers import Repo, git


class Approval(Repo):
    def test_SDD_13_records_the_exact_text(self):
        rec = approve(self.spec(), "Owner", self.root)
        self.assertEqual(rec["sha256"], self.spec().sha256)
        self.assertEqual(
            (set(rec["requirements"]), set(rec["jobs"])),
            ({f"LEND-{n}" for n in range(1, 7)}, {"borrow", "give-back"}),
        )
        self.assertEqual(
            (rec["spec"], rec["commit"], rec["previous"]),
            ("loans", git(self.root, "rev-parse", "HEAD"), None),
        )
        self.assertEqual(rec["ids"], [f"LEND-{n}" for n in range(1, 7)])
        self.assertRegex(rec["approvals"][0]["date"], r"^\d{4}-\d\d-\d\d$")
        now = state(self.spec(), self.root)
        self.assertEqual(
            (now["valid"], now["signed"], now["by"]), (True, False, ["Owner"])
        )
        self.assertIn("not proven", now["why"])
        self.path.write_text(self.path.read_text() + "\n")
        self.assertFalse(state(self.spec(), self.root)["valid"])

    def test_SDD_14_a_spec_with_an_error_is_refused(self):
        self.swap("specs/loans.md", "delete the loan", "delete the loan soon")
        code, out = self.run_sdd("approve", "loans", "--by", "Owner")
        self.assertEqual((code, [f["id"] for f in out["findings"]]), (1, ["LEND-4"]))
        self.assertFalse(record_path(self.spec()).exists())

    def test_SDD_40_approval_shows_what_was_waived(self):
        self.swap(
            "specs/loans.md",
            "delete the loan.",
            "delete the loan soon.\n  - allow: vague: agreed with the members",
        )
        code, out = self.run_sdd("approve", "loans", "--by", "Owner")
        self.assertEqual(
            (code, out["findings"][0]["reason"]), (0, "agreed with the members")
        )

    def test_SDD_43_each_approver_counts_once(self):
        self.swap("specs/loans.md", "size: small", "size: small\napprovals: 2")
        for who, valid in (("Ada", False), ("Ada", False), ("Bo", True)):
            approve(self.spec(), who, self.root)
            self.assertEqual(state(self.spec(), self.root)["valid"], valid)

    def test_SDD_15_only_a_listed_signature_counts(self):
        keys = self.root.parent
        for name in ("owner", "stranger"):
            subprocess.run(
                [
                    "ssh-keygen",
                    "-q",
                    "-t",
                    "ed25519",
                    "-N",
                    "",
                    "-C",
                    name,
                    "-f",
                    str(keys / name),
                ],
                check=True,
            )
        (self.root / "signers").write_text("Owner " + (keys / "owner.pub").read_text())
        (self.root / "sdd.json").write_text(json.dumps({"signers": "signers"}))
        for key, valid in ((None, False), ("stranger", False), ("owner", True)):
            approve(self.spec(), "Owner", self.root, key and keys / key)
            self.assertEqual(state(self.spec(), self.root)["valid"], valid, key)

    def test_SDD_15_a_branch_cannot_switch_signatures_off(self):
        (self.root / "signers").write_text("")
        (self.root / "sdd.json").write_text(json.dumps({"signers": "signers"}))
        self.commit("ask for signatures")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(
            self.root,
            "symbolic-ref",
            "refs/remotes/origin/HEAD",
            "refs/remotes/origin/main",
        )
        (self.root / "sdd.json").write_text("{}")
        approve(self.spec(), "Owner", self.root)
        self.assertFalse(state(self.spec(), self.root)["valid"])

    def test_SDD_15_an_unknown_default_branch_is_not_taken_as_no_rule(self):
        (self.root / "signers").write_text("")
        (self.root / "sdd.json").write_text(json.dumps({"signers": "signers"}))
        self.commit("ask for signatures")
        git(self.root, "remote", "add", "origin", "https://example.invalid/x.git")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        (self.root / "sdd.json").write_text("{}")
        approve(self.spec(), "Owner", self.root)
        now = state(self.spec(), self.root)
        self.assertFalse(now["valid"])
        self.assertIn("git remote set-head origin -a", now["why"])

    def test_SDD_27_opens_only_the_affected_jobs(self):
        approve(self.spec(), "Owner", self.root)
        self.assertEqual(change(self.spec(), self.root)["jobs"], [])
        self.swap("specs/loans.md", '"not on loan"', '"no such loan"')
        got = change(self.spec(), self.root)
        self.assertEqual(
            [(r["id"], r["change"], r["jobs"]) for r in got["requirements"]],
            [("LEND-5", "changed", ["give-back"])],
        )
        self.assertEqual(
            got["requirements"][0]["tests"],
            ["test_LEND_5_a_copy_without_a_loan_is_refused"],
        )
        self.assertIn("library/loans.py", got["requirements"][0]["files"])
        self.assertEqual(got["jobs"], ["give-back"])
        approve(self.spec(), "Owner", self.root)
        self.assertEqual(change(self.spec(), self.root)["jobs"], ["give-back"])

    def test_SDD_27_a_used_value_reopens_its_requirement(self):
        self.swap("specs/loans.md", "due 21 days later", "due after the loan period")
        approve(self.spec(), "Owner", self.root)
        self.swap("specs/loans.md", "loan period: 21 days", "loan period: 14 days")
        self.assertEqual(change(self.spec(), self.root)["jobs"], ["borrow"])

    def test_a_test_older_than_its_requirement_is_listed(self):
        approve(self.spec(), "Owner", self.root)
        self.swap("specs/loans.md", '"not on loan"', '"no such loan"')
        self.commit("change the words")
        approve(self.spec(), "Owner", self.root)
        self.assertEqual(old_tests(self.spec(), self.root), ["LEND-5"])
        self.swap("tests/test_return.py", "not on loan", "no such loan")
        self.assertEqual(old_tests(self.spec(), self.root), [])

    def reword(self):
        self.swap("specs/loans.md", '"not on loan"', '"no such loan"')

    def test_a_test_committed_with_its_requirement_is_not_old(self):
        approve(self.spec(), "Owner", self.root)
        self.reword()
        self.swap("tests/test_return.py", "not on loan", "no such loan")
        self.commit("change the words and the test")
        approve(self.spec(), "Owner", self.root)
        self.assertEqual(old_tests(self.spec(), self.root), [])

    def test_a_squash_merge_does_not_make_a_test_old(self):
        approve(self.spec(), "Owner", self.root)
        self.reword()
        approve(self.spec(), "Owner", self.root)
        self.swap("tests/test_return.py", "not on loan", "no such loan")
        shutil.rmtree(self.root / ".git")
        git(self.root, "init", "-q", "-b", "main")
        self.commit("squashed")
        self.assertEqual(old_tests(self.spec(), self.root), [])

    def test_an_approval_without_test_hashes_still_works(self):
        first = approve(self.spec(), "Owner", self.root)
        self.reword()
        self.commit("change the words")
        approve(self.spec(), "Owner", self.root)
        path = record_path(self.spec())
        rec = json.loads(path.read_text())
        self.assertEqual(rec["previous"]["commit"], first["commit"])
        rec.pop("tests", None)
        rec["previous"].pop("tests", None)
        path.write_text(json.dumps(rec))
        self.assertEqual(old_tests(self.spec(), self.root), ["LEND-5"])
        self.swap("tests/test_return.py", "not on loan", "no such loan")
        self.commit("update the test")
        self.assertEqual(old_tests(self.spec(), self.root), [])
        rec["previous"]["commit"] = "0" * 40
        path.write_text(json.dumps(rec))
        self.assertEqual(old_tests(self.spec(), self.root), ["LEND-5"])
        self.assertIn(
            "is not in this repository", approval.lost_commit(self.spec(), self.root)
        )

    def test_SDD_28_a_lost_id_is_an_error(self):
        approve(self.spec(), "Owner", self.root)
        text = self.path.read_text()
        self.path.write_text(
            "\n".join(x for x in text.split("\n") if "**LEND-6**" not in x)
            .replace("LEND-3, LEND-6", "LEND-3")
            .replace("## Must never\n", "")
        )
        self.assertEqual(
            [f["rule"] for f in self.run_sdd("check", "loans")[1]["findings"]],
            ["lost-id"],
        )
        self.path.write_text(
            self.path.read_text()
            + "\n## Retired\n\n- **LEND-6** dropped: the other tests cover it\n"
        )
        self.assertEqual(self.run_sdd("check", "loans")[0], 0)
