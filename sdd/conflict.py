"""Find statements that cannot all be true. Plain rules on words and numbers, no model."""

import re

from .words import content, quantities, similar, stem, unquoted

GROUPS = [
    (
        {"allow", "accept", "grant", "permit", "approv", "admit"},
        {"refus", "reject", "deny", "block", "forbid", "declin"},
    ),
    (
        {"keep", "retain", "preserv", "store", "sav", "archiv"},
        {"delet", "remov", "discard", "eras", "purg", "drop", "wip"},
    ),
    ({"show", "display", "reveal"}, {"hid", "conceal", "mask"}),
    ({"enabl", "activat"}, {"disabl", "deactivat"}),
    ({"open", "unlock"}, {"clos", "lock"}),
    (
        {"start", "begin", "resum", "continu"},
        {"stop", "halt", "paus", "end", "cancel", "abort"},
    ),
    ({"includ", "add"}, {"exclud", "omit", "leav"}),
    ({"ascend"}, {"descend"}),
    ({"newest", "latest"}, {"oldest", "earliest"}),
    ({"increas", "rais"}, {"decreas", "lower", "reduc"}),
    ({"overwrit", "replac"}, {"keep", "preserv"}),
    ({"public"}, {"privat"}),
    ({"encrypt"}, {"unencrypt", "plaintext"}),
]
KEEP, DROP = GROUPS[1]
QUALIFIER = re.compile(
    r"\b(without|unless|that|which|who|while|when|before|after|to|for|outside|except|until|if|than|from|in|into|on|at|with|by|as|during|under|over|more|within)\b"
)


class Statement:
    """One requirement split into its condition, system and response."""

    def __init__(self, item):
        self.item = item
        text = unquoted(item.text)
        left, _, right = text.partition(" shall ")
        m = re.match(r"(.*?),? *(?:then )?the [^,]*$", left, re.I | re.S)
        self.condition = (m[1] if m else left).strip()
        self.response = right.strip().rstrip(".")
        self.negative = bool(re.match(r"(not|never)\b", self.response))
        action = re.sub(r"^(not|never) +", "", self.response)
        self.verb = stem(action.split(" ")[0]) if action else ""
        self.when = content(self.condition)
        self.does = content(action)
        self.action = action
        self.failure = bool(re.match(r"if\b", self.condition, re.I))


def conflicts(items, values=(), not_doing=()):
    """Yield (item, other item or None, message)."""
    all_ = [Statement(i) for i in items]
    for s in all_:
        yield from _range_inside(s)
        yield from _value(s, values)
        yield from _scope(s, not_doing)
    for n, a in enumerate(all_):
        for b in all_[n + 1 :]:
            why = _pair(a, b)
            if why:
                yield b.item, a.item, f"{b.item.id} and {a.item.id} {why}"


def _pair(a, b):
    if (a.item.kind == "never") != (b.item.kind == "never"):
        rule, other = (a, b) if a.item.kind == "never" else (b, a)
        if _breaks(rule, other):
            return (
                "cannot both hold: one asks for what the other says must never happen"
            )
        return None
    if a.item.kind == "never":
        return None
    same_when = similar(a.when, b.when) >= 0.6
    return (
        _opposite(a, b, same_when)
        or _numbers(a, b, same_when)
        or _order(a, b)
        or _target(a, b)
    )


def _side(s):
    """(group number, side) for each word of the response that has an opposite."""
    out = set()
    for n, (yes, no) in enumerate(GROUPS):
        for side, words in enumerate((yes, no)):
            if s.does & words:
                out.add((n, side ^ s.negative))
    return out


def _opposite(a, b, same_when):
    words = set().union(*(x | y for x, y in GROUPS))
    left, right = a.does - words, b.does - words
    overlap = len(left & right) / min(len(left), len(right)) if left and right else 0
    always = not a.when or not b.when
    if same_when and a.negative != b.negative and similar(a.does, b.does) >= 0.6:
        return "give opposite responses to the same condition"
    clash = {(n, 1 - side) for n, side in _side(a)} & _side(b)
    if clash and same_when and overlap >= 0.5:
        return "give opposite responses to the same condition"
    if any(n == 1 for n, _ in clash) and always and overlap >= 0.5:
        return "disagree about whether to keep or remove the same thing"
    return None


