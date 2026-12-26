"""The model step of both frameworks on the same seeded faults.

    python3 bench/model_arm.py export CORPUS FOLDER --old PATH
    python3 bench/model_arm.py score CORPUS FOLDER --old PATH [--out FILE]

export writes each case in both formats without its label, and the prompt each model gets. A model run for each
framework then writes FOLDER/new.json and FOLDER/old.json: {"case ID": [{"ids": [], "quote": "", "why": ""}]}.
score counts a fault as caught when the code or the model points at a requirement that takes part in it.
"""

import argparse
import json
from pathlib import Path

from run_faults import new_format, old_format, run_new, run_old

from sdd.judge import PROMPT, keep

OLD_PROMPT = """The files here are product requirement documents. For each one, do step 2 of the consistency pass described in
{skill}: coverage, contradiction, implicit scope, testability. Also list each gap or fork you would put to the owner as a
question in step 4. Do not change the documents and do not run any other step.
"""


def export(cases, folder, old):
    for name, render in (("new", new_format), ("old", old_format)):
        (folder / name).mkdir(parents=True, exist_ok=True)
        for c in cases:
            (folder / name / f"{c['id']}.md").write_text(render(c))
    (folder / "new-prompt.txt").write_text(PROMPT)
    skill = Path(old, ".claude/skills/sdd-clarify/SKILL.md")
    (folder / "old-prompt.txt").write_text(OLD_PROMPT.format(skill=skill))


def aliases(case):
    """The old format numbers invariants and limits on their own, so map those IDs back."""
    prefix = case["requirements"][0]["id"].rsplit("-", 1)[0]
    out = {}
    for kind, key in (("INV", "must_never"), ("NFR", "limits")):
        for n, r in enumerate(case[key], 1):
            out[f"{prefix}-{kind}-{n}"] = r["id"]
    return out


def model_hit(case, findings, names):
    if case["class"] == "clean":
        return bool(findings)
    ids = {names.get(i, i) for f in findings for i in f.get("ids") or []}
    if not case["bad"]:
        asked = [q["text"].lower() for q in case["questions"] if not q["answer"]]
        return any(
            str(f.get("quote", "")).lower().strip()
            and any(
                str(f["quote"]).lower().strip(" -[]") in a
                or a in str(f["quote"]).lower()
                for a in asked
            )
            for f in findings
        )
    return bool(ids & set(case["bad"]))


def score(cases, folder, old):
    said = {n: json.loads((folder / f"{n}.json").read_text()) for n in ("new", "old")}
    out = {}
    for name in ("new", "old"):
        rows, dropped = [], 0
        for c in cases:
            found = said[name].get(c["id"], [])
            if name == "new":
                kept = keep(new_format(c), json.dumps(found))
                found, dropped = kept["findings"], dropped + kept["dropped"]
            code = (run_new(c) if name == "new" else run_old(c, old))[0]
            rows.append(
                (c, code, model_hit(c, found, aliases(c) if name == "old" else {}))
            )
        faulty = [r for r in rows if r[0]["class"] != "clean"]
        clean = [r for r in rows if r[0]["class"] == "clean"]
        out[name] = {
            "faulty": len(faulty),
            "clean": len(clean),
            "dropped_for_false_quote": dropped,
            "caught_by_model": sum(m for _, _, m in faulty),
            "caught_by_either": sum(c or m for _, c, m in faulty),
            "clean_flagged_by_model": sum(m for _, _, m in clean),
            "clean_flagged_by_either": sum(c or m for _, c, m in clean),
            "missed_by_both": [c["id"] for c, a, b in faulty if not (a or b)],
        }
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("export", "score"))
    p.add_argument("corpus")
    p.add_argument("folder", type=Path)
    p.add_argument("--old", required=True)
    p.add_argument("--out")
    args = p.parse_args()
    cases = json.loads(Path(args.corpus).read_text())
    if args.action == "export":
        export(cases, args.folder, args.old)
        return
    text = json.dumps(
        {"corpus": Path(args.corpus).name, **score(cases, args.folder, args.old)},
        indent=2,
    )
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
