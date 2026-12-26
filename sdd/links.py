"""Find which tests and which code belong to a requirement. The link is the ID itself."""

import os
import re
import subprocess
from pathlib import Path

SKIP = re.compile(
    r"(^|/)(\.git|node_modules|\.venv|venv|dist|build|__pycache__|specs|docs)/|\.(md|json|lock|png|jpg|gif|pdf|svg)$"
)
TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)test_|[._-](test|spec)\.[a-z]+$|_test\.[a-z]+$",
    re.I,
)
TEST_NAME = re.compile(
    r"""(?:def|func|fn|function|class)\s+(\w+)|(?:it|test|describe|specify|scenario)(?:\.\w+)*\(\s*["'`](.+?)["'`]""",
    re.I,
)
MARK = re.compile(r"\bsdd: *([A-Z][A-Za-z0-9.,\- ]*)")


def ids_in(name, ids):
    """The IDs a test name holds. Longer IDs win, so FR-1.2 is not read as FR-1."""
    out = []
    for rid in sorted(ids, key=len, reverse=True):
        rx = r"(?<![A-Za-z0-9])" + re.sub(r"[-.]", "[-_.]", rid) + r"(?![0-9])"
        name, n = re.subn(rx, " ", name, flags=re.I)
        if n:
            out.append(rid)
    return out


def files(root):
    """Tracked and new files of a repository, or every file when there is no repository."""
    root = Path(root)
    p = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-coz", "--exclude-standard"],
        capture_output=True,
    )
    names = (
        [os.fsdecode(n) for n in p.stdout.split(b"\0") if n]
        if p.returncode == 0
        else [str(f.relative_to(root)) for f in root.rglob("*") if f.is_file()]
    )
    return [n for n in names if not SKIP.search(n) and (root / n).is_file()]


def scan(root, ids):
    """{id: {"tests": [...], "code": [...]}} where each entry has a file, a line and a name."""
    out = {rid: {"tests": [], "code": []} for rid in ids}
    for name in files(root):
        try:
            text = (Path(root) / name).read_text()
        except (UnicodeDecodeError, OSError):
            continue
        is_test = bool(TEST_PATH.search(name))
        for n, line in enumerate(text.splitlines(), 1):
            if is_test:
                m = TEST_NAME.search(line)
                title = m and (m[1] or m[2])
                for rid in ids_in(title, ids) if title else ():
                    out[rid]["tests"].append({"file": name, "line": n, "name": title})
                continue
            m = MARK.search(line)
            for rid in re.split(r"[ ,]+", m[1].strip()) if m else ():
                if rid.rstrip(".") in out:
                    out[rid.rstrip(".")]["code"].append({"file": name, "line": n})
    return out
