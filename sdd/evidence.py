"""Collect proof from machines: test results, file paths and commits."""

import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from . import risk
from .approve import git, lost_commit, old_tests, settings, state
from .check import LINE_LIMIT
from .links import files, ids_in, scan
from .sandbox import clean_copy, isolation, prepare, require, run
from .spec import known

HEAD = re.compile(r"^(\w+) \(([\w.<>]+)\)(?:\n[^\n]*)? \.\.\. ", re.M)
RESULT = re.compile(
    r"^(?:(ok|FAIL|ERROR|expected failure|unexpected success)$|(skipped)\b)", re.M
)
FINISHED = re.compile(r"^Ran \d+ tests? in ", re.M)
BROKEN = re.compile(r"^(?:FAIL|ERROR): (\w+) \(([\w.<>]+)\)", re.M)
STATUS = {"ok": "passed", "skipped": "skipped", "expected failure": "skipped"}


def read_results(text):
    """[{"name", "status"}] from JUnit XML or from the output of `python3 -m unittest -v`."""
    if text.lstrip().startswith("<"):
        out = []
        for case in ET.fromstring(text).iter("testcase"):
            kinds = {child.tag for child in case}
            status = (
                "failed"
                if kinds & {"failure", "error"}
                else "skipped"
                if "skipped" in kinds
                else "passed"
            )
            out.append(
                {
                    "name": f"{case.get('classname', '')} {case.get('name', '')}".strip(),
                    "status": status,
                }
            )
        return out
    seen = {}
    heads = list(HEAD.finditer(text))
    for m, after in zip(heads, [*heads[1:], None]):
        part = text[m.end() : after.start() if after else len(text)]
        found = RESULT.match(part)
        # A test may print before its result. The last result counts, and only when the whole run finished.
        if not found and FINISHED.search(text):
            found = ([None, *RESULT.finditer(part)])[-1]
        if found:
            seen[(m[1], m[2])] = STATUS.get(found[1] or found[2], "failed")
    for m in BROKEN.finditer(text):
        seen[(m[1], m[2])] = "failed"
    return [{"name": name, "status": status} for (name, _), status in seen.items()]


def test_command(root, only=None):
    """(command, report path or None). only is a list of test files, for a faster run where that is possible."""
    rules = settings(root)
    if rules.get("test"):
        if only and rules.get("test_files"):
            return rules["test_files"].replace("{files}", " ".join(only)), rules.get(
                "report"
            )
        return rules["test"], rules.get("report")
    python = [f for f in files(root) if re.search(r"(^|/)test[^/]*\.py$", f)]
    if not python:
        raise ValueError(
            'no test command. Put {"test": "command", "report": "junit.xml"} in sdd.json'
        )
    if only and all(f.endswith(".py") for f in only):
        return "python3 -m unittest -v " + " ".join(
            sorted({f[:-3].replace("/", ".") for f in only})
        ), None
    return "python3 -m unittest -v" if any(
        "/" not in f or Path(root, f).parent.joinpath("__init__.py").exists()
        for f in python
    ) else "python3 -m unittest discover -v -s " + python[0].split("/")[0], None


def run_tests(work, command, report=None, timeout=600):
    """(results, output). No results means the test command itself broke."""
    path = Path(work, report) if report else None
    if path and path.exists():
        path.unlink()  # an old report is not a result
    _, out = run(command, work, timeout=timeout)
    # sdd: SDD-22
    if path and not path.exists():
        return [], out
    try:
        return read_results(path.read_text() if path else out), out
    except (ET.ParseError, UnicodeDecodeError) as e:
        return [], f"{out}\nThe report {report or 'in the output'} cannot be read: {e}"


def link(ids, results):
    """{id: [results whose name holds the ID]}"""
    out = {rid: [] for rid in ids}
    for r in results:
        for rid in ids_in(r["name"], ids):
            out[rid].append(r)
    return out


def verdict(tests):
    kinds = {t["status"] for t in tests}
    return (
        "no test"
        if not tests
        else "failed"
        if "failed" in kinds
        else "passed"
        if "passed" in kinds
        else "skipped"
    )


