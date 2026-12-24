---
sdd: 1
id: foreman-integration
title: Let Foreman build from an approved spec
size: full
prefix: PLAN
---

# Let Foreman build from an approved spec

## Why

Foreman takes a goal as text and asks a planner model to split it. An approved spec already holds that split, and planning it again costs tokens and can change it. Foreman also reports a finished job without saying which requirement it met. These jobs close both gaps. Nothing here has been built, and Foreman was only read.

## Not doing

- Changing how Foreman handles a goal given as text.
- Copying checker rules into Foreman.
- Filing issues from the `sdd` tool.

## Requirements

- **PLAN-1** When the owner runs `foreman goal REPO --plan FILE`, Foreman shall store the plan as an active goal without starting a planner.
  - fails: PLAN-2
- **PLAN-2** If the file does not match `schemas/plan.json` or fails `goals.check_plan`, then Foreman shall store nothing and print the reason.
- **PLAN-3** When a planned goal is filed, Foreman shall create one issue for each planned job with the title, files, risk and commands from the plan.
  - fails: PLAN-4
- **PLAN-4** If GitHub refuses an issue, then Foreman shall keep the list of issues already filed and continue from the next one.
- **PLAN-5** When a job of a planned goal is ready, Foreman shall run its acceptance commands on the base commit before it starts a builder.
  - fails: PLAN-6
- **PLAN-6** If a command cannot run on that machine, then Foreman shall park the job with the verdict and the command.
- **PLAN-7** When a job of a planned goal passes verification, Foreman shall put the output of `sdd evidence SPEC --job KEY` in the pull request body.
  - fails: PLAN-8
- **PLAN-8** If the evidence lists an unproven requirement for that job, then Foreman shall return the job to the builder with the list of IDs.

## Must never

- **PLAN-9** The Foreman service shall never merge a job of a planned goal while the evidence lists an unproven requirement.

## Limits

- **PLAN-10** The Foreman service shall store a plan of 40 jobs within 2 seconds.
  - measure: a unit test times the call with a stub GitHub client

## Design

`sdd jobs SPEC --foreman` prints JSON in the exact shape of `schemas/plan.json`, which is the shape the planner returns today. So the first job only has to skip the planner: validate the file with `workers.check_shape` and `goals.check_plan`, save it with `set_ctx(to_file=...)` and set the goal to `active`. `goals.file_issues` then works as it does now, and it already resumes after a failure. Issues filed from a goal enter as `ready`, so triage does not rewrite their files or commands.

The preflight job needs the rule that tells a missing feature from a broken machine. That rule lives in `sdd preflight`, and Foreman calls the command and reads its JSON. The plan summary and each body carry the spec ID and the first 12 characters of its hash, so the evidence job knows which spec to ask about.

## Decisions

- Foreman reads a file. Having `sdd` file issues was rejected because Foreman already saves its progress while filing.
- Preflight runs in Foreman's own isolation. A second sandbox inside the first was rejected because macOS refuses to nest them.
- Evidence blocks the pull request step. A comment after the merge was rejected because nobody would act on it.

## Undo

Remove the `--plan` option. Goals given as text never use this path, and goals already filed are ordinary issues.

## Jobs

### take-plan: Accept a compiled plan as a goal

In `cli.py` add `--plan` next to `--file`. In `inbox.py` extend `do_goal`. In `goals.py` add a function next to `create` that validates and stores the plan.

- covers: PLAN-1, PLAN-2, PLAN-3, PLAN-4, PLAN-10
- files: foreman/cli.py, foreman/inbox.py, foreman/goals.py, tests/test_plan.py
- lines: 200
- run: `python3 -m unittest tests.test_plan`

### preflight-gate: Try the commands before a builder starts

In `engine.py`, before the first build attempt of a planned job, run `sdd preflight SPEC --job KEY --json` once for each base commit.

- covers: PLAN-5, PLAN-6
- files: foreman/engine.py, tests/test_plan_preflight.py
- needs: take-plan
- lines: 180
- run: `python3 -m unittest tests.test_plan_preflight`

### evidence-gate: Show and enforce evidence

In `engine.py`, extend `pr_body` and the step after verification.

- covers: PLAN-7, PLAN-8, PLAN-9
- files: foreman/engine.py, tests/test_plan_evidence.py
- needs: preflight-gate
- lines: 220
- run: `python3 -m unittest tests.test_plan_evidence`
