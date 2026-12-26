"""Approve the exact text of a spec, and work out what a later change affects."""

import datetime
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from .links import scan
from .spec import digest

NAMESPACE = "sdd"


def record_path(spec):
    return Path(spec.path).with_suffix(".approval.json")


def record(spec):
    path = record_path(spec)
    return json.loads(path.read_text()) if path.exists() else None


def digests(spec):
    """A hash for each requirement, with the named values it uses, and for each job with what it covers."""
    items = {}
    for i in spec.items:
        used = sorted(
            (k, v)
            for k, (_, v) in spec.values.items()
            if re.search(rf"\b{re.escape(k)}\b", i.text, re.I)
        )
        items[i.id] = digest([i.digest(), used])
    jobs = {
        j.key: digest([j.digest(), [items.get(r) for r in j.covers]]) for j in spec.jobs
    }
    return items, jobs


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def test_hashes(spec, root):
    """{id: a hash of the test files linked to it}"""
    out = {}
    for rid, places in scan(root, {i.id for i in spec.items}).items():
        files = {t["file"] for t in places["tests"]}
        out[rid] = digest(
            sorted(
                hashlib.sha256((Path(root) / f).read_bytes()).hexdigest() for f in files
            )
        )
    return out


def settings(root):
    """sdd.json. The remote's default branch wins, so a branch cannot switch a rule off for itself."""
    path = Path(root) / "sdd.json"
    here = json.loads(path.read_text()) if path.exists() else {}
    default = git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD")
    if not default and git(root, "remote"):
        here["unchecked"] = (
            "the default branch of the remote is not known here, so its signature rule cannot be checked. Run: git remote set-head origin -a"
        )
    base = git(root, "show", "origin/HEAD:./sdd.json")
    there = json.loads(base) if base else {}
    if there.get("signers"):
        here["signers"] = there["signers"]
        here["signers_text"] = git(root, "show", f"origin/HEAD:./{there['signers']}")
    elif here.get("signers"):
        signers = Path(root) / here["signers"]
        here["signers_text"] = signers.read_text() if signers.exists() else ""
    return here


def lost_ids(spec):
    """IDs that were approved once and have since vanished without a word."""
    old = record(spec) or {}
    now = {i.id for i in spec.items} | set(spec.retired)
    return [
        {
            "rule": "lost-id",
            "severity": "error",
            "spec": spec.path,
            "line": 1,
            "id": rid,
            "message": f"{rid} was approved and is gone. List it under Retired",
        }
        for rid in old.get("ids", [])
        # sdd: SDD-28
        if rid not in now
    ]


def approve(spec, by, root=".", key=None):
    """Write the approval. The caller has already refused a spec with errors."""
    items, jobs = digests(spec)
    old = record(spec)
    if old and old["sha256"] == spec.sha256:
        new = old
    else:
        # sdd: SDD-13
        new = {
            "spec": spec.id,
            "sha256": spec.sha256,
            "commit": git(root, "rev-parse", "HEAD"),
            "approvals": [],
            "requirements": items,
            "jobs": jobs,
            "tests": test_hashes(spec, root),
            "ids": sorted({*items, *spec.retired, *(old or {}).get("ids", [])}),
            "previous": None,
        }
        if old:
            new["previous"] = {
                k: old[k]
                for k in ("sha256", "commit", "requirements", "jobs", "tests")
                if k in old
            }
    entry = {
        "by": by,
        "date": datetime.date.today().isoformat(),
        "signature": _sign(spec, key) if key else None,
    }
    new["approvals"] = [a for a in new["approvals"] if a["by"] != by] + [entry]
    record_path(spec).write_text(json.dumps(new, indent=2) + "\n")
    return new


