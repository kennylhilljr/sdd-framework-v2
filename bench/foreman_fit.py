"""Do the compiled jobs fit what Foreman reads? Foreman itself is never started.

    python3 bench/foreman_fit.py [SPEC ...] [--schema PATH] [--out FILE]

The rules below come from reading Foreman's plan schema and its scheduler. docs/foreman-integration.md names the places.
--schema points at the schemas/plan.json of a Foreman checkout and checks that these field lists still match it.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sdd.jobs import foreman  # noqa: E402
from sdd.spec import load  # noqa: E402

PLAN = {
    "summary": str,
    "contradictions": list,
    "assumptions": list,
    "design": str,
    "acceptance": list,
    "issues": list,
}
ISSUE = {
    "key": str,
    "title": str,
    "body": str,
    "files": list,
    "depends_on": list,
    "risk": str,
    "acceptance": list,
}
ONLINE = re.compile(
    r"\b(curl|wget|npm (i|ci|install)|pip3? install|git (clone|fetch|pull|push))\b|(^|\s)(~|/Users/|/home/)"
)
REWRITTEN = re.compile(r"(^|\s)@\w+|\b(close[sd]?|fix(e[sd])?|resolve[sd]?) #\d+", re.I)


def faults(plan):
    """{job key: [what does not fit]}. Faults of the plan as a whole are under an empty key."""
    out = {"": _shape(plan, PLAN)}
    keys = [i["key"] for i in plan["issues"]]
    seen = {}
    for i in plan["issues"]:
        bad = out[i["key"]] = _shape(i, ISSUE)
        if keys.count(i["key"]) > 1:
            bad.append("the key is used twice")
        if i["risk"] not in ("low", "normal", "high"):
            bad.append("unknown risk")
        if not i["files"] or not 1 <= len(i["acceptance"]) <= 4:
            bad.append("needs files and one to four commands")
        if set(i["depends_on"]) - set(seen):
            bad.append("depends on a job that is missing or comes later")
        for f in i["files"]:
            if re.search(r"[*?\[]|^[/~]|/$", f):
                bad.append(f"{f} is not an exact path")
            if f.startswith(".github/workflows/"):
                bad.append("Foreman cannot push workflow files")
        bad += [
            f"cannot run offline from the repository root: {c}"
            for c in i["acceptance"]
            if ONLINE.search(c)
        ]
        if REWRITTEN.search(i["body"]):
            bad.append("Foreman would rewrite part of the body")
        if not re.search(r"\[[A-Z][A-Z0-9.-]*-\d", i["title"]):
            bad.append("no requirement ID in the title, so commits would not carry one")
        above = set(i["depends_on"])
        for k in i["depends_on"]:
            above |= seen.get(k, (set(), set()))[1]
        for k, (paths, _) in seen.items():
            if paths & set(i["files"]) and k not in above:
                bad.append(f"changes a file of {k} without depending on it")
        seen[i["key"]] = (set(i["files"]), above)
    return out


def _shape(value, fields):
    bad = [f"no {k}" for k in fields if k not in value] + [
        f"extra field {k}" for k in value if k not in fields
    ]
    return bad + [
        f"{k} has the wrong type"
        for k, kind in fields.items()
        if k in value and not isinstance(value[k], kind)
    ]


def schema_faults(path):
    schema = json.loads(Path(path).read_text())
    out = []
    for name, ours, theirs in (
        ("plan", PLAN, schema),
        ("issue", ISSUE, schema["properties"]["issues"]["items"]),
    ):
        if set(theirs["properties"]) != set(ours) or set(theirs["required"]) - set(
            ours
        ):
            out.append(f"the {name} fields are now {sorted(theirs['properties'])}")
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "specs",
        nargs="*",
        default=[
            str(ROOT / "specs/sdd.md"),
            str(ROOT / "examples/library/specs/loans.md"),
        ],
    )
    p.add_argument("--schema")
    p.add_argument("--out")
    args = p.parse_args()
    result = {
        "schema_changes": schema_faults(args.schema) if args.schema else "not compared",
        "faults": {},
    }
    jobs = fit = 0
    for path in args.specs:
        spec = load(path)
        found = faults(foreman(spec))
        jobs += len(found) - 1
        fit += sum(1 for k, v in found.items() if k and not v and not found[""])
        result["faults"][spec.id] = {k or "plan": v for k, v in found.items() if v}
    result.update(jobs=jobs, fit=fit)
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    return 0 if fit == jobs and result["schema_changes"] in ([], "not compared") else 1


if __name__ == "__main__":
    sys.exit(main())
