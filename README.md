# sdd-framework-v2

A spec framework for one owner who directs coding agents. You write one Markdown file that says what a product must do. The `sdd` command checks it, records your approval, splits it into jobs an agent can finish, and shows which requirements the finished code proves.

It needs Python 3.11 or later and git. It has no other dependencies.

## Install

```bash
git clone https://github.com/kennylhilljr/sdd-framework-v2
export PATH="$PWD/sdd-framework-v2/bin:$PATH"
sdd --version
```

The `export` line lasts until you close the terminal. Add it to your shell profile, with the full path, to keep it.

## From an empty folder to jobs

The example is a small app that lends library books. Start a repository and ask for a template.

```bash
mkdir library
cd library
git init
sdd new loans --title "Lend and return books" --files library/loans.py,tests/test_borrow.py --requirements 6
```

The tool picks the smallest of three sizes that fits the files and counts you give it. Here that is `small`, which is meant to stay under a page. It writes `specs/loans.md` with a TODO in each place you must fill in. Until they are gone, `sdd check loans` reports them as errors.

Replace the template with a finished spec. This command does it for the example:

```bash
cat > specs/loans.md <<'END'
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
END
sdd check loans
```

The check should end with `0 errors`. A few things to know when you write your own:

- Each requirement has an ID that never changes, and its sentence follows a fixed pattern. A "When" sentence names the "If" sentences that cover its failures.
- `prefix` is the start of every ID. The template takes it from the name, and you may change it, as the example does.
- A small spec needs only Why, Requirements and Jobs. The other sections are optional.
- A line under Values gives a number a name. A job shows it when one of its requirements uses that name.
- In a job, `files` is everything the agent may change, including empty files such as `library/__init__.py`. `lines` is an estimate, and more than 400 is an error. `needs` names jobs that come first. `run` is the command that decides whether the job is done.

[The format page](docs/format.md) has every rule.

Read the spec once more, then approve it under your own name:

```bash
sdd approve loans --by "Your name"
sdd jobs loans
```

The approval is a hash of the exact text. If anyone edits the spec, `sdd jobs` refuses to print until you approve again. Without `--key` the name is only a claim, and the tool says so.

You now have two jobs. Before you hand them to an agent, try their commands:

```bash
sdd preflight loans
```

Preflight copies the repository to a clean folder, turns the network off and runs each command. It expects them to fail because the feature is missing. A command that already passes, or that cannot run at all, stops the job. If the tool says `not isolated`, your system cannot block the network for a command. This happens inside some sandboxes and containers. Add `--weak` to go on without that protection. `sdd evidence` and `sdd break` follow the same rule.

Commit the spec and its approval file before the work starts. From here on the tool reads the last commit.

## After the work

Agents put the requirement ID in each test name, such as `test_LEND_1_records_a_loan_for_21_days`, and a comment such as `# sdd: LEND-1` above the code that decides the behavior. The compiled jobs tell them to. A finished version of the example is in [examples/library](examples/library).

| Command | What it answers |
| --- | --- |
| `sdd evidence loans` | Which requirements have a test that ran and passed? The tool runs the tests itself, in a clean copy of the last commit |
| `sdd break loans` | Would those tests notice a fault? It breaks the marked code on purpose and runs them again |
| `sdd trace LEND-1` | Which jobs, tests, code, commits and pull requests belong to this ID? |
| `sdd change loans` | What differs from the approved text, and which jobs does that open? |
| `sdd jobs loans --foreman` | The same jobs as a plan for [Foreman](https://github.com/kennylhilljr/foreman) |
| `sdd import docs/old-spec.md` | Which requirements does an existing document hold? It writes nothing unless you add `--write` |

Every command takes `--json`. Exit code 0 means good, 1 means it found a problem, and 2 means it could not run.

The tests run with `python3 -m unittest` by default. For another runner, add an `sdd.json` that names the command and the JUnit report it writes. This one works for Node:

```json
{
  "test": "node --test --test-reporter=junit --test-reporter-destination=junit.xml",
  "report": "junit.xml"
}
```

[The format page](docs/format.md#settings) lists the other settings.

## Use it from an agent

For Claude Code, copy `addons/claude/SKILL.md` to `.claude/skills/sdd/SKILL.md` in your project. For Codex, add the text of `addons/codex/AGENTS.md` to your project's `AGENTS.md`. Both files only say when to run which command.

## How well it works

It was measured against an earlier, private framework by the same owner. [The results page](docs/results.md) has the targets, the numbers and their limits.

| Measure | This one | Earlier one | Target met |
| --- | --- | --- | --- |
| Planted spec faults found by code | 21 of 45 | 3 of 45 | no |
| False alarms by code on clean specs | 5 of 15 | 0 of 15 | no |
| Planted faults found when a model also reads the spec | 43 of 45 | 43 of 45 | yes |
| Words a person must read, median of three small projects | 596 | 2,795 | yes |
| Model tokens, same projects | 85,174 | 163,574 | yes |
| Questions to the owner, same projects | 8 | 24 | yes |
| Minutes from request to finished code, same projects | 14 | 9 | none set |
| Must requirements whose test fails when the code is broken | 34 of 34 | 39 of 44 | in part |

The code check misses more than half of the planted faults, and a third of the clean specs got a false alarm. It is weakest at contradictions, where it found 3 of 15. So do not read `0 errors` as proof that a spec is sound. `sdd check --model COMMAND` sends the spec to a model of your choice and lists its findings apart from the exact ones.

## Work on this repository

`./check` runs every check offline. `./check --full` also breaks the tool's own code, which takes about ten minutes. The tool's own spec is [specs/sdd.md](specs/sdd.md), and [docs/progress.md](docs/progress.md) says where the work stands. [docs/research.md](docs/research.md) explains why it is built this way.

MIT license.
