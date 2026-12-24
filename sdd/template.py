"""The text of a new spec."""

import re

SMALL = """---
sdd: 1
id: {id}
title: {title}
size: {size}
prefix: {prefix}
---

# {title}

## Why

TODO: who has which problem, in two or three sentences.

{extra}## Requirements

- **{prefix}-1** When TODO trigger, the TODO system shall TODO result.
  - fails: {prefix}-2
- **{prefix}-2** If TODO trigger, then the TODO system shall TODO result.

{more}## Jobs

### first: TODO title

- covers: {covers}
- files: {files}
- lines: 100
- run: `{run}`
"""
NOT_DOING = "## Not doing\n\n- TODO: what a reader might expect and will not get.\n\n"
NEVER = "## Must never\n\n- **{prefix}-3** The TODO system shall never TODO action.\n\n"
LIMITS = "## Limits\n\n- **{prefix}-4** The TODO system shall TODO result within 0 seconds.\n  - measure: TODO\n\n"
DESIGN = "## Design\n\nTODO: the parts and how they meet.\n\n"
FULL = "## Decisions\n\n- TODO: what was chosen, what was rejected, and why.\n\n## Undo\n\nTODO: how to take the change back.\n\n"


def text(name, title, size, files=()):
    files = list(files) or ["TODO.py", "tests/test_TODO.py"]
    tests = [f for f in files if re.search(r"(^|/)test_[^/]*\.py$", f)]
    run = "TODO command"
    if tests:
        run = "python3 -m unittest " + tests[0][:-3].replace("/", ".")
    prefix = re.sub(r"[^A-Z]", "", name.split("-")[0].upper())[:8] or "REQ"
    count = {"small": 2, "standard": 3, "full": 4}[size]
    more = (
        ""
        if size == "small"
        else NEVER
        + (LIMITS if size == "full" else "")
        + DESIGN
        + (FULL if size == "full" else "")
    )
    return SMALL.format(
        id=name,
        title=title,
        size=size,
        prefix=prefix,
        extra="" if size == "small" else NOT_DOING,
        more=more.format(prefix=prefix),
        files=", ".join(files),
        run=run,
        covers=", ".join(f"{prefix}-{n}" for n in range(1, count + 1)),
    )
