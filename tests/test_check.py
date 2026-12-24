import time
import unittest
from pathlib import Path

from sdd import risk
from sdd.check import check, errors
from sdd.spec import load, parse

ROOT = Path(__file__).resolve().parent.parent
HEAD = "---\nsdd: 1\nid: door\ntitle: Door lock\nsize: small\n---\n\n## Why\n\nKeys get lost.\n\n"
JOB = "### lock: Build the lock\n\n- covers: {ids}\n- files: lock.py, test_lock.py\n- lines: 90\n- run: `python3 -m unittest test_lock`\n"


def spec(*requirements, never=(), limits=(), before="", jobs=None):
    """A small spec around the given lines. Each line gets an ID unless it is a field."""
    out, ids = [HEAD, before, "## Requirements\n"], []

    def rows(lines):
        for x in lines:
            if x.startswith("  "):
                out.append(x)
            else:
                ids.append(f"D-{len(ids) + 1}")
                out.append(f"- **{ids[-1]}** {x}")

    rows(requirements)
    for title, lines in (("Must never", never), ("Limits", limits)):
        if lines:
            out.append(f"\n## {title}\n")
            rows(lines)
    out.append("\n## Jobs\n\n" + (jobs or JOB).format(ids=", ".join(ids)))
    return parse("\n".join(out))


def rules(s):
    return sorted({f["rule"] for f in errors(check([s]))})


