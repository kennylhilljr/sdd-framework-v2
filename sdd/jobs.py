"""Turn an approved spec into jobs that an agent can finish without asking questions."""

from . import risk

TITLE = 200


def compile_jobs(spec, only=None):
    """One plain dict for each job, in an order where every job comes after the ones it needs."""
    return [_job(spec, j) for j in _ordered(spec.jobs) if only is None or j.key in only]


def _ordered(jobs):
    left, done, out = list(jobs), set(), []
    while left:
        ready = next(j for j in left if set(j.needs) <= done)
        left.remove(ready)
        done.add(ready.key)
        out.append(ready)
    return out


def _job(spec, j):
    # sdd: SDD-16
    return {
        "key": j.key,
        "title": _title(j),
        "body": _body(spec, j),
        "files": j.files,
        "depends_on": j.needs,
        "risk": risk.risk(j.files, j.risk),  # sdd: SDD-18
        "categories": risk.categories(j.files),
        "requirements": j.covers,
        "acceptance": j.run,
    }


def _title(j):
    """The IDs go in the title because commits and pull requests start from it."""
    ids = list(j.covers)
    while ids and len(j.title) + len(" ".join(ids)) + 3 > TITLE:
        ids.pop()
    more = " ..." if len(ids) < len(j.covers) else ""
    return f"{j.title} [{' '.join(ids)}{more}]"


def _body(spec, j):
    out = [j.body] if j.body else []
    mine = [spec.item(r) for r in j.covers]
    out.append(
        "These must be true when you finish:\n" + "\n".join(_line(i) for i in mine)
    )
    never = [i for i in spec.items if i.kind == "never" and i not in mine]
    if never:
        out.append("These must stay true:\n" + "\n".join(_line(i) for i in never))
    used = [
        f"- {k}: {v}"
        for k, (_, v) in spec.values.items()
        if any(k in i.text.lower() for i in mine)
    ]
    if used:
        out.append("Values:\n" + "\n".join(used))
    if spec.not_doing:
        out.append(
            "Not part of this work:\n" + "\n".join(f"- {x}" for _, x in spec.not_doing)
        )
    example = mine[0].id.replace("-", "_").replace(".", "_")
    marked = [i.id for i in mine if i.important]
    how = [
        f"- Give each requirement at least one test with its ID in the name, such as `test_{example}_...`.",
        "- Each test must fail when the behavior is wrong, not only when the code is missing.",
        f"- Keep the change near {j.lines} lines, and under 400.",
    ]
    if marked:
        how.insert(
            1,
            f"- Put a comment `sdd: ID` on the line above the code that decides each of these: {', '.join(marked)}.",
        )
    out.append("How to finish:\n" + "\n".join(how))
    out.append(f"Spec: {spec.id}, text {spec.sha256[:12]}")
    return "\n\n".join(out)


def _line(i):
    return f"- {i.id}: {i.text}" + (f" Measured by: {i.measure}" if i.measure else "")


def _within(needs, key, only):
    """The chosen jobs that a job needs, directly or through jobs that were left out."""
    out = []
    for k in needs[key]:
        out += [k] if k in only else _within(needs, k, only)
    return list(dict.fromkeys(out))


def foreman(spec, only=None):
    """The same jobs in the shape of Foreman's plan, which refuses any extra field."""
    keep = ("key", "title", "body", "files", "depends_on", "risk", "acceptance")
    issues = [{k: j[k] for k in keep} for j in compile_jobs(spec, only)]
    if only is not None:
        needs = {j.key: j.needs for j in spec.jobs}
        for i in issues:
            i["depends_on"] = _within(needs, i["key"], only)
    design = spec.sections.get("design") or spec.sections.get("why") or []
    return {
        "summary": f"{spec.meta.get('title', spec.id)}: {risk.count(len(issues), 'job')} from an approved spec, text {spec.sha256[:12]}",
        "contradictions": [],
        "assumptions": [f"{text} {answer}" for _, text, answer in spec.questions],
        "design": "\n".join(x for _, x in design).strip(),
        "acceptance": [f"{i.id}: {i.text}" for i in spec.items if i.priority == "must"],
        "issues": issues,
    }
