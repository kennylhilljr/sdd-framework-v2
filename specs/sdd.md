---
sdd: 1
id: sdd
title: A spec framework for one owner and many coding agents
size: full
prefix: SDD
---

# A spec framework for one owner and many coding agents

## Why

One person directs coding agents that work without supervision. A vague or contradictory spec costs a stalled job hours later. A finished job says it is done, and nobody can show which requirement it meets. This tool finds spec faults before approval, turns an approved spec into jobs an agent can finish without questions, and collects proof from machines afterwards.

## Not doing

- Running agents or a queue.
- Filing GitHub issues.
- A web page or a hosted service.
- Generating property tests.
- Proving who a person is without a signature.

## Values

- strength threshold: 60 percent
- job line limit: 400 lines

## Requirements

- **SDD-1** When a person runs `sdd new` with a name, the tool shall write a spec template of the recommended size.
  - fails: SDD-2
- **SDD-2** If the spec file already exists, then the tool shall exit with code 2 and leave the file unchanged.
- **SDD-3** The tool shall recommend a size of "small", "standard" or "full" from the number of requirements, the number of jobs and the risk categories of the planned files.
- **SDD-4** When a spec is checked, the tool shall report each broken rule with its name, line number and requirement ID.
  - fails: SDD-5
- **SDD-5** If the spec does not follow the format, then the tool shall report the first line of each format fault and exit with code 1.
- **SDD-6** The tool shall report a conflict error for two statements that share a condition and subject and give opposite responses, different numbers, reversed orders, two destinations or an impossible range, and for a requirement that asks for something listed under Must never or Not doing.
  - note: it compares words and numbers, so a contradiction in other words needs the model or a reader
- **SDD-7** The tool shall report a vague error for each word on the published vague word list that appears outside quotation marks.
- **SDD-8** The tool shall report an untestable error for a requirement that has no observable response and for a limit that has no number or no measure.
- **SDD-9** The tool shall report a no-failure error for an event requirement that names neither a failure requirement nor a reason.
- **SDD-10** The tool shall report an open-question error for each unanswered question and each open marker such as "TBD" or "to be decided".
- **SDD-11** Where a model command is given, the tool shall list the model's findings apart from its own and leave the exit code unchanged.
  - priority: should
- **SDD-12** If a model finding quotes text that is not in the spec, then the tool shall drop that finding and count it.
  - priority: should
- **SDD-13** When a person approves a spec, the tool shall record the SHA-256 of the exact file, a hash of each requirement and job, the name, the date and whether a signature was checked.
  - fails: SDD-14
- **SDD-14** If the spec has an error, then the tool shall refuse the approval and exit with code 1.
- **SDD-15** Where the settings file names a signers file, the tool shall count only approvals that carry a valid SSH signature from that file.
  - note: settings on the default branch of the remote win over the working copy, so a branch cannot switch this off
  - priority: should
- **SDD-16** When jobs are compiled, the tool shall print for each job its key, title with requirement IDs, body, files, dependencies, risk, requirement IDs and one to four acceptance commands.
  - fails: SDD-17
- **SDD-17** If the spec has no valid approval for its current text, then the tool shall refuse to compile jobs and exit with code 1.
- **SDD-18** The tool shall set the risk of a job from its file paths.
- **SDD-19** The tool shall report a job error for two jobs that name the same file with no dependency between them, for a planned change over the job line limit of 400 lines, and for an acceptance command that needs the network or cannot fail.
- **SDD-20** When preflight runs, the tool shall run each acceptance command in a new clone of the last commit with the network blocked and an empty home folder, and report it as already passing, feature missing, cannot run here or unclear.
  - fails: SDD-21, SDD-42
  - note: feature missing needs a failed test, or a missing module or file that the job or a job before it will create
