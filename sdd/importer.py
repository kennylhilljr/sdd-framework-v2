"""Read requirements out of existing Markdown documents. A dry run unless told to write."""

import itertools
import re
from pathlib import Path

from . import risk
from .spec import ID, ID_RE

CELL_ID = re.compile(rf"^[*`\[ ]*({ID})[*`\] ]*(?:\([^)]*\))?$")
BULLET = re.compile(rf"^\s*(?:[-*+]|\d+\.)\s+\**`?({ID})`?(?:[.:]?\**[.:]?)\s+(\S.*)$")
# The rest of a bullet: indented text that starts no bullet, table, heading or code of its own.
WRAPPED = re.compile(r"^\s+(?!(?:[-*+]|\d+[.)])\s|\||#|```)\S")
HEADING = re.compile(rf"^#{{2,6}}\s+\**({ID})\**[.: ]+(\S.*)$")
TEXT_COLUMN = re.compile(
    r"requirement|criterion|criteria|must never|never|statement|description|decision|measure|target|story|capability|behaviou?r|test\b",
    re.I,
)
PRIORITY = {
    "p0": "must",
    "p1": "must",
    "p2": "should",
    "p3": "could",
    "must": "must",
    "should": "should",
    "could": "could",
}
KNOWN = {"FR", "NFR", "INV", "OUT", "AC", "US", "REQ", "SC"}
GONE = re.compile(r"^\**(removed|reserved|withdrawn|retired|deprecated)\b", re.I)


def read(paths):
    """Find every definition and every mention in the given files and folders."""
    docs = []
    for p in map(Path, paths):
        docs += sorted(p.rglob("*.md")) if p.is_dir() else [p]
    found, retired, mentions = {}, {}, {}
    for doc in docs:
        text = doc.read_text()
        for row in _definitions(text):
            row["file"] = str(doc)
            if row["kind"] == "retired":
                retired.setdefault(row["id"], row)
            else:
                found.setdefault(row["id"], []).append(row)
        for n, line in enumerate(text.splitlines(), 1):
            for m in ID_RE.finditer(line):
                mentions.setdefault(m[0], f"{doc}:{n}")
    prefixes = {_prefix(i) for i in [*found, *retired]} | KNOWN
    items = []
    for rid, rows in found.items():
        first = next((r for r in rows if not GONE.match(r["text"])), rows[0])
        if GONE.match(first["text"]):
            retired.setdefault(rid, first)
        else:
            items.append(
                {
                    **first,
                    "also": [
                        f"{r['file']}:{r['line']}" for r in rows if r is not first
                    ],
                }
            )
    # sdd: SDD-30
    undefined = [
        {"id": i, "where": w}
        for i, w in sorted(mentions.items())
        if i not in found and i not in retired and _prefix(i) in prefixes
    ]
    return {
        "files": [str(d) for d in docs],
        "items": items,
        "retired": list(retired.values()),
        "undefined": undefined,
    }


def _prefix(rid):
    return re.sub(r"-[A-Z]*\d+(\.\d+)*$", "", rid)


def _definitions(text):
    title, headers, fenced = "", None, False
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        if line.startswith("#"):
            title = line.lstrip("# ")
            m = HEADING.match(line)
            if m:
                yield _row(m[1], m[2], title, n)
        if line.lstrip().startswith("|"):
            cells = [
                c.strip().replace("\\|", "|")
                for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))
            ]
            if headers is None:
                headers = cells
                continue
            m = CELL_ID.match(cells[0])
            if m and len(cells) > 1:
                yield _table_row(m[1], headers, cells, title, n)
            elif any(GONE.match(c) for c in cells[1:]):
                # sdd: SDD-29
                for rid in _spread(cells[0]):
                    reason = next(c for c in cells[1:] if GONE.match(c))
                    yield {**_row(rid, reason, title, n), "kind": "retired"}
            continue
        headers = None
        m = BULLET.match(line)
        if m:
            more = itertools.takewhile(WRAPPED.match, lines[n:])
            words = " ".join([m[2].strip(), *(x.strip() for x in more)])
            yield _row(m[1], words, title, n)