class Rules(unittest.TestCase):
    def test_SDD_4_a_finding_has_rule_line_and_id(self):
        s = spec("The lock shall open quickly.")
        f = errors(check([s]))[0]
        self.assertEqual((f["rule"], f["id"]), ("vague", "D-1"))
        self.assertIn("**D-1**", s.raw.decode().splitlines()[f["line"] - 1])

    def test_a_sound_spec_has_no_findings(self):
        s = spec(
            "When a member shows a valid card, the lock shall open for 5 seconds.",
            "  - fails: D-2",
            "If the card is not valid, then the lock shall stay closed and log the card number.",
            never=["The lock shall never open while the fire test runs."],
        )
        self.assertEqual(check([s]), [])

    def test_SDD_6_opposite_responses(self):
        s = spec(
            "If the card has expired, then the lock shall accept the card.",
            "If the card has expired, then the lock shall reject the card.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_different_numbers(self):
        s = spec(
            "While the door is unlocked, the lock shall close the bolt after 5 seconds.",
            "While the door is unlocked, the lock shall close the bolt after 30 seconds.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_same_number_in_other_units_is_fine(self):
        s = spec(
            "While the door is unlocked, the lock shall close the bolt after 60 seconds.",
            "While the door is unlocked, the lock shall close the bolt after 1 minute.",
        )
        self.assertEqual(rules(s), [])

    def test_SDD_6_a_named_value_with_another_number(self):
        s = spec(
            "The lock shall keep an open time of 9 seconds for guests.",
            before="## Values\n\n- open time: 5 seconds\n",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_reversed_order(self):
        s = spec(
            "The lock shall write the log entry before opening the bolt.",
            "The lock shall open the bolt before writing the log entry.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_impossible_range(self):
        s = spec(
            "The lock shall keep at least 90 days of entries.",
            "The lock shall keep at most 30 days of entries.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_breaks_an_invariant(self):
        s = spec(
            "If a log entry is 30 days old, then the lock shall delete the log entry.",
            never=["The lock shall never delete a log entry."],
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_asks_for_something_ruled_out(self):
        s = spec(
            "The lock shall accept fingerprint readers.",
            before="## Not doing\n\n- Fingerprint readers.\n",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_two_destinations(self):
        s = spec(
            "The lock shall write the entry log to the local disk.",
            "The lock shall write the entry log to the building server.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_refusals_that_leave_no_number(self):
        s = spec(
            "If the code has fewer than 8 digits, then the lock shall refuse the code.",
            "If the code has more than 6 digits, then the lock shall refuse the code.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_overlapping_times(self):
        s = spec(
            "While the door has been open for less than 9 minutes, the lock shall sound no alarm.",
            "If the door has been open for 3 minutes, then the lock shall sound an alarm.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_removing_everything_against_a_fixed_keeping_time(self):
        s = spec(
            "If a member leaves, then the lock shall delete everything about that member.",
            "The lock shall keep each entry record for 3 years.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_6_conditions_that_cannot_meet_are_fine(self):
        for a, b in (
            (
                "While the hall is warmer than 30 degrees, the lock shall hold the door open.",
                "While the hall is colder than 10 degrees, the lock shall hold the door closed.",
            ),
            (
                "If a visitor with a badge knocks 3 times, then the lock shall wait 5 seconds.",
                "If a visitor without a badge knocks 3 times, then the lock shall wait 60 seconds.",
            ),
            (
                'While the mode is "day", the lock shall wait 5 seconds.',
                'While the mode is "night", the lock shall wait 60 seconds.',
            ),
        ):
            with self.subTest(a):
                self.assertEqual(rules(spec(a, b)), [])

    def test_SDD_7_a_name_used_in_three_requirements_is_not_vague(self):
        s = spec(
            "The lock shall print a small badge.",
            "The lock shall read a small badge.",
            "If a small badge is torn, then the lock shall refuse it.",
        )
        self.assertEqual(rules(s), [])

    def test_SDD_7_hedges_and_sizes_without_a_number(self):
        for text, word in (
            ("The lock shall open and may beep.", "may"),
            ("The lock shall store a large log.", "large"),
            ("The lock shall open quickly.", "quickly"),
        ):
            with self.subTest(text):
                found = errors(check([spec(text)]))
                self.assertEqual([f["rule"] for f in found], ["vague"])
                self.assertIn(repr(word), found[0]["message"])
        self.assertEqual(
            rules(spec("The lock shall store a large log, up to 10 MB.")), []
        )

    def test_SDD_7_single_quotes_and_conditions_are_not_vague(self):
        s = spec(
            "The lock shall show 'Quick entry' on its screen.",
            "If the bolt is open when it should be closed, then the lock shall sound an alarm.",
        )
        self.assertEqual(rules(s), [])

    def test_SDD_9_a_noun_that_looks_like_a_risky_verb_is_fine(self):
        s = spec(
            "When a member resets the lock, the lock shall set its move counter to 0.",
            "  - fails: none: the counter is in memory",
        )
        self.assertEqual(rules(s), [])

    def test_SDD_6_an_order_told_with_and_then(self):
        s = spec(
            "The lock shall close the inner door before it opens the outer door.",
            "The lock shall open the outer door and then close the inner door.",
        )
        self.assertEqual(rules(s), ["conflict"])

    def test_SDD_9_an_action_that_leaves_the_program_can_fail(self):
        s = spec(
            "When a member leaves, the lock shall send a message to the office.",
            "  - fails: none: it always works",
        )
        self.assertEqual(rules(s), ["no-failure"])

    def test_SDD_6_different_conditions_are_fine(self):
        s = spec(
            "If the battery is under 20 percent, then the lock shall show a yellow light.",
            "If the battery is under 5 percent, then the lock shall show a red light.",
        )
        self.assertEqual(rules(s), [])

    def test_SDD_7_quoted_text_is_not_vague(self):
        self.assertEqual(
            rules(
                spec(
                    'If the card fails, then the lock shall show "Please try again soon".'
                )
            ),
            [],
        )
        self.assertEqual(
            rules(spec("If the card fails, then the lock shall ask again soon.")),
            ["vague"],
        )

    def test_SDD_8_untestable(self):
        self.assertEqual(rules(spec("The lock shall support guests.")), ["untestable"])
        self.assertEqual(rules(spec("The lock opens.")), ["untestable"])
        self.assertEqual(
            rules(
                spec(
                    "The lock shall open.",
                    limits=[
                        "The lock shall open in the time a person expects.",
                        "  - measure: a stopwatch",
                    ],
                )
            ),
            ["untestable"],
        )
        self.assertEqual(
            rules(
                spec(
                    "The lock shall open.",
                    limits=["The lock shall open within 2 seconds."],
                )
            ),
            ["untestable"],
        )

    def test_SDD_9_missing_failure_case(self):
        self.assertEqual(
            rules(spec("When a card is shown, the lock shall open.")), ["no-failure"]
        )
        self.assertEqual(
            rules(
                spec(
                    "When a card is shown, the lock shall open.",
                    "  - fails: none: the reader checks it first",
                )
            ),
            [],
        )

    def test_SDD_10_open_questions(self):
        self.assertEqual(
            rules(
                spec(
                    "The lock shall open.", before="## Questions\n\n- [ ] Which door?\n"
                )
            ),
            ["open-question"],
        )
        self.assertEqual(
            rules(spec("The lock shall open for TBD seconds.")), ["open-question"]
        )
        found = errors(
            check([spec("The lock shall open the left door? or the right?")])
        )
        self.assertEqual(
            [(f["rule"], f["id"]) for f in found], [("open-question", "D-1")]
        )
        self.assertIn("the left door?", found[0]["message"])
        self.assertEqual(rules(spec('The lock shall show "Open?" on its screen.')), [])

    def test_SDD_40_a_waiver_stays_visible(self):
        s = spec(
            "The lock shall open quickly.",
            "  - allow: vague: the display text is fixed by the maker",
        )
        self.assertEqual(errors(check([s])), [])
        self.assertEqual(
            [(f["severity"], f["reason"]) for f in check([s])],
            [("waived", "the display text is fixed by the maker")],
        )

    def test_two_specs_share_ids_and_conflicts(self):
        a, b = (
            spec("The lock shall keep entries for 30 days."),
            spec("The lock shall keep entries for 90 days."),
        )
        b.path = "other.md"
        self.assertEqual(
            {f["rule"] for f in errors(check([a, b]))}, {"duplicate", "conflict"}
        )


class Jobs(unittest.TestCase):
    def found(self, jobs):
        return " ".join(
            f["message"]
            for f in errors(check([spec("The lock shall open.", jobs=jobs)]))
        )

    def test_SDD_19_shared_file_needs_a_dependency(self):
        two = (
            JOB
            + "\n### log: Log\n\n- covers: {ids}\n- files: lock.py\n{needs}- lines: 9\n- run: `python3 -m unittest test_lock`\n"
        )
        self.assertIn("both change lock.py", self.found(two.replace("{needs}", "")))
        self.assertEqual("", self.found(two.replace("{needs}", "- needs: lock\n")))

    def test_SDD_19_limits_and_commands(self):
        self.assertIn("Split it", self.found(JOB.replace("lines: 90", "lines: 401")))
        self.assertEqual("", self.found(JOB.replace("lines: 90", "lines: 400")))
        for bad, why in (
            ("curl example.test", "network"),
            ("npm ci && npm test", "network"),
            ("make test || true", "cannot fail"),
            ("ls ~/x", "outside"),
        ):
            self.assertIn(
                why, self.found(JOB.replace("python3 -m unittest test_lock", bad))
            )

    def test_SDD_19_loop_and_wildcard(self):
        self.assertIn(
            "depends on itself",
            self.found(JOB.replace("- lines", "- needs: lock\n- lines")),
        )
        self.assertIn(
            "exact path", self.found(JOB.replace("files: lock.py", "files: src/*.py"))
        )


class Size(unittest.TestCase):
    def test_SDD_3_from_scope_and_risk(self):
        self.assertEqual(risk.size(5, 2, ["a.py"])[0], "small")
        self.assertEqual(risk.size(9, 2, ["a.py"])[0], "standard")
        self.assertEqual(risk.size(2, 1, ["app/auth.py"])[0], "standard")
        self.assertEqual(risk.size(2, 1, ["db/migrations/1.sql"])[0], "full")
        self.assertEqual(risk.size(41, 2, ["a.py"])[0], "full")

    def test_a_small_spec_with_a_risky_file_is_refused(self):
        self.assertEqual(
            rules(
                spec(
                    "The lock shall open.",
                    jobs=JOB.replace("lock.py, ", "app/auth.py, "),
                )
            ),
            ["section", "size"][1:],
        )

    def test_SDD_36_risk_only_goes_up(self):
        self.assertEqual(risk.risk(["app/login.py"], "normal"), "high")
        self.assertEqual(risk.risk(["a.py"], "high"), "high")
        self.assertEqual(risk.risk(["a.py"]), "normal")


class Speed(unittest.TestCase):
    def test_SDD_37_checks_this_repository_in_time(self):
        s = load(ROOT / "specs/sdd.md")
        self.assertGreaterEqual(len(s.items), 40)
        # CPU time: the check only computes, and a busy machine must not fail it.
        began = time.process_time()
        check([s])
        self.assertLess(time.process_time() - began, 2)


if __name__ == "__main__":
    unittest.main()