- **SDD-21** If the network cannot be blocked, then the tool shall report that the run is not isolated and exit with code 1 unless the person passed `--weak`.
- **SDD-22** When evidence is collected, the tool shall run the tests itself in a new clone of the last commit and link each test to a requirement by the ID in the test name.
  - fails: SDD-23
- **SDD-23** If a requirement has no passing test, then the tool shall list it as unproven and exit with code 1.
  - note: a passing test is reported as passed. Only a break run shows that the test means something
- **SDD-24** The tool shall take the risk categories of a change from the paths that git reports, and list each category claimed by an agent that no path supports.
- **SDD-25** When a break run starts, the tool shall change the marked code of each must requirement and each invariant one fault at a time and report the share of faults that its linked tests notice.
  - fails: SDD-26
- **SDD-26** If a must requirement or an invariant has no marked code, no linked test or a share under the strength threshold of 60 percent, then the tool shall list it as weak and exit with code 1.
- **SDD-27** When an approved spec has changed, the tool shall list each requirement whose text or used value changed, with its jobs, tests and files, and mark only those jobs as open.
  - fails: SDD-28
- **SDD-28** If an approved ID is gone and is not listed under Retired, then the tool shall report a lost-id error.
- **SDD-29** When a person imports documents, the tool shall print every requirement it found with its ID, text and source line, and write files only with `--write`.
  - fails: SDD-30
- **SDD-30** If a document mentions an ID that no document defines, then the tool shall list that ID as undefined.
- **SDD-31** The tool shall print one JSON object for every command that is given `--json`.
- **SDD-32** When a person traces an ID, the tool shall print its text, jobs, tests, files, commits and pull requests.
  - fails: SDD-33
  - priority: should
- **SDD-33** If the traced ID is not in any spec, then the tool shall exit with code 1.
  - priority: should
- **SDD-40** Where an item carries an allow field, the tool shall print the waived finding and its reason in every check and approval.
- **SDD-42** If every acceptance command of a job already passes, or one cannot run here or is unclear, then the tool shall exit with code 1.
- **SDD-43** Where a spec asks for more than one approval, the tool shall count each approver once.
  - priority: should
- **SDD-44** The tool shall ship a Claude Code skill and a Codex instruction file that call the command line tool and hold no rules of their own.
  - priority: should

## Must never

- **SDD-34** The tool shall never overwrite an existing spec file.
- **SDD-35** The tool shall never change the working copy while it runs acceptance commands, tests or broken code.
- **SDD-36** The tool shall never report a risk lower than the file paths show.

## Limits

- **SDD-37** The tool shall check a spec of 40 requirements within 2 seconds.
  - measure: a unit test times the check of this file
- **SDD-38** The tool shall keep an untouched small template at 250 words or fewer.
  - measure: a unit test counts the words
- **SDD-41** The tool shall need 0 packages outside the Python 3.11 standard library.
  - measure: a unit test reads every import

## Design

One Python package with no dependencies. `spec.py` parses a file into items and jobs. Each other module takes that result and returns plain data. `cli.py` prints it as text or JSON and sets the exit code. Every command follows one rule for exit codes: 0 is good, 1 means the tool found a problem, and 2 means it was used wrongly or could not run.

Nothing stores that a job is done. `sdd evidence` runs the tests again at the current commit each time and works the answer out. An approval keeps the hashes from the approval before it, so the tool can say which jobs a change opened. A test that has not changed since its requirement did is reported as old.

Commands run in a clone of the last commit. On macOS `sandbox-exec` blocks the network and the home folder. On Linux `unshare` blocks the network. Where neither works, the tool says so and fails unless told to accept it.

## Decisions

