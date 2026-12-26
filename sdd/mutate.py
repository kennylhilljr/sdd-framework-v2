"""Break marked code on purpose and see whether the linked tests notice."""

import re
from pathlib import Path

from .approve import settings
from .evidence import link, run_tests, test_command, verdict
from .links import scan
from .sandbox import clean_copy, prepare, require
from .spec import known

THRESHOLD = 0.6
MOST = 12
HASH = re.compile(r"\.(py|rb|sh|ya?ml|toml|pl|r)$")
SWAPS = [
    (r"===", "!=="),
    (r"!==", "==="),
    (r"(?<![=!])==(?!=)", "!="),
    (r"!=(?!=)", "=="),
    (r"<=", ">"),
    (r">=", "<"),
    (r"(?<= )<(?= )", ">="),
    (r"(?<= )>(?= )", "<="),
    (r"\band\b", "or"),
    (r"\bor\b", "and"),
    (r"&&", "||"),
    (r"\|\|", "&&"),
    (r"\bTrue\b", "False"),
    (r"\bFalse\b", "True"),
    (r"\btrue\b", "false"),
    (r"\bfalse\b", "true"),
    (r"\bis not\b", "is"),
    (r"\bis\b(?! not)", "is not"),
    (r"\bnot in\b", "in"),
    (r"(?<!not )(?<!for )\bin\b", "not in"),
    (r"\bnot (?!in\b)", ""),
    (r"(?<=[\w)\]] )\+(?= )", "-"),
    (r"(?<=[\w)\]] )-(?= )", "+"),
]


def block(lines, at):
    """The line numbers (from 0) that a marker on line `at` covers."""
    code = re.split(r"#|//|/\*|<!--", lines[at])[0]
    if code.strip():
        return [at]
    n = at + 1
    while n < len(lines) and re.match(r"\s*(#|//|/?\*|@|$)", lines[n]):
        n += 1
    if n >= len(lines):
        return []
    depth = _indent(lines[n])
    out, opens = [n], bool(re.search(r"[:{(\[]\s*$", lines[n]))
    for k in range(n + 1, len(lines)):
        text = lines[k]
        if re.search(r"\bsdd: *[A-Z]", text):
            break  # the next marker starts its own block
        if not text.strip():
            if opens:
                continue
            break
        if _indent(text) < depth or (
            opens
            and _indent(text) == depth
            and not re.match(r"\s*([)}\]]|else|elif|except|finally|catch)", text)
        ):
            break
        out.append(k)
    return out


def _indent(line):
    return len(line) - len(line.lstrip())


