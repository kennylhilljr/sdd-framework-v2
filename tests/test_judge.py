import json
import shlex

from sdd.judge import ask
from tests.helpers import Repo


class Judge(Repo):
    def ask(self, answer):
        return self.run_sdd(
            "check", "--model", f"cat > /dev/null; printf %s {shlex.quote(answer)}"
        )

    def test_SDD_11_an_opinion_is_kept_apart(self):
        found = [
            {
                "class": "vague",
                "ids": ["LEND-1"],
                "quote": "on the shelf",
                "why": "which shelf",
            }
        ]
        code, out = self.ask("Here: " + json.dumps(found))
        self.assertEqual((code, out["findings"]), (0, []))
        self.assertEqual(out["model"][str(self.path)]["findings"], found)

    def test_SDD_12_a_quote_that_is_not_in_the_spec_is_dropped(self):
        code, out = self.ask(
            json.dumps(
                [{"class": "vague", "ids": [], "quote": "never written", "why": "x"}]
            )
        )
        self.assertEqual(out["model"][str(self.path)], {"findings": [], "dropped": 1})

    def test_SDD_31_a_model_that_never_answers_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no answer within 1 second"):
            ask(self.spec(), "exec sleep 5", timeout=1)

    def test_an_answer_without_json_is_an_error(self):
        self.assertEqual(self.ask("I think it is fine")[0], 2)