- Python standard library. Node was rejected because it brings a package tree for the same work, and Foreman already needs Python 3.13.
- One file per spec with the jobs inside it. Separate requirement, design and task files were rejected because one person then keeps three files in step.
- The ID goes in the test name. A comment above the test was rejected because it never reaches a test report.
- Failure cases are required on every event. A model that looks for missing cases was rejected as the main check because it gives different answers on different days.
- Approval is a separate record that holds a hash. A status line in the spec was rejected because editing the text would leave it standing.
- A signature is optional. Requiring one was rejected because it stops a new user at the first step. Without it the record proves which text was approved, and does not prove by whom.
- The author plans the jobs and code checks the plan. Deriving jobs from requirements alone was rejected because requirements do not name files.
- Marked code blocks for break runs. Breaking every line was rejected because it takes hours and cannot say which requirement a survivor belongs to.
- Organization charts, approval roles for each document type and separate gates were left out. No proof test needs them.

## Undo

Delete the `specs/` folder and the settings file. The tool changes nothing else in a repository, and test names with IDs in them keep working.

## Jobs

### parser: Parse and hash specs

Read the format in docs/format.md. Return items with line numbers. Keep format faults as data.

- covers: SDD-5, SDD-41
- files: sdd/__init__.py, sdd/spec.py, tests/__init__.py, tests/test_spec.py
- lines: 380
- run: `python3 -m unittest tests.test_spec`

### checker: Find faults before approval

- covers: SDD-3, SDD-4, SDD-6, SDD-7, SDD-8, SDD-9, SDD-10, SDD-19, SDD-36, SDD-37, SDD-40
- files: sdd/check.py, sdd/words.py, sdd/conflict.py, sdd/risk.py, tests/test_check.py
- needs: parser
- lines: 400
- run: `python3 -m unittest tests.test_check`

### cli: One command line tool with templates and JSON

- covers: SDD-1, SDD-2, SDD-31, SDD-34, SDD-38
- files: sdd/__main__.py, sdd/cli.py, sdd/template.py, bin/sdd, tests/helpers.py, tests/test_cli.py
- needs: checker
- lines: 350
- run: `python3 -m unittest tests.test_cli`

### approval: Approve exact text and list what a change affects

- covers: SDD-13, SDD-14, SDD-15, SDD-27, SDD-28, SDD-43
- files: sdd/approve.py, sdd/links.py, tests/test_approve.py
- needs: checker
- lines: 300
- run: `python3 -m unittest tests.test_approve`

### compiler: Compile jobs for Foreman

- covers: SDD-16, SDD-17, SDD-18
- files: sdd/jobs.py, tests/test_jobs.py
- needs: approval
- lines: 250
- run: `python3 -m unittest tests.test_jobs`

### preflight: Run commands in a clean offline copy

- covers: SDD-20, SDD-21, SDD-35, SDD-42
- files: sdd/sandbox.py, sdd/preflight.py, tests/test_preflight.py
- needs: compiler
- lines: 380
- run: `python3 -m unittest tests.test_preflight`

### evidence: Collect results and trace IDs

- covers: SDD-22, SDD-23, SDD-24, SDD-32, SDD-33
- files: sdd/evidence.py, tests/test_evidence.py
- needs: preflight
- lines: 380
- run: `python3 -m unittest tests.test_evidence`

### strength: Break the code on purpose

- covers: SDD-25, SDD-26
- files: sdd/mutate.py, tests/test_mutate.py
- needs: evidence
- lines: 300
- run: `python3 -m unittest tests.test_mutate`

### importer: Import existing documents

- covers: SDD-29, SDD-30
- files: sdd/importer.py, tests/test_importer.py
- needs: parser
- lines: 300
- run: `python3 -m unittest tests.test_importer`

### judge: Ask a model for a second opinion

- covers: SDD-11, SDD-12
- files: sdd/judge.py, tests/test_judge.py
- needs: checker
- lines: 150
- run: `python3 -m unittest tests.test_judge`

### addons: Thin add-ons for Claude Code and Codex

- covers: SDD-44
- files: addons/claude/SKILL.md, addons/codex/AGENTS.md, tests/test_addons.py
- needs: cli
- lines: 150
- run: `python3 -m unittest tests.test_addons`
