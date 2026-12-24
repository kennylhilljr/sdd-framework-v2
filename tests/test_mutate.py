import unittest

from sdd.mutate import block, mutants, strength
from tests.helpers import Repo


class Blocks(unittest.TestCase):
    def test_SDD_25_a_marker_covers_the_block_below_it(self):
        lines = "# sdd: A-1\nif a == 1:\n    b()\nelse:\n    c()\nd()".split("\n")
        self.assertEqual(block(lines, 0), [1, 2, 3, 4])
        self.assertEqual(block(["x = 1  # sdd: A-1", "y = 2"], 0), [0])

    def test_SDD_25_words_in_strings_are_not_operators(self):
        found = mutants('# sdd: A-1\nx = "this and that"\n', "a.py", 0)
        self.assertNotIn('x = "this or that"', [m["now"] for m in found])
        self.assertIn('x = "broken"', [m["now"] for m in found])

    def test_SDD_25_breaks_other_languages(self):
        found = mutants(
            "// sdd: A-1\nif (a === 1 && b < 2) {\n  stop();\n}\n", "a.ts", 0
        )
        self.assertTrue(any("||" in m["now"] for m in found))
        self.assertTrue(any(">=" in m["now"] for m in found))


class Strength(Repo):
    def one(self, rid):
        return strength(self.spec(), self.root, [rid])["requirements"][0]

    def test_SDD_25_good_tests_notice(self):
        row = self.one("LEND-3")
        self.assertTrue(row["strong"], row)
        self.assertGreaterEqual(row["faults"], 3)

    def test_SDD_26_a_test_that_checks_nothing_is_weak(self):
        self.swap(
            "tests/test_return.py",
            'self.assertEqual(list(library.loans), ["novel"])',
            "self.assertTrue(library)",
        )
        self.commit("empty test")
        row = self.one("LEND-4")
        self.assertFalse(row["strong"])
        self.assertTrue(row["missed"])
        self.assertEqual(self.run_sdd("break", "loans", "--id", "LEND-4")[0], 1)

    def test_SDD_26_no_marker_or_no_test_is_weak(self):
        self.swap("library/loans.py", "# sdd: LEND-4", "# gone")
        self.swap("tests/test_return.py", "test_LEND_5_", "test_")
        self.commit("lose both")
        self.assertIn("no code", self.one("LEND-4")["why"])
        self.assertIn("no test", self.one("LEND-5")["why"])
