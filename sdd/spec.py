"""Parse a spec file into items and jobs. The format is described in docs/format.md."""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ID = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-[A-Z]*\d+(?:\.\d+)*"
ID_RE = re.compile(rf"(?<![A-Za-z0-9-]){ID}(?![A-Za-z0-9-])")
SIZES = ("small", "standard", "full")
SECTIONS = {
    "why": SIZES,
    "not doing": ("standard", "full"),
    "values": (),
    "requirements": SIZES,
    "must never": ("standard", "full"),
    "limits": ("full",),
    "design": ("standard", "full"),
    "decisions": ("full",),
    "undo": ("full",),
    "questions": (),
    "jobs": SIZES,
    "retired": (),
}
KINDS = {"requirements": "requirement", "must never": "never", "limits": "limit"}
META = {"sdd", "id", "title", "size", "prefix", "approvals"}
FIELDS = {"priority", "fails", "measure", "allow", "note"}
JOB_FIELDS = {"covers", "files", "needs", "run", "lines", "risk"}


@dataclass
class Item:
    id: str
    kind: str
    text: str
    line: int
    priority: str = "must"
    fails: list = field(default_factory=list)
    no_fail_reason: str = ""
    measure: str = ""
    allow: dict = field(default_factory=dict)
    note: str = ""

    @property
    def important(self):
        return self.priority == "must" and self.kind != "limit"

    def digest(self):
        """Changes when the meaning may have changed. A note does not count."""
        return digest(
            [
                self.id,
                self.kind,
                self.text,
                self.priority,
                self.fails,
                self.no_fail_reason,
                self.measure,
            ]
        )


@dataclass
class Job:
    key: str
    title: str
    line: int
    body: str = ""
    covers: list = field(default_factory=list)
    files: list = field(default_factory=list)
    needs: list = field(default_factory=list)
    run: list = field(default_factory=list)
    lines: int = 0
    risk: str = "normal"

    def digest(self):
        return digest(
            [
                self.key,
                self.title,
                self.body,
                self.covers,
                self.files,
                self.needs,
                self.run,
                self.risk,
            ]
        )


@dataclass
class Spec:
    path: str
    raw: bytes
    meta: dict = field(default_factory=dict)
    sections: dict = field(default_factory=dict)
    items: list = field(default_factory=list)
    jobs: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    values: dict = field(default_factory=dict)
    not_doing: list = field(default_factory=list)
    retired: dict = field(default_factory=dict)
    faults: list = field(default_factory=list)

    @property
    def id(self):
        return self.meta.get("id") or Path(self.path).stem

    @property
    def size(self):
        return self.meta.get("size", "small")

    @property
    def sha256(self):
        return hashlib.sha256(self.raw).hexdigest()

    def item(self, rid):
        return next((i for i in self.items if i.id == rid), None)

    def words(self):
        return len(
            re.findall(r"[A-Za-z0-9][\w'.-]*", self.raw.decode("utf-8", "replace"))
        )


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()[
        :16
    ]


def known(names, valid, what):
    """Refuse a name that is not in the spec. Leaving it out in silence would look like success."""
    unknown = [n for n in names or () if n not in valid]
    if unknown:
        raise ValueError(f"the spec has no {what} {', '.join(unknown)}")


def load(path):
    path = Path(path)
    return parse(path.read_bytes(), str(path))


def find(root="."):
    """Every spec under specs/, parsed."""
    return [load(p) for p in sorted((Path(root) / "specs").glob("*.md"))]


