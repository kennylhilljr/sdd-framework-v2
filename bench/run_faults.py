"""Seeded faults: how many does each framework's checker catch, and how often is it wrong about a clean spec?

    python3 bench/run_faults.py [corpus.json] [--old PATH] [--out FILE]

--old is a checkout of the earlier framework. Without it, only the new one runs.
A catch by the new checker needs an error on a requirement that takes part in the fault. A catch by the old checker
needs only an error or a warning that the clean version of a document does not get, which favors the old one.
"""

import argparse
import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sdd.check import check, errors  # noqa: E402
from sdd.spec import parse  # noqa: E402

CONFIG = {
    "frameworkVersion": "1.1.1",
    "project": {"name": "bench", "description": "bench"},
    "components": {},
}


def new_format(case):
    prefix = case["requirements"][0]["id"].rsplit("-", 1)[0]
    n = len(case["requirements"]) + len(case["must_never"]) + len(case["limits"])
    size = "small" if n <= 8 else "standard"
    out = [
        f"---\nsdd: 1\nid: {case['id']}\ntitle: {case['title']}\nsize: {size}\nprefix: {prefix}\n---\n\n## Why\n\n{case['why']}\n"
    ]
    if case["not_doing"] or size == "standard":
        out.append(
            "## Not doing\n\n"
            + "\n".join(f"- {x}" for x in case["not_doing"] or ["Anything else."])
            + "\n"
        )
    if case["values"]:
        out.append(
            "## Values\n\n"
            + "\n".join(f"- {k}: {v}" for k, v in case["values"].items())
            + "\n"
        )
    ids = []
    for title, key in (
        ("Requirements", "requirements"),
        ("Must never", "must_never"),
        ("Limits", "limits"),
    ):
        rows = []
        for r in case[key]:
            ids.append(r["id"])
            rows.append(f"- **{r['id']}** {r['text']}")
            if r.get("priority", "must") != "must":
                rows.append(f"  - priority: {r['priority']}")
            if r.get("fails"):
                rows.append(
                    "  - fails: "
                    + (
                        r["fails"]
                        if isinstance(r["fails"], str)
                        else ", ".join(r["fails"])
                    )
                )
            if r.get("measure"):
                rows.append(f"  - measure: {r['measure']}")
        if rows:
            out.append(f"## {title}\n\n" + "\n".join(rows) + "\n")
    if size == "standard":
        out.append("## Design\n\nOne module.\n")
        if not case["must_never"]:
            out.append(
                f"## Must never\n\n- **{prefix}-99** The product shall never write outside its data folder.\n"
            )
            ids.append(f"{prefix}-99")
    if case["questions"]:
        rows = [
            f"- [x] {q['text']} Answer: {q['answer']}"
            if q["answer"]
            else f"- [ ] {q['text']}"
            for q in case["questions"]
        ]
        out.append("## Questions\n\n" + "\n".join(rows) + "\n")
    out.append(
        f"## Jobs\n\n### build: Build it\n\n- covers: {', '.join(ids)}\n- files: app.py, test_app.py\n- lines: 200\n- run: `python3 -m unittest test_app`\n"
    )
    return "\n".join(out)


def old_format(case):
    """The same content as an approved component PRD, written the way the old framework asks for it."""
    prefix = case["requirements"][0]["id"].rsplit("-", 1)[0]
    rank = {"must": "P1", "should": "P2", "could": "P3"}
    out = [
        f'---\ntitle: "{case["title"]}"\ntype: prd-component\nversion: 1\nstatus: approved\nowner: "Owner"\nprefix: {prefix}\napproved: 2026-01-01\napproved_by: "Owner"\n---\n'
    ]
    out.append(f"# {case['title']}\n\n## Problem\n\n{case['why']}\n")
    if case["values"]:
        out.append(
            "\n".join(f"The {k} is {v}." for k, v in case["values"].items()) + "\n"
        )
    out.append(
        "## Non-goals\n\n" + "\n".join(f"- {x}" for x in case["not_doing"]) + "\n"
    )
    out.append(
        "## Acceptance criteria\n\n| ID | Criterion | Priority |\n| --- | --- | --- |"
    )
    out += [
        f"| {r['id']} | {r['text']} | {rank[r.get('priority') or 'must']} |"
        for r in case["requirements"]
    ]
    for title, kind, key in (
        ("Invariants", "INV", "must_never"),
        ("Non-functional requirements", "NFR", "limits"),
    ):
        if case[key]:
            out.append(
                f"\n## {title}\n\n| ID | Text | Measured by |\n| --- | --- | --- |"
            )
            out += [
                f"| {prefix}-{kind}-{n} | {r['text']} | {r.get('measure', '')} |"
                for n, r in enumerate(case[key], 1)
            ]
    out.append("\n## Edge cases and error behavior\n")
    out += [
        f"- {r['id']}: {r['fails'] if isinstance(r['fails'], str) else 'see ' + ', '.join(r['fails'])}"
        for r in case["requirements"]
        if r.get("fails")
    ]
    out.append("\n## Assumptions and open questions\n")
    out += [
        f"- [x] Q: {q['text']} Resolved: {q['answer']}"
        if q["answer"]
        else f"- [ ] Q: {q['text']}"
        for q in case["questions"]
    ]
    return "\n".join(out) + "\n"