def state(spec, root="."):
    """{"valid", "why", "by"}. An unsigned approval proves which text was approved and not who approved it."""
    rec = record(spec)
    if not rec:
        return {
            "valid": False,
            "why": "nobody has approved this spec",
            "by": [],
            "signed": False,
        }
    if rec["sha256"] != spec.sha256:
        return {
            "valid": False,
            "why": "the text changed after it was approved",
            "by": [],
            "signed": False,
        }
    rules = settings(root)
    if rules.get("unchecked"):
        return {"valid": False, "why": rules["unchecked"], "by": [], "signed": False}
    entries = rec["approvals"]
    # sdd: SDD-15
    if rules.get("signers"):
        entries = [
            a
            for a in entries
            if a.get("signature") and _verify(spec, a, rules["signers_text"])
        ]
    # sdd: SDD-43
    by = sorted({a["by"] for a in entries})
    need = int(spec.meta.get("approvals", 1))
    signed = bool(rules.get("signers"))
    if len(by) < need:
        kind = "signed approvals" if signed else "approvals"
        return {
            "valid": False,
            "why": f"it has {len(by)} of {need} {kind}",
            "by": by,
            "signed": signed,
        }
    return {
        "valid": True,
        "why": "signature checked" if signed else "unsigned, so the name is not proven",
        "by": by,
        "signed": signed,
    }


def _sign(spec, key):
    p = subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", NAMESPACE],
        input=spec.sha256,
        capture_output=True,
        text=True,
    )
    if p.returncode:
        raise ValueError(f"signing failed: {p.stderr.strip()}")
    return p.stdout


def _verify(spec, entry, signers):
    with tempfile.TemporaryDirectory() as tmp:
        allowed, sig = Path(tmp, "signers"), Path(tmp, "sig")
        allowed.write_text(signers + "\n")
        sig.write_text(entry["signature"])
        cmd = [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            allowed,
            "-I",
            entry["by"],
            "-n",
            NAMESPACE,
            "-s",
            sig,
        ]
        return (
            subprocess.run(
                cmd, input=spec.sha256, capture_output=True, text=True
            ).returncode
            == 0
        )


def change(spec, root="."):
    """What differs from the approved text. When the current text is approved, from the approval before it."""
    rec = record(spec)
    if not rec:
        raise ValueError(
            "this spec has never been approved, so there is nothing to compare with"
        )
    base = rec if rec["sha256"] != spec.sha256 else rec["previous"]
    if not base:
        return {"requirements": [], "jobs": [], "since": rec["sha256"][:12]}
    items, jobs = digests(spec)
    old = base["requirements"]
    rows = []
    ids = {
        **{k: "changed" for k in items if k in old and items[k] != old[k]},
        **{k: "added" for k in items if k not in old},
        **{k: "removed" for k in old if k not in items},
    }
    places = scan(root, set(ids) | set(items))
    for rid, what in sorted(ids.items()):
        mine = [j for j in spec.jobs if rid in j.covers]
        files = (
            {f for j in mine for f in j.files}
            | {c["file"] for c in places[rid]["code"]}
            | {t["file"] for t in places[rid]["tests"]}
        )
        rows.append(
            {
                "id": rid,
                "change": what,
                "jobs": [j.key for j in mine],
                "tests": [t["name"] for t in places[rid]["tests"]],
                "files": sorted(files),
            }
        )
    # sdd: SDD-27
    opened = [k for k in jobs if jobs[k] != base["jobs"].get(k)]
    return {"requirements": rows, "jobs": opened, "since": base["sha256"][:12]}


def old_tests(spec, root="."):
    """IDs whose text changed at the last approval while no linked test file has changed since then."""
    rec = record(spec)
    if not rec or not rec.get("previous"):
        return []
    items, _ = digests(spec)
    base = rec["previous"]
    before = base["requirements"]
    places = scan(root, {i.id for i in spec.items})
    changed = [
        k for k in items if k in before and before[k] != items[k] and places[k]["tests"]
    ]
    if "tests" in base:
        now = test_hashes(spec, root)
        return [k for k in changed if now[k] == base["tests"].get(k)]
    # An approval from before the hashes were stored has only its commit to compare with.
    diff = git(root, "diff", "--name-only", "-z", "--relative", base["commit"])
    touched = set(diff.split("\0"))
    return [
        k for k in changed if not any(t["file"] in touched for t in places[k]["tests"])
    ]


def lost_commit(spec, root="."):
    """A note for when old_tests has nothing to compare with, or an empty string."""
    base = (record(spec) or {}).get("previous")
    if not base or "tests" in base:
        return ""
    if git(root, "rev-parse", "--verify", "--quiet", f"{base['commit']}^{{commit}}"):
        return ""
    return f"commit {base['commit'][:12] or 'none'} of the previous approval is not in this repository, so an updated test may still be listed as old"