def _numbers(a, b, same_when):
    if a.negative != b.negative or not same_when:
        return None
    qa, qb = quantities(unquoted(a.item.text)), quantities(unquoted(b.item.text))
    shared = {q[1] for q in qa} & {q[1] for q in qb}
    for dim in shared:
        na, nb = [q for q in qa if q[1] == dim], [q for q in qb if q[1] == dim]
        for x in na:
            for y in nb:
                low, high = (x, y) if x[2] == ">" else (y, x)
                if (
                    low[2] == ">"
                    and high[2] == "<"
                    and low[0] > high[0]
                    and _overlap(a.does, b.does) >= 0.5
                ):
                    return "set a range that no number can meet"
        if {q[0] for q in na}.isdisjoint(q[0] for q in nb) and {q[2] for q in na} & {
            q[2] for q in nb
        }:
            if similar(a.does, b.does) >= 0.6:
                return "give different numbers for the same thing"
    return None


def _overlap(a, b):
    return len(a & b) / min(len(a), len(b)) if a and b else 0


def _order(a, b):
    def steps(s):
        m = re.search(r"(.+?) (before|after) (.+)", s.action)
        if not m:
            return None
        first, last = content(m[1]), content(m[3])
        return (first, last) if m[2] == "before" else (last, first)

    x, y = steps(a), steps(b)
    if x and y and _overlap(x[0], y[1]) >= 0.6 and _overlap(x[1], y[0]) >= 0.6:
        return "put the same two steps in opposite orders"
    return None


def _target(a, b):
    """The same action on the same thing, sent to two different places."""
    if a.negative or b.negative or similar(a.when, b.when) < 0.8:
        return None

    def parts(s):
        m = re.match(r"(\w+) (.+?) (to|in|into|on|at|by) (.+)", s.action)
        return m and (
            stem(m[1]),
            content(m[2]),
            content(re.split(r"\b(?:within|with|and|for)\b", m[4])[0]),
        )

    x, y = parts(a), parts(b)
    if x and y and x[:2] == y[:2] and x[1] and x[2] and y[2] and not x[2] & y[2]:
        return "send the same thing to two different places"
    return None


def _breaks(rule, other):
    if other.negative or not rule.verb:
        return False
    m = QUALIFIER.search(rule.action)
    core = rule.action[: m.start()] if m else rule.action
    extra = content(rule.action[m.end() :]) if m else set()
    words = {stem(core.split(" ")[0])} if core.strip() else set()
    group = next((g for pair in GROUPS for g in pair if words & g), words)
    things = content(core) - words
    if not (other.does & (group | words)) or not things:
        return False
    said = other.does | other.when
    return _overlap(things, other.does) >= 0.99 and (
        not extra or len(extra & said) / len(extra) >= 0.6
    )


def _range_inside(s):
    m = re.search(r"between (\d[\d,.]*) and (\d[\d,.]*)", s.item.text)
    if m and float(m[1].replace(",", "").rstrip(".")) > float(
        m[2].replace(",", "").rstrip(".")
    ):
        yield s.item, None, f"{s.item.id} has a range that no number can meet"


def _value(s, values):
    """A named value that appears here with another number."""
    text = unquoted(s.item.text)
    for name, (_, stated) in dict(values).items():
        want = quantities(stated)
        if not want or not re.search(rf"\b{re.escape(name)}\b", text, re.I):
            continue
        near = quantities(
            re.split(rf"\b{re.escape(name)}\b", text, maxsplit=1, flags=re.I)[1][:40]
        )
        for value, dim, _ in near[:1]:
            if dim == want[0][1] and value != want[0][0]:
                yield (
                    s.item,
                    None,
                    f'{s.item.id} gives another number for "{name}" than Values does ({stated})',
                )


def _scope(s, not_doing):
    if s.negative or s.item.kind != "requirement":
        return
    said = s.does | s.when
    for _, line in not_doing:
        ruled_out = content(unquoted(line))
        hit = ruled_out & said
        if len(hit) >= 2 and len(hit) / len(ruled_out) >= 0.67:
            yield (
                s.item,
                None,
                f'{s.item.id} asks for something under Not doing: "{line[:60]}"',
            )
