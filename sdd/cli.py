"""The command line. Exit codes: 0 good, 1 a problem was found, 2 used wrongly or could not run."""

import argparse
import json
import re
import sys
from pathlib import Path

from . import VERSION, approve, evidence, importer, jobs, judge, mutate, risk, template
from .check import check, errors
from .preflight import preflight
from .sandbox import NotIsolated
from .spec import find, load


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result, lines, code = args.go(args)
    except NotIsolated as e:
        result, lines, code = {"error": str(e), "isolated": False}, [str(e)], 1
    except (ValueError, OSError) as e:
        result, lines, code = {"error": str(e)}, [f"error: {e}"], 2
    # sdd: SDD-31
    if args.json:
        lines = [json.dumps({"ok": code == 0, **result}, indent=2, ensure_ascii=False)]
    print(
        "\n".join(lines), file=sys.stderr if code == 2 and not args.json else sys.stdout
    )
    return code


def _parser():
    p = argparse.ArgumentParser(
        prog="sdd",
        description="Write specs that agents can build from, and check the result.",
    )
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, go, help, spec=True):
        c = sub.add_parser(name, help=help, description=help)
        c.set_defaults(go=go)
        c.add_argument("--json", action="store_true", help="print one JSON object")
        c.add_argument(
            "--root",
            default=".",
            help="the repository, when it is not the current folder",
        )
        if spec:
            c.add_argument("spec", help="a spec ID or a path to a spec file")
        return c

    c = add("new", _new, "write a spec template of the size the work needs", spec=False)
    c.add_argument("name", help="short lowercase name")
    c.add_argument("--title")
    c.add_argument(
        "--files", default="", help="files you expect to change, separated by commas"
    )
    c.add_argument(
        "--requirements", type=int, default=1, help="how many requirements you expect"
    )
    c.add_argument("--jobs", type=int, default=1, help="how many jobs you expect")
    c.add_argument(
        "--size",
        choices=("small", "standard", "full"),
        help="use this size and ignore the recommendation",
    )
    c = add(
        "check",
        _check,
        "find faults in every spec, or in the ones you name",
        spec=False,
    )
    c.add_argument("spec", nargs="*", help="spec IDs or paths")
    c.add_argument(
        "--model",
        metavar="COMMAND",
        help="also ask a model. The command reads a prompt on standard input",
    )
    c = add("approve", _approve, "approve the exact text of a spec")
    c.add_argument("--by", required=True, help="who approves")
    c.add_argument("--key", help="an SSH private key to sign with")
    c = add("jobs", _jobs, "print the jobs of an approved spec")
    c.add_argument(
        "--foreman", action="store_true", help="print a Foreman plan as JSON"
    )
    c.add_argument(
        "--changed",
        action="store_true",
        help="only the jobs that the last change opened",
    )
    c = add(
        "preflight",
        _preflight,
        "run each acceptance command offline before any work starts",
    )
    c.add_argument("--job", action="append", help="only this job")
    c.add_argument(
        "--weak", action="store_true", help="accept a run that is not isolated"
    )
    c = add(
        "evidence", _evidence, "run the tests and show which requirements they prove"
    )
    c.add_argument("--job", help="only this job")
    c.add_argument(
        "--weak", action="store_true", help="accept a run that is not isolated"
    )
    c.add_argument("--base", help="compare with this commit")
    c.add_argument(
        "--claims",
        default="",
        help="risk categories an agent claimed, separated by commas",
    )
    c = add(
        "break", _break, "break marked code on purpose and see whether the tests notice"
    )
    c.add_argument("--id", action="append", help="only this requirement")
    c.add_argument(
        "--weak", action="store_true", help="accept a run that is not isolated"
    )
    add(
        "change",
        _change,
        "list what differs from the approved text and which jobs that opens",
    )
    c = add(
        "trace",
        _trace,
        "follow one ID to its jobs, tests, code, commits and pull requests",
        spec=False,
    )
    c.add_argument("id")
    c = add(
        "import",
        _import,
        "read requirements from existing Markdown. Shows them unless told to write",
        spec=False,
    )
    c.add_argument("paths", nargs="+")
    c.add_argument(
        "--write", action="store_true", help="write a draft spec for each document"
    )
    return p


def _load(args):
    path = Path(args.spec)
    if not path.is_file():
        path = Path(args.root) / "specs" / f"{args.spec}.md"
    if not path.is_file():
        raise ValueError(f"there is no spec {args.spec}. Looked for {path}")
    return load(path)


