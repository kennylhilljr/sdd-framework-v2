# Suggested Linux workflow

This repository ships no workflow file. If you want one, save this as `.github/workflows/check.yml`. It has one Linux job, because GitHub bills each job as at least one minute and macOS minutes cost about ten times as much ([GitHub pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing)).

```yaml
name: check
on:
  pull_request:
concurrency:
  group: check-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - run: git remote set-head origin -a
      - run: ./check
```

This file has not been run on GitHub. `fetch-depth: 0` matters because `sdd evidence` compares the change with the default branch. The `set-head` line tells git which branch that is.

`sdd evidence` stops when the machine cannot block the network. Some Linux systems do not let ordinary users create the network namespace this needs. If that happens, `./check` ends with `not isolated`.
