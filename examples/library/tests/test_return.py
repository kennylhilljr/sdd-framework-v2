import datetime
import unittest

from library.loans import Library


class Return(unittest.TestCase):
    def test_LEND_4_deletes_only_this_loan(self):
        library = Library()
        library.borrow("atlas", "ada", datetime.date(2030, 1, 1))
        library.borrow("novel", "ada", datetime.date(2030, 1, 1))
        library.give_back("atlas")
        self.assertEqual(list(library.loans), ["novel"])

    def test_LEND_5_a_copy_without_a_loan_is_refused(self):
        with self.assertRaisesRegex(ValueError, "^not on loan$"):
            Library().give_back("atlas")