def _findings(spec, args):
    """Findings for one spec, checked together with the specs around it."""
    others = [
        s
        for s in find(args.root)
        if Path(s.path).resolve() != Path(spec.path).resolve()
    ]
    return [
        f
        for f in check([*others, spec]) + approve.lost_ids(spec)
        if f["spec"] == spec.path
    ]


def _say(f):
    where = f"{f['spec']}:{f['line']}"
    if f["severity"] == "waived":
        return f"{where}: waived {f['rule']}: {f['message']} Reason: {f['reason']}"
    return f"{where}: {f['severity']} {f['rule']}: {f['message']}"


def _new(args):
    if not re.fullmatch(r"[a-z][a-z0-9-]*", args.name):
        raise ValueError(
            "a name is lowercase letters, digits and hyphens, and starts with a letter"
        )
    files = [f.strip() for f in args.files.split(",") if f.strip()]
    # sdd: SDD-1
    size, why = risk.size(args.requirements, args.jobs, files)
    size = args.size or size
    title = args.title or args.name.replace("-", " ").capitalize()
    path = Path(args.root) / "specs" / f"{args.name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    # sdd: SDD-2, SDD-34
    with open(path, "x") as f:
        f.write(template.text(args.name, title, size, files))
    lines = [
        f"wrote {path}, size {size}: {why}",
        "Replace every TODO, then run: sdd check " + args.name,
    ]
    return {"path": str(path), "size": size, "why": why}, lines, 0


def _check(args):
    everything = find(args.root)
    if args.spec:
        chosen = [_load(argparse.Namespace(spec=x, root=args.root)) for x in args.spec]
        found = [f for s in chosen for f in _findings(s, args)]
    else:
        chosen = everything
        found = check(everything) + [f for s in everything for f in approve.lost_ids(s)]
    if not chosen:
        raise ValueError(f"no specs in {Path(args.root) / 'specs'}")
    bad = errors(found)
    lines = [_say(f) for f in found]
    result = {"specs": [s.path for s in chosen], "findings": found}
    if args.model:
        result["model"] = {}
        for s in chosen:
            said = result["model"][s.path] = judge.ask(s, args.model)
            lines.append(
                f"A model's opinion on {s.path}. It does not change the result. Dropped {said['dropped']} without a real quote."
            )
            lines += [
                f'  {f["class"]} {", ".join(f["ids"] or [])}: {f["why"]} "{f["quote"]}"'
                for f in said["findings"]
            ]
    lines.append(
        f"{risk.count(len(chosen), 'spec')}, {risk.count(len(bad), 'error')}, {risk.count(len(found) - len(bad), 'other finding')}"
    )
    # sdd: SDD-4
    return result, lines, 1 if bad else 0


def _approve(args):
    spec = _load(args)
    found = _findings(spec, args)
    lines = [_say(f) for f in found]
    # sdd: SDD-14
    if errors(found):
        return {"findings": found}, [*lines, "not approved: fix the errors first"], 1
    rec = approve.approve(spec, args.by, args.root, args.key)
    now = approve.state(spec, args.root)
    lines += [
        f"approved {spec.path}, text {rec['sha256'][:12]}, by {args.by}",
        now["why"],
    ]
    return {"findings": found, "approval": rec, "state": now}, lines, 0


def _jobs(args):
    spec = _load(args)
    now = approve.state(spec, args.root)
    # sdd: SDD-17
    if not now["valid"]:
        return (
            {"approval": now},
            [f"no jobs: {now['why']}. Run: sdd approve {spec.id} --by NAME"],
            1,
        )
    only = approve.change(spec, args.root)["jobs"] if args.changed else None
    if args.foreman:
        plan = jobs.foreman(spec, only)
        return (
            {"plan": plan} if args.json else plan,
            [json.dumps(plan, indent=2, ensure_ascii=False)],
            0,
        )
    rows = jobs.compile_jobs(spec, only)
    lines = []
    for j in rows:
        lines += [
            f"## {j['key']}: {j['title']}",
            "",
            j["body"],
            "",
            f"Files: {', '.join(j['files'])}",
            f"Needs: {', '.join(j['depends_on']) or 'none'}",
            f"Risk: {j['risk']}",
            *(f"Run: {c}" for c in j["acceptance"]),
            "",
        ]
    return (
        {"approval": now, "jobs": rows},
        [
            *lines,
            f"{risk.count(len(rows), 'job')}. Try the commands first: sdd preflight {spec.id}",
        ],
        0,
    )


def _preflight(args):
    result = preflight(_load(args), args.root, args.job, args.weak)
    lines = [f"note: {n}" for n in result["notes"]]
    for j in result["jobs"]:
        lines.append(f"{j['key']}: {'ready' if j['ok'] else 'not ready'}")
        lines += [
            f"  {c['verdict']}: {c['command']} ({c['why']})" for c in j["commands"]
        ]
    return result, lines, 0 if result["ok"] else 1


