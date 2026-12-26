"""Find faults in specs before anyone approves them. Every rule here is exact code."""

import re

from . import risk
from .conflict import conflicts
from .spec import ID_RE, SECTIONS
from .words import (
    HEDGES,
    LEAVES,
    NETWORK_WORDS,
    SIZE_WORDS,
    UNDECIDED,
    UNOBSERVABLE,
    UNOBSERVABLE_PHRASES,
    VAGUE,
    VAGUE_PHRASES,
    quantities,
    unquoted,
    verbs,
)

LINE_LIMIT = 400
SMALL_WORDS = 450
ORDER = ("small", "standard", "full")
NETWORK = re.compile(
    r"\b(curl|wget|ssh|scp|brew|apt|apt-get|gh|docker (pull|push|run)|(npm|pnpm|yarn) (i|ci|install|add)|npx -y|pip3? install"
    r"|uv (sync|pip|add)|git (clone|fetch|pull|push))\b"
)
CANNOT_FAIL = re.compile(
    r"^(true|:|echo|exit 0|printf)\b|\|\| *(true|:|echo|exit 0)|; *(true|exit 0) *$|\bset \+e\b"
)
OUTSIDE = re.compile(
    r"(^|[\s=:'\"])(~|\$HOME|/Users/|/home/|/root/)|\bsudo\b|\bcd +(/|\.\.)"
)


def check(specs):
    """All findings for a set of specs that belong together, in file order."""
    found = []
    seen = {}
    for s in specs:
        add = _adder(found, s)
        # sdd: SDD-5
        for line, message in s.faults:
            add("format", line, message)
        _shape(s, add)
        names = _names(s)
        for item in s.items:
            if item.id in seen:
                add(
                    "duplicate",
                    item.line,
                    f"{item.id} is already defined in {seen[item.id]}",
                    item,
                )
            seen.setdefault(item.id, s.path)
            _words(item, add, names)
            _testable(item, add)
        _jobs(s, add)
    _links(specs, found, seen)
    _conflicts(specs, found)
    order = {s.path: n for n, s in enumerate(specs)}
    return sorted(found, key=lambda f: (order[f["spec"]], f["line"], f["rule"]))


def errors(findings):
    return [f for f in findings if f["severity"] == "error"]


def _adder(found, s):
    def add(rule, line, message, item=None, severity="error"):
        row = {
            "rule": rule,
            "severity": severity,
            "spec": s.path,
            "line": line,
            "id": item.id if item else "",
            "message": message,
        }
        # sdd: SDD-40
        if item and rule in item.allow:
            row.update(severity="waived", reason=item.allow[rule])
        found.append(row)

    return add


def _shape(s, add):
    for name, sizes in SECTIONS.items():
        if s.size in sizes and not any(x.strip() for _, x in s.sections.get(name, [])):
            add(
                "section", 1, f'a {s.size} spec needs the section "{name.capitalize()}"'
            )
    paths = [f for j in s.jobs for f in j.files]
    planned = "high" if any(j.risk == "high" for j in s.jobs) else "normal"
    need, why = risk.size(len(s.items), len(s.jobs), paths, planned)
    if s.size in ORDER and ORDER.index(s.size) < ORDER.index(need):
        add("size", 1, f"this needs a {need} spec: {why}")
    if s.size == "small" and s.words() > SMALL_WORDS:
        add(
            "size",
            1,
            f"a small spec fits on one page, at most {SMALL_WORDS} words. This has {s.words()}",
        )
    prefix = s.meta.get("prefix")
    for i in s.items:
        if prefix and not i.id.startswith(prefix + "-"):
            add("prefix", i.line, f"{i.id} does not start with {prefix}-", i)
        if i.id in s.retired:
            add(
                "reused-id",
                i.line,
                f"{i.id} is retired. Give the new behavior a new ID",
                i,
            )
    for line, text, answer in s.questions:
        if not answer:
            add("open-question", line, f"unanswered: {text[:80]}")
    for name in ("why", "design", "decisions", "undo", "not doing", "values"):
        for line, text in s.sections.get(name, []):
            if re.search(r"\b(TBD|TBC|TODO|FIXME)\b|\?\?\?", unquoted(text)):
                add("open-question", line, f"undecided: {text.strip()[:80]}")


