# Spec format, version 1

A spec is one Markdown file in `specs/`. People read it as prose. The `sdd` tool parses it with fixed rules and rejects anything it does not recognize.

## Front matter

Plain `key: value` lines between two `---` lines.

| Key | Needed | Meaning |
| --- | --- | --- |
| `sdd` | yes | Format version. Always `1` for this document |
| `id` | yes | Short lowercase name, the same as the file name |
| `title` | yes | One line |
| `size` | yes | `small`, `standard` or `full` |
| `prefix` | no | When set, every requirement ID must start with it |
| `approvals` | no | How many different people must approve. The default is 1 |

## Sections

Sections are `##` headings. Any other `##` heading is an error.

| Section | small | standard | full | Holds |
| --- | --- | --- | --- | --- |
| Why | yes | yes | yes | The problem, in prose |
| Not doing | optional | yes | yes | Bullets |
| Values | optional | optional | optional | `- loan period: 21 days`. One place for a number that several requirements use |
| Requirements | yes | yes | yes | Behavior, one item each |
| Must never | optional | yes | yes | Invariants, one item each |
| Limits | optional | optional | yes | Measurable limits, one item each |
| Design | optional | yes | yes | Prose |
| Decisions | optional | optional | yes | Bullets: what was chosen, what was rejected, and why |
| Undo | optional | optional | yes | How to back the change out |
| Questions | optional | optional | optional | Check boxes |
| Jobs | yes | yes | yes | The work, split into reviewable changes |
| Retired | optional | optional | optional | IDs that are no longer used |

## Requirements, invariants and limits

```markdown
- **LEND-1** When a member borrows an available book, the library shall record a loan for that member.
  - fails: LEND-2
- **LEND-2** If the book is already on loan, then the library shall refuse the loan with the message "already on loan".
```

An ID is capital letters and digits in groups joined by hyphens, ending in a number, such as `LEND-1`. Sub-numbers such as `FR-3.2` are accepted so that imported specs keep their IDs. An ID is never renumbered or used again.

Each requirement is one EARS sentence:

| Kind | Shape |
| --- | --- |
| Always true | The *system* shall *response*. |
| Event | When *trigger*, the *system* shall *response*. |
| State | While *state*, the *system* shall *response*. |
| Failure | If *trigger*, then the *system* shall *response*. |
| Option | Where *feature*, the *system* shall *response*. |

An item under Must never says "The *system* shall never *action*." An item under Limits holds a number with a unit.

Fields are indented bullets under the item:

| Field | On | Meaning |
| --- | --- | --- |
| `priority` | any | `must` (the default), `should` or `could` |
| `fails` | event requirements | The IDs of the failure requirements for this event, or `none: reason` |
| `measure` | limits | How the limit is measured. Needed on every limit |
| `allow` | any | `rule: reason`. Accepts one checker finding on this item. The approver sees it |
| `note` | any | Free text |

## Questions

`- [ ] text` is open and blocks approval. `- [x] text Answer: text` is answered.

## Jobs

```markdown
### loans: Record and refuse loans

Keep the store in memory.

- covers: LEND-1, LEND-2
- files: library/loans.py, tests/test_loans.py
- needs: none
- lines: 120
- run: `python3 -m unittest tests.test_loans`
```

| Field | Needed | Meaning |
| --- | --- | --- |
| `covers` | yes | Requirement IDs this job delivers |
| `files` | yes | Exact paths the job may change, with no wildcards |
| `needs` | no | Keys of jobs that must finish first |
| `run` | 1 to 4 | Acceptance command, from the repository root, with no network |
| `lines` | yes | Expected size of the change. More than 400 is an error |
| `risk` | no | `high` raises the risk. The tool never lets a spec lower it |

Two jobs that name the same file must depend on each other, directly or through other jobs.

## Retired

`- **LEND-4** replaced by LEND-9: reason` or `- **LEND-4** dropped: reason`.

## Links from code and tests

- A test belongs to a requirement when its name holds the ID, with `_` allowed for `-` and `.`: `test_LEND_1_records_a_loan`. The ID then shows up in the test report without any extra tooling.
- A comment that holds `sdd: LEND-1` marks the code that decides the behavior. It covers the block that follows it. `sdd break` changes that block to see whether the linked test notices.

## Approval

`sdd approve` writes `specs/<id>.approval.json`. It holds the SHA-256 of the exact spec file, a hash for each requirement and job, a hash of the test files linked to each requirement, the approver's name and the date. When a requirement changes and its test files stay the same, `sdd evidence` lists the test as old. Any edit to the spec makes the approval stale.

## Settings

An optional `sdd.json` in the repository root holds what the tool cannot guess.

| Key | Meaning |
| --- | --- |
| `test` | The command that runs all tests. The default is `python3 -m unittest -v` |
| `report` | The JUnit XML file that command writes. Without it, the tool reads the output of Python's unittest |
| `test_files` | The command for a few test files, with `{files}` where their paths go. `sdd break` uses it to save time |
| `setup` | A list of commands that prepare a clean copy, such as `npm ci`. These may use the network. If one fails, the command stops with exit code 2 and shows the output |
| `signers` | An SSH allowed signers file. When it is set, only approvals signed with `--key` by a listed name count |

The `signers` value on the remote's default branch wins, so a branch cannot switch signing off for itself. When a repository has a remote and git does not know its default branch, no approval counts, because the rule cannot be checked. `git remote set-head origin -a` fixes that. If the remote is still empty, push the default branch first.