def _mask(line, path):
    """The line with strings and comments blanked out, so a swap never lands inside one."""
    hide = lambda m: " " * len(m[0])
    line = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`", hide, line)
    return re.sub(r"#.*$" if HASH.search(path) else r"//.*$|/\*.*?\*/", hide, line)


def breaks(lines, numbers, path):
    """Yield (line number, new line) for each way to break the block."""
    python = path.endswith(".py")
    for n in numbers:
        line = lines[n]
        mask = _mask(line, path)
        if not mask.strip() and not line.strip().startswith(("'", '"')):
            continue
        header = re.match(
            r"\s*(async )?(def|class|import|from|function|export|@)\b", line
        )
        docstring = re.match(r"\s*[rf]?(\"\"\"|''')", line)
        if header or docstring:
            continue
        for rx, new in SWAPS:
            for m in re.finditer(rx, mask):
                yield n, line[: m.start()] + new + line[m.end() :]
        for m in re.finditer(r"(?<![\w.])\d+(?![\w.])", mask):
            yield n, line[: m.start()] + str(int(m[0]) + 1) + line[m.end() :]
        for m in re.finditer(r"\"([^\"\\]+)\"|'([^'\\]+)'", line):
            if mask[m.start()] == " " and not re.search(r"#|//", mask[: m.start()]):
                yield (
                    n,
                    line[: m.start()] + m[0][0] + "broken" + m[0][0] + line[m.end() :],
                )
        if python:
            space = line[: _indent(line)]
            if re.match(r"\s*return\b +(?!None\b)\S", mask) and mask.count(
                "("
            ) == mask.count(")"):
                yield n, f"{space}return None"
            elif (
                re.match(r"\s*(raise\b|[\w.\[\]]+ *(\(|[-+*/|]?= ))", mask)
                and mask.count("(") == mask.count(")")
                and not mask.rstrip().endswith((":", ","))
            ):
                yield n, f"{space}pass"


def _parses(text, path):
    if not path.endswith(".py"):
        return True
    try:
        compile(text, path, "exec")
    except (SyntaxError, ValueError):
        return False
    return True


def mutants(text, path, at):
    """Up to MOST different broken versions of a file, spread over the marked block."""
    lines = text.split("\n")
    out, seen = [], {text}
    for n, new in breaks(lines, block(lines, at), path):
        broken = "\n".join([*lines[:n], new, *lines[n + 1 :]])
        if broken not in seen and _parses(broken, path):
            seen.add(broken)
            out.append(
                {
                    "file": path,
                    "line": n + 1,
                    "was": lines[n].strip(),
                    "now": new.strip(),
                    "text": broken,
                }
            )
    step = max(1, len(out) / MOST)
    return [out[int(k * step)] for k in range(min(len(out), MOST))]


def strength(spec, root=".", only=None, timeout=120, weak=False):
    """For each important requirement, the share of faults its linked tests notice."""
    known(only, [i.id for i in spec.items], "requirement")
    warnings = require(weak)
    ids = [i.id for i in spec.items if (i.id in only if only else i.important)]
    everyone = {i.id for i in spec.items}
    rows = []
    with clean_copy(root) as (work, notes):
        places = scan(work, everyone)
        prepare(work, settings(root).get("setup", []))
        for rid in ids:
            rows.append(_one(rid, places[rid], work, everyone, timeout))
    weak_ids = [r["id"] for r in rows if not r["strong"]]
    return {
        "spec": spec.id,
        "threshold": THRESHOLD,
        "requirements": rows,
        "weak": weak_ids,
        "notes": [*warnings, *notes],
        "ok": not weak_ids,
    }


def _one(rid, places, work, everyone, timeout):
    row = {
        "id": rid,
        "strong": False,
        "noticed": 0,
        "faults": 0,
        "marked": [],
        "missed": [],
        "why": "",
    }
    if not places["code"]:
        return {**row, "why": "no code carries this ID in a `sdd:` comment"}
    if not places["tests"]:
        return {**row, "why": "no test has this ID in its name"}
    command, report = test_command(work, sorted({t["file"] for t in places["tests"]}))
    usual = link(everyone, run_tests(work, command, report, timeout)[0])[rid]
    if verdict(usual) != "passed":
        return {
            **row,
            "why": f"its tests do not pass before anything is broken: {verdict(usual)}",
        }
    for mark in places["code"]:
        path = Path(work, mark["file"])
        text = path.read_text()
        for m in mutants(text, mark["file"], mark["line"] - 1):
            path.write_text(m["text"])
            try:
                results, _ = run_tests(work, command, report, timeout)
            finally:
                path.write_text(text)
            row["faults"] += 1
            # sdd: SDD-25
            if verdict(link(everyone, results)[rid]) == "passed":
                row["missed"].append({k: m[k] for k in ("file", "line", "was", "now")})
            else:
                row["noticed"] += 1
        lines = block(text.split("\n"), mark["line"] - 1)
        row["marked"].append(
            f"{mark['file']}:{lines[0] + 1}-{lines[-1] + 1}"
            if lines
            else f"{mark['file']}:{mark['line']}"
        )
    if not row["faults"]:
        return {**row, "why": "the marked code has nothing to break"}
    # sdd: SDD-26
    share = row["noticed"] / row["faults"]
    why = (
        ""
        if share >= THRESHOLD
        else f"its tests notice {row['noticed']} of {row['faults']} faults"
    )
    return {**row, "strong": share >= THRESHOLD, "why": why}