def _names(s):
    """Word pairs the spec uses as a name, such as "short link": in three requirements, or under Values."""
    count = {}
    for i in s.items:
        words = re.findall(r"[a-z-]+", unquoted(i.text).lower())
        for pair in {(a, b.rstrip("s")) for a, b in zip(words, words[1:])}:
            count[pair] = count.get(pair, 0) + 1
    vague = {*VAGUE, *SIZE_WORDS}
    named = {f"{a} {b}" for (a, b), n in count.items() if a in vague and n >= 3}
    return named | {v.lower() for v in s.values}


def _words(item, add, names=()):
    text = unquoted(item.text)
    for name in names:
        text = re.sub(rf"\b{re.escape(name)}s?\b", "it", text, flags=re.I)
    low = text.lower()
    # sdd: SDD-10
    undecided = UNDECIDED.search(text) or ("?" in text and re.search(r"[^.]*\?", text))
    if undecided:
        add(
            "open-question",
            item.line,
            f'{item.id} is not decided: "{undecided[0].strip()[:60]}"',
            item,
        )

    hits = [
        p
        for p in VAGUE_PHRASES
        if re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", low)
    ]
    # sdd: SDD-7
    words = re.findall(r"[a-z][a-z-]*", low)
    hits += [
        w
        for w in dict.fromkeys(words)
        if w in VAGUE and not any(w in p.split() for p in hits)
    ]
    # In a condition, "should" describes the world and does not hedge a promise.
    promised = re.findall(r"[a-z-]+", low.partition(" shall ")[2])
    hits += [w for w in dict.fromkeys(promised) if w in HEDGES]
    if not quantities(text):
        hits += [w for w in dict.fromkeys(words) if w in SIZE_WORDS]
    if hits:
        add(
            "vague",
            item.line,
            f"{item.id} uses {', '.join(repr(h) for h in hits)}. Say what it means, with a number or a list",
            item,
        )


def _testable(item, add):
    text = unquoted(item.text)
    response = text.partition(" shall ")[2].strip()
    if not response:
        add(
            "untestable",
            item.line,
            f'{item.id} is not in the form "The system shall response"',
            item,
        )
        return
    if not re.match(r"(The|When|While|If|Where|After|Before)\b", text):
        add(
            "untestable",
            item.line,
            f"{item.id} must start with The, When, While, If or Where",
            item,
        )
    if item.kind == "never" and not response.startswith("never "):
        add(
            "untestable",
            item.line,
            f'{item.id} is under Must never, so it says "shall never"',
            item,
        )
    action = re.sub(r"^(not|never|always) +", "", response)
    first = re.match(r"[a-z-]*", action.lower())[0]
    # sdd: SDD-8
    if first in UNOBSERVABLE or UNOBSERVABLE_PHRASES.match(action):
        add(
            "untestable",
            item.line,
            f'{item.id} has no result a test could see: "shall {response[:50]}"',
            item,
        )
    if text.count(" shall ") > 1:
        add(
            "compound",
            item.line,
            f"{item.id} states more than one response. Split it",
            item,
            "warning",
        )
    if item.kind == "limit":
        if not quantities(text):
            add("untestable", item.line, f"{item.id} is a limit with no number", item)
        if not item.measure:
            add(
                "untestable",
                item.line,
                f'{item.id} needs "measure:", which says how the limit is measured',
                item,
            )


def _links(specs, found, seen):
    items = {i.id: i for s in specs for i in s.items}
    for s in specs:
        add = _adder(found, s)
        for i in s.items:
            # sdd: SDD-9
            event = re.match(r"(when\b|(while|where)\b.*, *when\b)", i.text, re.I)
            if (
                i.kind == "requirement"
                and event
                and not i.fails
                and not i.no_fail_reason
            ):
                add(
                    "no-failure",
                    i.line,
                    f'{i.id} does not say what happens when it fails. Add "fails:" with an ID, or "none: reason"',
                    i,
                )
            if i.no_fail_reason and not i.fails:
                action = i.text.partition(" shall ")[2]
                action = unquoted(action)
                said = [w for w in verbs(action) if w in LEAVES]
                said += [
                    w
                    for w in re.findall(r"[a-z]+", action.lower())
                    if w in NETWORK_WORDS
                ]
                verb = said[0] if said else None
                if verb:
                    add(
                        "no-failure",
                        i.line,
                        f'{i.id} says nothing can fail, and "{verb}" can. Add "fails:" with an ID',
                        i,
                    )
            for ref in i.fails:
                if ref not in items:
                    add(
                        "failure-link",
                        i.line,
                        f"{i.id} names {ref} as its failure case, and no spec defines it",
                        i,
                    )
                elif not re.search(r"\bif\b", items[ref].text, re.I):
                    add(
                        "failure-link",
                        i.line,
                        f"{i.id} names {ref} as its failure case, and {ref} has no If",
                        i,
                    )
        for old, (line, new, _) in s.retired.items():
            for ref in new:
                if ref not in items:
                    add(
                        "failure-link",
                        line,
                        f"{old} is replaced by {ref}, and no spec defines it",
                    )