def _evidence(args):
    claims = [c.strip() for c in args.claims.split(",") if c.strip()]
    r = evidence.collect(_load(args), args.root, args.base, args.job, claims, args.weak)
    lines = [
        f"Commit {r['commit'][:12] or 'none'}, approval: {r['approval']['why']}, {r['tests_run']} tests run",
        "",
    ]
    lines += [f"note: {n}" for n in r["notes"]]
    if r["output"]:
        lines += ["No test results. The end of the output:", r["output"], ""]
    lines += ["| Requirement | Result | Tests |", "| --- | --- | --- |"]
    lines += [
        f"| {x['id']} | {x['status']} | {len(x['tests'])} |" for x in r["requirements"]
    ]
    if r["change"]:
        c = r["change"]
        lines += [
            "",
            f"Change since {c['base']}: {c['lines']} lines in {len(c['paths'])} files, risk {c['risk']}, {', '.join(c['categories']) or 'no special category'}",
        ]
        lines += (
            [
                f"Claimed and not supported by any path: {', '.join(c['unsupported_claims'])}"
            ]
            if c["unsupported_claims"]
            else []
        )
        lines += (
            [f"Outside the plan: {', '.join(c['outside_plan'])}"]
            if c["outside_plan"]
            else []
        )
        lines += ["This change is over 400 lines"] if c["over_limit"] else []
    lines += [
        "",
        f"Unproven: {', '.join(r['unproven']) or 'none'}",
        "Passed means a linked test ran and passed. Run sdd break to see whether it would notice a fault.",
    ]
    return r, lines, 0 if r["ok"] else 1


def _break(args):
    r = mutate.strength(_load(args), args.root, args.id, weak=args.weak)
    lines = [f"note: {n}" for n in r["notes"]]
    for x in r["requirements"]:
        lines.append(
            f"{x['id']}: {'strong' if x['strong'] else 'weak'}, {x['noticed']} of {x['faults']} faults noticed {x['why']}".rstrip()
        )
        lines += [
            f"  missed at {m['file']}:{m['line']}: {m['was']}  ->  {m['now']}"
            for m in x["missed"]
        ]
    lines.append(f"Weak: {', '.join(r['weak']) or 'none'}")
    return r, lines, 0 if r["ok"] else 1


def _change(args):
    r = approve.change(_load(args), args.root)
    lines = [
        f"{x['id']} {x['change']}: jobs {', '.join(x['jobs']) or 'none'}; tests {len(x['tests'])}; files {', '.join(x['files']) or 'none'}"
        for x in r["requirements"]
    ]
    return r, [*lines, f"Open jobs: {', '.join(r['jobs']) or 'none'}"], 0


def _trace(args):
    r = evidence.trace(find(args.root), args.id, args.root)
    # sdd: SDD-33
    if not r:
        return {"id": args.id}, [f"{args.id} is not in any spec"], 1
    lines = [
        f"{r['id']}: {r['text']}",
        f"Spec: {r['spec']}:{r['line']}",
        f"Jobs: {', '.join(r['jobs']) or 'none'}",
        f"Files: {', '.join(r['files']) or 'none'}",
    ]
    lines += [f"Test: {t['file']}:{t['line']} {t['name']}" for t in r["tests"]]
    lines += [f"Code: {c['file']}:{c['line']}" for c in r["code"]]
    lines += [f"Commit: {c['commit']} {c['subject']}" for c in r["commits"]]
    lines += [f"Pull request: #{n}" for n in r["pull_requests"]]
    return r, lines, 0


def _import(args):
    r = importer.read(args.paths)
    lines = [f"{i['file']}:{i['line']}: {i['id']} {i['text']}" for i in r["items"]]
    lines += [
        f"{i['id']} is also defined at {', '.join(i['also'])}"
        for i in r["items"]
        if i["also"]
    ]
    lines += [
        f"{u['where']}: {u['id']} is mentioned and never defined"
        for u in r["undefined"]
    ]
    lines.append(
        f"{len(r['items'])} requirements, {len(r['retired'])} retired, {len(r['undefined'])} undefined, in {len(r['files'])} files"
    )
    # sdd: SDD-29
    if args.write:
        r["written"], r["kept"] = importer.write(r, args.root)
        lines += [f"wrote {p}" for p in r["written"]] + [
            f"left alone, it exists: {p}" for p in r["kept"]
        ]
    else:
        lines.append("Nothing was written. Add --write to create drafts in specs/")
    return r, lines, 0 if r["items"] or r["retired"] else 1