def run_new(case):
    s = parse(new_format(case), f"{case['id']}.md")
    found = errors(check([s]))
    bad = set(case["bad"])
    if case["class"] == "clean":
        hit = bool(found)
    elif not bad:
        hit = any(f["rule"] == "open-question" for f in found)
    else:
        hit = any(f["id"] in bad or any(b in f["message"] for b in bad) for f in found)
    return hit, [f"{f['rule']} {f['id']}: {f['message']}" for f in found]


def run_old(case, old):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp, "docs/prd/components")
        folder.mkdir(parents=True)
        prefix = case["requirements"][0]["id"].rsplit("-", 1)[0]
        Path(tmp, "sdd.config.json").write_text(
            json.dumps(
                {**CONFIG, "components": {"app": {"prefix": prefix, "paths": ["src"]}}}
            )
        )
        (folder / "PRD-app-v1.md").write_text(old_format(case))
        p = subprocess.run(
            [
                "node",
                str(Path(old, "tools/spec-lint/spec-lint.mjs")),
                "--root",
                tmp,
                "--json",
            ],
            capture_output=True,
            text=True,
        )
        data = json.loads(p.stdout)
        rows = [
            f"{x.get('msg')}" for k in ("errors", "warnings") for x in data.get(k, [])
        ]
        return bool(rows), rows


RULES = {
    "contradiction": {"conflict"},
    "vague": {"vague"},
    "untestable": {"untestable"},
    "missing-failure": {"no-failure", "failure-link"},
    "open-question": {"open-question"},
}


def right_reason(cases):
    """Catches by the new checker where the rule that fired is the one for the planted fault."""
    count = 0
    for c in cases:
        if c["class"] != "clean":
            hit, found = run_new(c)
            names = {
                f.split(":")[0].split(" ")[0]
                for f in found
                if not c["bad"] or f.split(":")[0].split(" ")[-1] in c["bad"]
            }
            count += hit and bool(names & RULES[c["class"]])
    return count


def score(cases, run):
    rows = [(c, *run(c)) for c in cases]
    faulty = [r for r in rows if r[0]["class"] != "clean"]
    clean = [r for r in rows if r[0]["class"] == "clean"]
    by = collections.defaultdict(lambda: [0, 0])
    for c, hit, _ in faulty:
        by[c["class"]][0] += hit
        by[c["class"]][1] += 1
    return {
        "faulty": len(faulty),
        "caught": sum(h for _, h, _ in faulty),
        "caught_share": round(sum(h for _, h, _ in faulty) / len(faulty), 3),
        "clean": len(clean),
        "false_alarms": sum(h for _, h, _ in clean),
        "by_class": {k: f"{a} of {b}" for k, (a, b) in by.items()},
        "missed": [c["id"] for c, h, _ in faulty if not h],
        "false_alarm_cases": {c["id"]: why for c, h, why in clean if h},
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("corpus", nargs="?", default=str(ROOT / "bench/faults/heldout.json"))
    p.add_argument("--old")
    p.add_argument("--out")
    args = p.parse_args()
    cases = json.loads(Path(args.corpus).read_text())
    result = {"corpus": Path(args.corpus).name, "new": score(cases, run_new)}
    result["new"]["caught_for_the_right_reason"] = right_reason(cases)
    if args.old:
        result["old"] = score(cases, lambda c: run_old(c, args.old))
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