def _conflicts(specs, found):
    owner = {i.id: s for s in specs for i in s.items}
    items = [i for s in specs for i in s.items]
    values = {k: v for s in specs for k, v in s.values.items()}
    for s in specs:
        for name, (line, stated) in s.values.items():
            if quantities(stated)[:1] != quantities(values[name][1])[:1]:
                _adder(found, s)(
                    "conflict",
                    line,
                    f'"{name}" has two values: {stated} and {values[name][1]}',
                )
    ruled_out = [x for s in specs for x in s.not_doing] if len(specs) == 1 else []
    for item, other, message in conflicts(items, values, ruled_out):
        if other and "conflict" in other.allow and "conflict" not in item.allow:
            item, other = other, item
        _adder(found, owner[item.id])("conflict", item.line, message, item)
    if len(specs) > 1:
        for s in specs:
            for item, other, message in conflicts(s.items, {}, s.not_doing):
                if other is None and "Not doing" in message:
                    _adder(found, s)("conflict", item.line, message, item)


def _jobs(s, add):
    keys = {}
    for j in s.jobs:
        if j.key in keys:
            add("job", j.line, f"two jobs have the key {j.key}")
        keys[j.key] = j
    ids = {i.id for i in s.items}
    for j in s.jobs:
        placeholder = re.search(
            r"\b(test_)?(TODO|TBD|FIXME)(\.py)?\b", " ".join([j.title, j.body, *j.run])
        )
        if placeholder or "TODO.py" in j.files:
            word = placeholder[0] if placeholder else "TODO.py"
            add("open-question", j.line, f'{j.key} still has a placeholder: "{word}"')
        for name in ("covers", "files", "run", "lines"):
            if not getattr(j, name):
                add("job", j.line, f"{j.key} needs {name}")
        for rid in j.covers:
            if rid not in ids:
                add(
                    "job",
                    j.line,
                    f"{j.key} covers {rid}, which this spec does not define",
                )
        for k in j.needs:
            if k not in keys:
                add("job", j.line, f"{j.key} needs {k}, which is not a job here")
        if len(j.run) > 4:
            add("job", j.line, f"{j.key} has {len(j.run)} commands. Four is the most")
        if j.lines > LINE_LIMIT:
            add(
                "job",
                j.line,
                f"{j.key} plans {j.lines} lines. Split it so each change is {LINE_LIMIT} or less",
            )
        for f in j.files:
            if (
                re.search(r"[*?\[\]{}]", f)
                or f.endswith("/")
                or f.startswith(("/", "~", ".."))
            ):
                add(
                    "job",
                    j.line,
                    f"{j.key} names {f}. Use an exact path inside the repository",
                )
        for c in j.run:
            for rx, why in (
                (NETWORK, "needs the network"),
                (CANNOT_FAIL, "cannot fail"),
                (OUTSIDE, "reaches outside the repository"),
            ):
                if rx.search(c):
                    add("job", j.line, f"{j.key}: `{c}` {why}")
    before = ancestors(s.jobs)
    for j in s.jobs:
        if j.key in before[j.key]:
            add("job", j.line, f"{j.key} depends on itself through other jobs")
    for n, a in enumerate(s.jobs):
        for b in s.jobs[n + 1 :]:
            both = set(a.files) & set(b.files)
            # sdd: SDD-19
            if both and a.key not in before[b.key] and b.key not in before[a.key]:
                add(
                    "job",
                    b.line,
                    f"{a.key} and {b.key} both change {sorted(both)[0]}, so one must need the other",
                )
    if s.jobs:
        covered = {r for j in s.jobs for r in j.covers}
        for i in s.items:
            if i.id not in covered:
                add(
                    "uncovered",
                    i.line,
                    f"no job covers {i.id}",
                    i,
                    "error" if i.priority == "must" else "warning",
                )


def ancestors(jobs):
    """For each job key, every job that must finish first."""
    needs = {j.key: set(j.needs) for j in jobs}
    out = {}
    for key in needs:
        todo, done = list(needs[key]), set()
        while todo:
            k = todo.pop()
            if k not in done:
                done.add(k)
                todo += needs.get(k, ())
        out[key] = done
    return out
