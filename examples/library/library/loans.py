"""Who has which copy, and until when."""

import datetime


class Library:
    def __init__(self):
        self.loans = {}

    def borrow(self, copy, member, today):
        # sdd: LEND-2, LEND-6
        if copy in self.loans:
            raise ValueError("already on loan")
        # sdd: LEND-3, LEND-6
        if sum(who == member for who, _ in self.loans.values()) >= 3:
            raise ValueError("limit reached")
        # sdd: LEND-1
        self.loans[copy] = (member, today + datetime.timedelta(days=21))

    def give_back(self, copy):
        # sdd: LEND-5
        if copy not in self.loans:
            raise ValueError("not on loan")
        # sdd: LEND-4
        self.loans.pop(copy)