def parse(raw, path="spec.md"):
    raw = raw if isinstance(raw, bytes) else raw.encode()
    s = Spec(path, raw)
    lines = raw.decode("utf-8", "replace").splitlines()
    start = _front_matter(s, lines)
    name, fenced = None, False
    for n, line in enumerate(lines[start:], start + 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = None if fenced else re.match(r"## +(.+?) *$", line)
        if heading:
            name = heading[1].lower()
            if name not in SECTIONS:
                s.faults.append((n, f'"{heading[1]}" is not a section of this format'))
            elif name in s.sections:
                s.faults.append((n, f'the section "{heading[1]}" appears twice'))
            s.sections[name] = []
        elif name:
            s.sections[name].append((n, line))
    for name, kind in KINDS.items():
        _items(s, s.sections.get(name, []), kind)
    _jobs(s, s.sections.get("jobs", []))
    _lists(s)
    return s


def _front_matter(s, lines):
    if not lines or lines[0].strip() != "---":
        s.faults.append(
            (1, "the file must start with front matter between two --- lines")
        )
        return 0
    for n, line in enumerate(lines[1:], 2):
        if line.strip() == "---":
            break
        m = re.match(r"([a-z]+): *(.+?) *$", line)
        if not m or m[1] not in META:
            s.faults.append(
                (n, f"front matter does not allow this line: {line.strip()[:60]}")
            )
        else:
            s.meta[m[1]] = m[2].strip("\"'")
    else:
        s.faults.append((1, "the front matter has no closing ---"))
        return len(lines)
    for key in ("sdd", "id", "title", "size"):
        if key not in s.meta:
            s.faults.append((1, f"front matter needs {key}"))
    if s.meta.get("sdd", "1") != "1":
        s.faults.append((1, f"this tool reads format version 1, not {s.meta['sdd']}"))
    if s.size not in SIZES:
        s.faults.append((1, f"size must be one of {', '.join(SIZES)}"))
    if not s.meta.get("approvals", "1").isdigit() or s.meta.get("approvals") == "0":
        s.faults.append((1, "approvals must be a whole number of 1 or more"))
    return n


def _items(s, lines, kind):
    item = None
    for n, line in lines:
        head = re.match(rf"- \*\*({ID})\*\* +(.+)$", line)
        sub = re.match(r" {2,}- ([a-z]+): *(.*)$", line)
        if head:
            item = Item(head[1], kind, head[2].strip(), n)
            s.items.append(item)
        elif not line.strip():
            continue
        elif item and sub:
            _field(s, item, sub[1], sub[2].strip(), n)
        elif item and re.match(r" {2,}[^ -]", line):
            item.text += " " + line.strip()
        else:
            s.faults.append(
                (
                    n,
                    f'expected "- **ID** text" or an indented field: {line.strip()[:60]}',
                )
            )


def _field(s, item, name, value, n):
    if name not in FIELDS or not value:
        s.faults.append((n, f"{item.id} has an unknown or empty field: {name}"))
    elif name == "priority":
        item.priority = value
        if value not in ("must", "should", "could"):
            s.faults.append((n, f"{item.id} priority must be must, should or could"))
    elif name == "fails":
        reason = re.match(r"none: *(.+)", value)
        if reason:
            item.no_fail_reason = reason[1]
        else:
            item.fails = _split(value)
            for x in item.fails:
                if not re.fullmatch(ID, x):
                    s.faults.append(
                        (n, f'{item.id} fails must list IDs or say "none: reason"')
                    )
    elif name == "allow":
        rule = re.match(r"([a-z-]+): *(.+)", value)
        if rule:
            item.allow[rule[1]] = rule[2]
        else:
            s.faults.append((n, f'{item.id} allow must say "rule: reason"'))
    else:
        setattr(item, name, value)


def _split(value):
    return [x.strip().strip("`") for x in value.split(",") if x.strip()]


def _jobs(s, lines):
    job, body = None, []
    for n, line in lines:
        head = re.match(r"### +([a-z][a-z0-9-]{0,31}): +(.+?) *$", line)
        sub = re.match(r"- ([a-z]+): *(.*)$", line)
        if head:
            job, body = Job(head[1], head[2], n), []
            s.jobs.append(job)
        elif line.startswith("#"):
            s.faults.append((n, 'a job heading is "### short-key: Title"'))
        elif job and sub and sub[1] in JOB_FIELDS:
            _job_field(s, job, sub[1], sub[2].strip(), n)
        elif job:
            body.append(line)
            job.body = "\n".join(body).strip()
        elif line.strip():
            s.faults.append((n, "text before the first job heading"))


def _job_field(s, job, name, value, n):
    if name == "run":
        m = re.fullmatch(r"`(.+)`", value)
        if m:
            job.run.append(m[1])
        else:
            s.faults.append((n, f"{job.key}: put the command between backticks"))
    elif name == "lines":
        if value.isdigit():
            job.lines = int(value)
        else:
            s.faults.append((n, f"{job.key}: lines must be a number"))
    elif name == "risk":
        job.risk = value
        if value not in ("normal", "high"):
            s.faults.append((n, f"{job.key}: risk must be normal or high"))
    elif name == "needs" and value == "none":
        job.needs = []
    else:
        setattr(job, name, _split(value))


def _lists(s):
    for n, line in s.sections.get("questions", []):
        m = re.match(r"- \[([ xX])\] +(.+)$", line)
        if m:
            text, _, answer = m[2].partition(" Answer: ")
            s.questions.append((n, text, answer if m[1] != " " else ""))
        elif line.strip() and not line.startswith("  "):
            s.faults.append(
                (n, 'a question is "- [ ] text" or "- [x] text Answer: text"')
            )
    for n, line in s.sections.get("values", []):
        m = re.match(r"- ([^:]+): +(.+)$", line)
        if m:
            s.values[m[1].strip().lower()] = (n, m[2].strip())
        elif line.strip():
            s.faults.append((n, 'a value is "- name: number unit"'))
    s.not_doing = [
        (n, x[2:].strip())
        for n, x in s.sections.get("not doing", [])
        if x.startswith("- ")
    ]
    for n, line in s.sections.get("retired", []):
        m = re.match(rf"- \*\*({ID})\*\* (?:replaced by ([^:]+)|dropped): *(.+)$", line)
        if m:
            s.retired[m[1]] = (n, _split(m[2] or ""), m[3])
        elif line.strip():
            s.faults.append(
                (
                    n,
                    'a retired ID is "- **ID** dropped: reason" or "- **ID** replaced by ID: reason"',
                )
            )