def collect(spec, root=".", base=None, job=None, claims=(), weak=False):
    """Everything a machine can show about one spec at the current commit."""
    known([job] if job else [], [j.key for j in spec.jobs], "job")
    change = changed(spec, root, base, job, claims)
    warnings = [*require(weak), lost_commit(spec, root)]
    if not change:
        warnings.append(
            "there is no default branch to compare with, so the change and its risk are not shown. Name a commit with --base"
        )
    approval = state(spec, root)
    with clean_copy(root) as (work, notes):
        prepare(work, settings(root).get("setup", []))
        command, report = test_command(work)
        results, out = run_tests(work, command, report)
    items = [
        i
        for i in spec.items
        if not job or any(j.key == job and i.id in j.covers for j in spec.jobs)
    ]
    links = link([i.id for i in spec.items], results)
    stale = set(old_tests(spec, root))
    rows = []
    for i in items:
        status = "old test" if i.id in stale else verdict(links[i.id])
        rows.append(
            {"id": i.id, "priority": i.priority, "status": status, "tests": links[i.id]}
        )
    good = {
        i.id
        for i in spec.items
        if verdict(links[i.id]) == "passed" and i.id not in stale
    }
    jobs = [
        {"key": j.key, "done": set(j.covers) <= good}
        for j in spec.jobs
        if not job or j.key == job
    ]
    # sdd: SDD-23
    unproven = [r["id"] for r in rows if r["status"] != "passed"]
    return {
        "spec": spec.id,
        "commit": git(root, "rev-parse", "HEAD"),
        "approval": approval,
        "command": command,
        "tests_run": len(results),
        "isolated": bool(isolation()),
        "notes": [n for n in [*warnings, *notes] if n],
        "output": "" if results else out[-1500:],
        "requirements": rows,
        "jobs": jobs,
        "unproven": unproven,
        "change": change,
        "ok": approval["valid"] and bool(results) and not unproven,
    }


def changed(spec, root, base=None, job=None, claims=()):
    """The change since base, as git sees it. A claim by an agent is compared with the paths and never believed."""
    name = base or git(root, "merge-base", "origin/HEAD", "HEAD")
    if not name:
        return None
    base = git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    if not base:
        raise ValueError(f"there is no commit {name} to compare with")
    rows = _numstat(root, base)
    paths = [r[2] for r in rows]
    found = risk.categories(paths)
    # Git counts paths from the top of the repository, and a spec counts them from its own root.
    top = git(root, "rev-parse", "--show-prefix")
    planned = {top + f for j in spec.jobs if not job or j.key == job for f in j.files}
    lines = sum(int(n) for r in rows for n in r[:2] if n.isdigit())
    return {
        "base": base[:12],
        "paths": paths,
        "lines": lines,
        "over_limit": bool(job) and lines > LINE_LIMIT,
        "categories": found,
        "risk": risk.risk(paths),
        "unsupported_claims": sorted(set(claims) - set(found)),  # sdd: SDD-24
        "outside_plan": sorted(
            p for p in paths if p not in planned and not p.startswith(f"{top}specs/")
        ),
    }


def _numstat(root, base):
    """[[added, removed, path]] since base. A failure must not look like an empty change."""
    p = subprocess.run(
        ["git", "-C", str(root), "diff", "--numstat", "-z", "--no-renames"]
        + ["--no-relative", f"{base}...HEAD"],
        capture_output=True,
    )
    if p.returncode:
        raise ValueError(
            f"git diff failed: {p.stderr.decode(errors='replace').strip()}"
        )
    rows = p.stdout.decode(errors="replace").split("\0")
    return [r.split("\t", 2) for r in rows if r]


def trace(specs, rid, root="."):
    """Follow one ID from its text to jobs, tests, code, commits and pull requests."""
    for spec in specs:
        item = spec.item(rid)
        if item:
            break
    else:
        return None
    places = scan(root, {i.id for s in specs for i in s.items})[rid]
    log = git(
        root,
        "log",
        "--format=%h%x1f%s%x1f%b%x1e",
        "-i",
        f"--grep={re.sub(r'[-.]', '.', rid)}",
    )
    commits, pulls = [], set()
    for row in filter(None, (x.strip() for x in log.split("\x1e"))):
        sha, subject, body = (row.split("\x1f") + ["", ""])[:3]
        if ids_in(f"{subject} {body}", [rid]):
            commits.append({"commit": sha, "subject": subject})
            pulls |= {
                int(a or b)
                for a, b in re.findall(r"\(#(\d+)\)|Merge pull request #(\d+)", subject)
            }
    return {
        "id": rid,
        "text": item.text,
        "spec": spec.path,
        "line": item.line,
        "jobs": [j.key for j in spec.jobs if rid in j.covers],
        "files": sorted({f for j in spec.jobs if rid in j.covers for f in j.files}),
        "tests": places["tests"],
        "code": places["code"],
        "commits": commits,
        "pull_requests": sorted(pulls),
    }