def _spread(cell):
    """Every ID in a cell such as "FR-1.2 to FR-1.5, FR-1.9"."""
    ids = ID_RE.findall(cell)
    for first, last in re.findall(rf"({ID}) *(?:to|through) *({ID})", cell):
        head, low = re.fullmatch(r"(.*?)(\d+)", first).groups()
        high = re.search(r"\d+$", last)[0]
        if last.startswith(head):
            ids += [
                f"{head}{str(k).zfill(len(low))}"
                for k in range(int(low), int(high) + 1)
            ]
    return list(dict.fromkeys(ids))


def _table_row(rid, headers, cells, title, n):
    pairs = list(zip(headers, cells))[1:]
    names = [h.lower() for h, _ in pairs]
    if "replaced by" in names:
        fields = dict(zip(names, (c for _, c in pairs)))
        return {
            **_row(
                rid, fields.get("reason") or fields.get("status") or "retired", title, n
            ),
            "kind": "retired",
            "replaced": ID_RE.findall(fields["replaced by"]),
        }
    at = next(
        (
            k
            for k, (h, c) in enumerate(pairs)
            if TEXT_COLUMN.search(h) and c and not re.fullmatch(ID, c)
        ),
        0,
    )
    row = _row(rid, pairs[at][1], title, n)
    for k, (h, c) in enumerate(pairs):
        if h.lower() == "priority" and c.lower() in PRIORITY:
            row["priority"] = PRIORITY[c.lower()]
        elif k != at and c:
            row["note"].append(f"{h}: {c}")
    return row


def _row(rid, text, title, n):
    kind = "requirement"
    if re.search(r"-?INV-\d", rid) or re.search(r"must never|invariant", title, re.I):
        kind = "never"
    elif re.match(r"ADR-", rid):
        kind = "decision"
    check = re.search(r"\*\(?(?:AC|Acceptance|Check): *(.+?)\)?\*\s*$", text)
    note = [f"check: {check[1]}"] if check else []
    text = text[: check.start()].strip() if check else text.strip()
    return {
        "id": rid,
        "kind": kind,
        "text": text or rid,
        "line": n,
        "priority": "must",
        "note": note,
    }


def drafts(result):
    """{file name: draft spec}. Each source document that defines or retires something becomes one draft."""
    by_file = {}
    for item in result["items"]:
        by_file.setdefault(item["file"], []).append(item)
    for item in result["retired"]:
        by_file.setdefault(item["file"], [])
    out = {}
    for file, items in by_file.items():
        slug = re.sub(r"[^a-z0-9]+", "-", Path(file).stem.lower()).strip("-")
        while f"{slug}.md" in out:
            slug += "-2"
        gone = [r for r in result["retired"] if r["file"] == file]
        out[f"{slug}.md"] = _draft(slug, Path(file), items, gone)
    return out


def _draft(slug, source, items, gone):
    heading = re.search(r"^# +(.+)$", source.read_text(), re.M)
    size, _ = risk.size(len(items), 1, [])
    out = [
        f"---\nsdd: 1\nid: {slug}\ntitle: {heading[1].strip() if heading else slug}\nsize: {size}\n---\n",
        "## Why\n",
        f"Imported from {source.name}. The checker lists what is still missing.\n",
    ]
    for title, kind in (("Requirements", "requirement"), ("Must never", "never")):
        rows = [i for i in items if i["kind"] == kind]
        if rows:
            out.append(f"## {title}\n")
            for i in rows:
                out.append(f"- **{i['id']}** {i['text']}")
                if i["priority"] != "must":
                    out.append(f"  - priority: {i['priority']}")
                out += [f"  - note: {x}" for x in i["note"]]
            out.append("")
    decisions = [i for i in items if i["kind"] == "decision"]
    if decisions:
        out += [
            "## Decisions\n",
            *(
                f"- {i['id']}: {i['text']}" + "".join(f" {x}." for x in i["note"])
                for i in decisions
            ),
            "",
        ]
    if gone:
        out.append("## Retired\n")
        for r in gone:
            into = (
                f"replaced by {', '.join(r['replaced'])}"
                if r.get("replaced")
                else "dropped"
            )
            out.append(f"- **{r['id']}** {into}: {r['text']}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def write(result, root="."):
    """Write the drafts. An existing file is left alone and listed."""
    folder = Path(root) / "specs"
    folder.mkdir(exist_ok=True)
    written, kept = [], []
    for name, text in drafts(result).items():
        try:
            with open(folder / name, "x") as f:
                f.write(text)
            written.append(f"specs/{name}")
        except FileExistsError:
            kept.append(f"specs/{name}")
    return written, kept
