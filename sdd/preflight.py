"""Run each acceptance command before any code is written, and say why it fails."""

import re
from pathlib import Path

from .approve import settings
from .check import ancestors
from .sandbox import clean_copy, isolation, run

PASSES, MISSING, CANNOT, UNCLEAR = (
    "already passing",
    "feature missing",
    "cannot run here",
    "unclear",
)

MODULE = re.compile(
    r"No module named '?([\w.]+)'?|Cannot find (?:module|package) '([^']+)'"
)
NO_FILE = re.compile(
    r"can't open file '([^']+)'|file or directory not found: (\S+)|Could not find '([^']+)'|No such file or directory: '([^']+)'"
    r"|(?:bash|sh|cat|ls|python3?|node): (?:line \d+: )?([^\s:]+): No such file or directory"
)
BLOCKED = re.compile(
    r"command not found|Operation not permitted|Permission denied|Could not resolve host|Network is unreachable|ENOTFOUND|EAI_AGAIN"
    r"|EACCES|EPERM|Temporary failure in name resolution|getaddrinfo|Connection refused.*127\.0\.0\.1:9|Failed to establish a new connection"
)
FAILED = re.compile(
    r"AssertionError|\bFAILED\b|^FAIL\b|^not ok \d|\b[1-9]\d* (?:failed|failing)\b|cannot import name|has no attribute|NameError|^✖|undefined: ",
    re.M,
)
NO_TESTS = re.compile(
    r"NO TESTS RAN|no tests ran|Ran 0 tests|No test files? found|no tests found", re.I
)


def sort(code, out, created, submodules=()):
    """(verdict, reason) for one command. created holds the files this job and the jobs before it will add."""
    # sdd: SDD-20
    if code == 0:
        return PASSES, "it passes before the change, so it proves nothing about it"
    if code == 124:
        return UNCLEAR, "it ran out of time"
    for path in submodules:
        if path in out:
            return (
                CANNOT,
                f"it needs the submodule {path}, which a clean copy does not have",
            )
    absent = [next(g for g in m.groups() if g) for m in MODULE.finditer(out)]
    foreign = [m for m in absent if not _planned_module(m, created)]
    if foreign:
        return CANNOT, f"{foreign[0]} is not installed, and no job here creates it"
    blocked = BLOCKED.search(out)
    if code in (126, 127) or blocked:
        return CANNOT, _line(out, blocked)
    if re.search(r"[Mm]issing script", out):
        return (
            (MISSING, "package.json gets this script in the job")
            if "package.json" in created
            else (CANNOT, "package.json has no such script")
        )
    if absent:
        return MISSING, f"{absent[0]} does not exist yet, and a job here creates it"
    lost = [next(g for g in m.groups() if g) for m in NO_FILE.finditer(out)]
    if any(_planned_path(p, created) for p in lost):
        return MISSING, f"{lost[0]} does not exist yet, and a job here creates it"
    failed = FAILED.search(out)
    if failed:
        return MISSING, _line(out, failed)
    if NO_TESTS.search(out):
        return MISSING, "there are no tests yet"
    return UNCLEAR, (out.strip().splitlines() or ["no output"])[-1][:200]


def _line(out, m):
    if not m:
        return (out.strip().splitlines() or ["no output"])[-1][:200]
    start = out.rfind("\n", 0, m.start()) + 1
    return out[start : (out + "\n").find("\n", m.start())].strip()[:200]


def _planned_module(name, created):
    if name.startswith((".", "/")):
        return _planned_path(name, created)
    path = name.replace(".", "/")
    stems = [re.sub(r"(/__init__)?\.\w+$", "", f) for f in created]
    return any(
        s == path or s.startswith(path + "/") or s.endswith("/" + path) for s in stems
    )


def _planned_path(path, created):
    clean = re.sub(r"^\./|\.\w+$", "", path)
    stems = [re.sub(r"\.\w+$", "", f) for f in created]
    return any(
        clean == s or clean.endswith("/" + s) or s.startswith(clean.rstrip("/") + "/")
        for s in stems
    )


def preflight(spec, root=".", only=None, weak=False, timeout=600):
    """A verdict for each command and each job. ok is True only when every job may start."""
    method = isolation()
    result = {
        "isolated": bool(method),
        "method": method or "none",
        "ok": True,
        "notes": [],
        "jobs": [],
    }
    # sdd: SDD-21
    if not method:
        result["notes"].append(
            "not isolated: this system cannot block the network for a command. Add --weak to run without that protection"
        )
        if not weak:
            return {**result, "ok": False}
    before = ancestors(spec.jobs)
    with clean_copy(root) as (work, notes):
        result["notes"] += notes
        for command in settings(root).get("setup", []):
            code, out = run(command, work, network=True, timeout=timeout)
            if code:
                result["notes"].append(f"setup failed: {command}: {_line(out, None)}")
                return {**result, "ok": False}
        modules = Path(work, ".gitmodules")
        submodules = (
            re.findall(r"^\s*path *= *(\S+)", modules.read_text(), re.M)
            if modules.exists()
            else []
        )
        for j in spec.jobs:
            if only and j.key not in only:
                continue
            created = {
                f
                for k in {j.key, *before[j.key]}
                for x in spec.jobs
                if x.key == k
                for f in x.files
            }
            rows = []
            for command in j.run:
                code, out = run(command, work, timeout=timeout)
                verdict, why = sort(code, out, created, submodules)
                rows.append(
                    {"command": command, "exit": code, "verdict": verdict, "why": why}
                )
            kinds = {r["verdict"] for r in rows}
            # sdd: SDD-42
            ok = MISSING in kinds and kinds <= {MISSING, PASSES}
            result["jobs"].append({"key": j.key, "ok": ok, "commands": rows})
            result["ok"] = result["ok"] and ok
    return result
