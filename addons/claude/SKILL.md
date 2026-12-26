---
name: sdd
description: Use when someone asks to write or change a spec, plan work for coding agents, split a feature into jobs, or prove that a requirement is met. Runs the sdd command line tool.
---

# sdd

The `sdd` command decides. This file only says when to run it. Run `sdd COMMAND --help` for options, and add `--json` to read a result.

1. Run `sdd new NAME --files PATHS`. Fill in every TODO from the request. Read the code first, and ask the owner only what the code cannot answer.
2. Run `sdd check NAME --model "claude -p"`. The code part finds missing pieces, and the model part finds contradictions the code misses. Fix each error, and settle each model finding with the owner. Do not add an `allow` field unless the owner agreed.
3. Show the owner the spec. After they say yes, run `sdd approve NAME --by THEIR_NAME`. Never approve for them.
4. Run `sdd preflight NAME`, then `sdd jobs NAME`.
5. After the work is committed, run `sdd evidence NAME` and `sdd break NAME`. Report what they print.
6. When a request changes an approved spec, edit it, check it, ask for approval again, and run `sdd jobs NAME --changed`.
