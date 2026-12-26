"""Find statements that cannot all be true. Plain rules on words and numbers, no model."""

import re

from .words import content, quantities, similar, stem, unquoted, verbs

GROUPS = [
    (
        {"allow", "accept", "grant", "permit", "approv", "admit", "stor", "sav"},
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
ACCEPT, REFUSE = GROUPS[0]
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
        self.verbs = {stem(v) for v in verbs(action)}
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
    # sdd: SDD-6
    same_when = _meet(a, b)
    return (
        _refuse_all(a, b)
        or _opposite(a, b, same_when)
        or _numbers(a, b, same_when)
        or _order(a, b)
        or _target(a, b)
    )


def _span(s):
    """{dimension: (low, high)} for the numbers in a condition."""
    out = {}
    text = unquoted(s.condition)
    m = re.search(r"between (\S+) and (\S+)", text)
    found = quantities(text)
    if m and len(found) == 2:
        return {found[1][1]: (min(q[0] for q in found), max(q[0] for q in found))}
    for value, dim, sign in found:
        low, high = out.get(dim, (float("-inf"), float("inf")))
        out[dim] = (
            max(low, value) if sign != "<" else low,
            min(high, value) if sign != ">" else high,
        )
    return out


def _meet(a, b):
    """True when both conditions can hold at the same time and are about the same thing."""
    quoted = [
        set(re.findall(r"[\"']([^\"']+)[\"']", s.item.text.partition(" shall ")[0]))
        for s in (a, b)
    ]
    if all(quoted) and quoted[0].isdisjoint(quoted[1]):
        return False
    for x, y in ((a, b), (b, a)):
        for word in re.findall(r"\b(?:without|no) (?:an? )?(\w+)", x.condition.lower()):
            if re.search(rf"\bwith (?:an? )?{word}\b", y.condition.lower()):
                return False
    left, right = _span(a), _span(b)
    shared = left.keys() & right.keys()
    if any(left[d][0] > right[d][1] or right[d][0] > left[d][1] for d in shared):
        return False
    if shared and _overlap(a.when, b.when) >= 0.5:
        return True
    close = min(len(a.when), len(b.when)) >= 3 and _overlap(a.when, b.when) >= 0.75
    return close or similar(a.when, b.when) >= 0.6


def _refuse_all(a, b):
    """Two refusals whose ranges leave no number that would be accepted."""
    if not (a.does & REFUSE and b.does & REFUSE) or _overlap(a.when, b.when) < 0.6:
        return None
    left, right = _span(a), _span(b)
    for d in left.keys() & right.keys():
        for x, y in ((left[d], right[d]), (right[d], left[d])):
            if x[0] == float("-inf") and y[1] == float("inf") and y[0] < x[1]:
                return "set a range that no number can meet"
    return None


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
    # With only "it" or "them" as the object, the condition names the thing.
    overlap = _overlap(left, right) if left and right else 1
    always = not a.when or not b.when
    if same_when and a.negative != b.negative and similar(a.does, b.does) >= 0.6:
        return "give opposite responses to the same condition"
    clash = {(n, 1 - side) for n, side in _side(a)} & _side(b)
    if clash and same_when and overlap >= 0.5:
        return "give opposite responses to the same condition"
    for x, y in ((a, b), (b, a)):
        for verb, noun in re.findall(r"\b(\w+) no (\w+)", x.action.lower()):
            if same_when and {stem(verb), stem(noun)} <= y.does and not y.negative:
                return "give opposite responses to the same condition"
        everything = re.search(r"\b(everything|all)\b", x.action) and x.does & DROP
        kept = y.does & KEEP and any(q[1] == "time" for q in quantities(y.action))
        if everything and kept and not y.when and not x.negative and not y.negative:
            return "disagree about whether to keep or remove the same thing"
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
        m = re.search(r"(.+?) (before|after|and then) (.+)", s.action)
        if not m:
            return None
        if m[2] == "and then":
            return content(m[1]), content(m[3])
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
    if (
        x
        and y
        and x[:2] == y[:2]
        and x[1]
        and x[2]
        and y[2]
        and similar(x[2], y[2]) < 0.5
    ):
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
    if not (other.verbs & (group | words)) or not things:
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
