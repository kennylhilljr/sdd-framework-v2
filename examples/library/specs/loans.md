---
sdd: 1
id: loans
title: Lend and return books
size: small
prefix: LEND
---

# Lend and return books

## Why

A street library lends books from a shelf. Neighbors forget who has which copy, so books go missing.

## Not doing

- Fines.
- Reservations.

## Values

- loan period: 21 days

## Requirements

- **LEND-1** When a member borrows a copy that is on the shelf, the library shall record a loan that is due 21 days later.
  - fails: LEND-2, LEND-3
- **LEND-2** If the copy is already on loan, then the library shall refuse the request with "already on loan".
- **LEND-3** If the member already has 3 loans, then the library shall refuse the request with "limit reached".
- **LEND-4** When a member returns a copy, the library shall delete the loan.
  - fails: LEND-5
- **LEND-5** If the returned copy has no loan, then the library shall refuse the return with "not on loan".

## Must never

- **LEND-6** The library shall never change the loan of another copy when it refuses a request.

## Jobs

### borrow: Borrow a copy

Keep loans in memory, in one class.

- covers: LEND-1, LEND-2, LEND-3, LEND-6
- files: library/__init__.py, library/loans.py, tests/__init__.py, tests/test_borrow.py
- lines: 90
- run: `python3 -m unittest tests.test_borrow`

### give-back: Return a copy

- covers: LEND-4, LEND-5
- files: library/loans.py, tests/test_return.py
- needs: borrow
- lines: 40
- run: `python3 -m unittest tests.test_return`
