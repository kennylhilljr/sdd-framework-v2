# Specs

This repository keeps specs in `specs/`. The `sdd` command decides what is correct. Run `sdd COMMAND --help` for options, and add `--json` to read a result.

- Before you write code for a job, run `sdd trace ID` for each requirement in its title.
- Start new work with `sdd new NAME --files PATHS`, then run `sdd check NAME --model "codex exec -"`. Fix every error, and settle each model finding with the owner.
- Only the owner approves. Run `sdd approve NAME --by THEIR_NAME` after they say yes.
- Run `sdd preflight NAME` before the first job, and `sdd jobs NAME` to get the jobs.
- After you commit, run `sdd evidence NAME` and `sdd break NAME`. Report what they print.
