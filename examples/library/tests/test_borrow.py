import datetime
import unittest

from library.loans import Library

TODAY = datetime.date(2030, 1, 1)


class Borrow(unittest.TestCase):
    def setUp(self):
        self.library = Library()

    def test_LEND_1_records_a_loan_for_21_days(self):
        self.library.borrow("atlas", "ada", TODAY)
        self.assertEqual(
            self.library.loans, {"atlas": ("ada", datetime.date(2030, 1, 22))}
        )

    def test_LEND_2_LEND_6_a_copy_on_loan_is_refused(self):
        self.library.borrow("atlas", "ada", TODAY)
        before = dict(self.library.loans)
        with self.assertRaisesRegex(ValueError, "^already on loan$"):
            self.library.borrow("atlas", "bo", TODAY)
        self.assertEqual(self.library.loans, before)

    def test_LEND_3_LEND_6_a_fourth_loan_is_refused(self):
        for copy in ("atlas", "novel", "poems"):
            self.library.borrow(copy, "ada", TODAY)
        before = dict(self.library.loans)
        with self.assertRaisesRegex(ValueError, "^limit reached$"):
            self.library.borrow("diary", "ada", TODAY)
        self.assertEqual(self.library.loans, before)
