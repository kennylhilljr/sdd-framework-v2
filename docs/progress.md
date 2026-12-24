# Progress

Read this first when you continue the work. The build prompt's order of work is the plan.

| Step | State |
| --- | --- |
| Research and targets | Done. `docs/research.md`, `docs/format.md`, `bench/targets.json` |
| Spec for this framework | Draft in `specs/sdd.md`, waiting for the reviewer agent |
| Hidden fault corpus | Being written by a separate agent in `bench/faults/heldout.json` |
| Tool | Not started |

## Choices made without asking

- Work is on the branch `build-v2`. Nothing goes to `main` except through a pull request.
- The hidden corpus is written by an agent that has read only `docs/format.md`, so the checker cannot be tuned to it by accident.
