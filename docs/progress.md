# Progress

Read this first when you continue the work.

| Step | State |
| --- | --- |
| Research and targets | Done. [research.md](research.md), `bench/targets.json` |
| Spec for this framework | Done, reviewed by a separate agent, 43 items in `specs/sdd.md` |
| Parser, checker, compiler, preflight, evidence, change control, import | Done |
| Add-ons for Claude Code and Codex | Done |
| Proof tests | Done. [results.md](results.md) says which targets were missed |
| Foreman changes | Written as jobs in [foreman-integration.md](foreman-integration.md). Nothing was changed in Foreman |

## Choices made without asking

- Work is on the branch `build-v2`. Nothing goes to `main` except through a pull request.
- The approval of `specs/sdd.md` was recorded by the builder agent, acting on the owner's build request. It is unsigned. The owner can replace it with `sdd approve sdd --by NAME`.
- Fault sets were written by agents that had not seen the checker's rules, and were committed before the first score.
- The checker's rules were frozen before the third fault set and have not been tuned since. One rule was added later, for placeholders left in a job. It changed no score.
- Small means at most one page and one approval. Generated property tests and a web page were left out, because no measure needed them.

## What is weak

- Contradictions. Code found 3 of 15 on the last hidden set.
- False alarms on 5 of 15 clean specs. Two came from words with an ordinary meaning, such as "many".
- `sdd break` makes at most 12 changes per requirement, so a long block is only sampled.
- The `--model` option has not been run against a real model command line tool.
- `sdd check` can miss a value that two specs set differently when only one of them is checked. The first review of the pull request found it. The fix belongs in `sdd/check.py`, so it waits for the new fault set.
- Linux isolation and the workflow in [ci.md](ci.md) have not been run.

## Next

1. Write a new hidden fault set before the checker is changed again. The third one is now known.
2. Decide which code rules earn their false alarms, or demote them when a model review also runs.
3. Hand the jobs in the integration document to Foreman, once the owner agrees.
