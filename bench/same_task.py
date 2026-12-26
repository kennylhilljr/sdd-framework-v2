"""Measure the same-task runs. Both frameworks go through the same code.

    python3 bench/same_task.py RUNS_FOLDER USAGE.json [--out FILE]

RUNS_FOLDER holds PROJECT-new, PROJECT-old and PROJECT-old-start, the old framework's folder before the work began.
USAGE.json holds {"PROJECT-new": {"tokens": 0, "seconds": 0}} as the agent runner reported it.

Words count what the agent wrote or changed in specs/ or docs/, without files the old framework generates.
Strong means: the requirement has a linked test that passes, and that test fails for at least one fault put in the code.
A linked test has the ID in its name or in an @spec comment on it. Faults are spread over all code, with no use of markers.
"""

import argparse
import difflib
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sdd.evidence import read_results  # noqa: E402
from sdd.mutate import _parses, breaks  # noqa: E402
from sdd.spec import ID_RE, find  # noqa: E402

GENERATED = re.compile(r"docs/(README\.md|trace/|DOCMAP)")
FAULTS = 80
SKIP = shutil.ignore_patterns("__pycache__", "node_modules", ".git")


def words(run, start):
    total, files = 0, 0
    folder = run / ("docs" if start else "specs")
    for p in sorted(folder.rglob("*")):
        name = str(p.relative_to(run))
        if (
            not p.is_file()
            or p.suffix not in (".md", ".yaml", ".yml")
            or GENERATED.search(name)
        ):
            continue
        before = start / name if start else None
        old = before.read_text().splitlines() if before and before.exists() else []
        added = [
            x[2:]
            for x in difflib.ndiff(old, p.read_text().splitlines())
            if x.startswith("+ ")
        ]
        count = sum(len(re.findall(r"[A-Za-z0-9][\w'.-]*", x)) for x in added)
        total, files = total + count, files + bool(count)
    return total, files


def musts(run, start):
    """The IDs of requirements with the top priority, and of invariants. A user story is tested through its criteria."""
    if not start:
        return [i.id for s in find(run) for i in s.items if i.important]
    out = []
    for p in sorted((run / "docs/prd/components").glob("*.md"), reverse=True)[:1]:
        for line in p.read_text().splitlines():
            cells = [c.strip(" *`") for c in line.strip().strip("|").split("|")]
            if (
                line.startswith("|")
                and ID_RE.fullmatch(cells[0])
                and not re.search(r"NFR|-US-", cells[0])
            ):
                if "INV" in cells[0] or any(c == "P1" for c in cells):
                    out.append(cells[0])
    return list(dict.fromkeys(out))


def links(run):
    """{test name: IDs}"""
    out = {}
    for p in [*run.rglob("test_*.py"), *run.rglob("*_test.py")]:
        waiting = []
        for line in p.read_text().splitlines():
            spec = re.search(r"@spec +(.+)", line)
            if spec:
                waiting += ID_RE.findall(spec[1])
            m = re.match(r"\s*(?:async )?def (test\w*)", line)
            if m:
                out[m[1]] = set(waiting) | {
                    re.sub(r"_", "-", x)
                    for x in re.findall(r"[A-Z][A-Z0-9]*(?:_INV)?_\d+", m[1])
                }
                waiting = []
    return out


def results(work):
    try:
        p = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v"],
            cwd=work,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return {}
    return {r["name"]: r["status"] for r in read_results(p.stdout + p.stderr)}


def strength(run, ids):
    linked = links(run)
    code = [
        p.relative_to(run)
        for p in sorted(run.rglob("*.py"))
        if not re.search(
            r"(^|/)(tests?|tools|node_modules)/|test_", str(p.relative_to(run))
        )
    ]
    noticed, killed, tried = set(), 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "run"
        shutil.copytree(run, work, ignore=SKIP)
        base = results(work)
        good = {n for n, s in base.items() if s == "passed"}
        everything = []
        for name in code:
            lines = (work / name).read_text().split("\n")
            for n, new in breaks(lines, range(len(lines)), str(name)):
                text = "\n".join([*lines[:n], new, *lines[n + 1 :]])
                if _parses(text, str(name)):
                    everything.append((name, text))
        step = max(1, len(everything) / FAULTS)
        for name, text in (
            everything[int(k * step)] for k in range(min(FAULTS, len(everything)))
        ):
            whole = (work / name).read_text()
            (work / name).write_text(text)
            after = results(work)
            (work / name).write_text(whole)
            failed = {n for n in good if after.get(n) != "passed"}
            tried, killed = tried + 1, killed + bool(failed)
            if after:  # when nothing ran at all, no single test can take the credit
                noticed |= failed
    has_test = {i for i in ids if any(i in linked.get(n, ()) for n in good)}
    strong = {i for i in ids if any(i in linked.get(n, ()) for n in noticed)}
    return {
        "must": len(ids),
        "with_passing_test": len(has_test),
        "strong": len(strong),
        "not_strong": sorted(set(ids) - strong),
        "tests": len(base),
        "tests_passing": len(good),
        "faults_tried": tried,
        "faults_noticed": killed,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("runs", type=Path)
    p.add_argument("usage")
    p.add_argument("--out")
    args = p.parse_args()
    usage = json.loads(Path(args.usage).read_text())
    rows = {}
    for name in sorted(usage):
        run = args.runs / name
        start = args.runs / f"{name}-start" if name.endswith("-old") else None
        count, files = words(run, start)
        asked = run / "QUESTIONS.md"
        questions = (
            len(re.findall(r"^- ", asked.read_text(), re.M)) if asked.exists() else 0
        )
        rows[name] = {
            **usage[name],
            "words": count,
            "documents": files,
            "questions": questions,
            **strength(run, musts(run, start)),
        }
    middle = {}
    for arm in ("new", "old"):
        mine = [r for n, r in rows.items() if n.endswith("-" + arm)]
        middle[arm] = {
            k: statistics.median(r[k] for r in mine)
            for k in ("words", "documents", "tokens", "questions")
        }
        middle[arm]["strong"] = sum(r["strong"] for r in mine)
        middle[arm]["seconds"] = statistics.median(r["seconds"] for r in mine)
        middle[arm]["faults_noticed_share"] = round(
            sum(r["faults_noticed"] for r in mine)
            / sum(r["faults_tried"] for r in mine),
            3,
        )
        middle[arm]["strong_share"] = round(
            sum(r["strong"] for r in mine) / max(1, sum(r["must"] for r in mine)), 3
        )
    text = json.dumps({"runs": rows, "summary": middle}, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
