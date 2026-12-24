"""Word lists for the checker, and the small amount of language work it needs."""

import re

# Words with no fixed meaning. Two builders would read them differently.
VAGUE = """
adequate adequately appropriate appropriately as-appropriate acceptable better best bad clean cleanly
convenient convenient conveniently correctly easily easy efficient efficiently elegant enough excessive excessively
fast faster flexible flexibly frequent frequently friendly generally good graceful gracefully ideally instantly
intuitive intuitively lightweight meaningful minimal modern nice nicely normally occasionally often
optimal optimally periodically polished popular powerful promptly proper properly quick quickly
rapid rapidly rarely reasonable reasonably regularly relevant reliable reliably responsive robust robustly
seamless seamlessly secure securely sensible sensibly significant significantly simple simply slow slowly smart smooth smoothly
regular similar soon sometimes stable sufficient sufficiently suitable suitably timely typically unusual user-friendly usable usually useful
various well-known several approximately roughly nearly almost
nearby important senior experienced suspicious urgent typical abnormal busy peak
""".split()
VAGUE_PHRASES = [
    "and so on",
    "and/or",
    "as needed",
    "as necessary",
    "as required",
    "as soon as possible",
    "as far as possible",
    "if necessary",
    "if needed",
    "if possible",
    "when needed",
    "when necessary",
    "when possible",
    "where possible",
    "where appropriate",
    "a number of",
    "a while",
    "a lot of",
    "a few",
    "real time",
    "real-time",
    "too many",
    "too much",
    "too long",
    "too often",
    "too large",
    "too small",
    "etc",
    "or similar",
    "and similar",
    "or something",
    "or so",
    "in most cases",
    "in general",
    "at times",
    "from time to time",
    "state of the art",
    "best practice",
    "best practices",
    "high quality",
    "it is late",
    "it is early",
    "high-quality",
    "not limited to",
]
# Size words are fine next to a number ("large files, over 10 MB") and vague without one.
SIZE_WORDS = (
    "large small long short old heavy big recent recently many few huge tiny".split()
)
HEDGES = "should may might could can will".split()

UNDECIDED = re.compile(
    r"\b(TBD|TBC|TBA|TODO|FIXME|XXX|NEEDS CLARIFICATION)\b|\?\?+|\bto be (?:decided|determined|confirmed|agreed|defined|chosen)\b"
    r"|\b(?:not yet|still|yet) (?:to be )?(?:decided|undecided|open|agreed|deciding|chosen)\b|\bundecided\b"
    r"|\b(?:maybe|perhaps|probably|possibly|presumably)\b|\b(?:need|have) to (?:decide|check|confirm|agree|ask)\b"
    r"|\bdepending on (?:what|who|how) .*\b(?:say|says|decide|decides|prefer|prefers|want|wants|agree|agrees)\b"
    r"|\bwhichever (?:we|the team|is)\b|\bonce (?:we|the team|someone) (?:decide|agree|choose|pick)",
    re.I,
)
# A response that starts with one of these has nothing a test could look at.
UNOBSERVABLE = """
support handle manage consider understand know try attempt aim strive care respect optimize optimise improve enhance
facilitate help enable leverage address accommodate process cope deal anticipate appreciate encourage promote feel strive
""".split()
UNOBSERVABLE_PHRASES = re.compile(
    r"^(?:be (?:able to|aware|designed|capable|easy|mindful|maintainable|scalable|usable|extensible|flexible|secure"
    r"|reliable|robust|testable|efficient|compatible|ready|optimi[sz]ed|intuitive|well|as)\b|take .* into (?:account|consideration)|make sure\b|(?:give|inspire|bring) .*\b(?:confidence|trust|joy|peace of mind)\b"
    r"|be (?:built|made|written|designed|planned) (?:with|for|to)\b"
    r"|work (?:well|correctly|properly|as)\b|do (?:the right|what)|behave (?:well|correctly|properly|as)|look\b|perform well)",
    re.I,
)

# Actions that leave the program or move something can always fail.
LEAVES = """
send write save store upload download fetch copy publish post email call request print charge pay install sync import
export move drive fly land push pull transfer deliver connect
""".split()
NETWORK_WORDS = {
    "network",
    "internet",
    "server",
    "gateway",
    "wifi",
    "bluetooth",
    "radio",
}

STOP = set(
    """a an the and or of to in on at by for from with as is are was were be been being it its that this those these their
    there then than so such any each every all when while if where shall will must not never no only own same one per into
    onto up out off over under again also both either has have had do does did which who whom whose what how they them he
    she his her we you your our i about after before until unless without within between during more most less least""".split()
)
NUMBER_WORDS = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
}
UNITS = {}
for _dim, _table in {
    "time": {
        "millisecond": 0.001,
        "ms": 0.001,
        "second": 1,
        "sec": 1,
        "s": 1,
        "minute": 60,
        "min": 60,
        "hour": 3600,
        "h": 3600,
        "day": 86400,
        "week": 604800,
        "month": 2592000,
        "year": 31536000,
    },
    "size": {
        "byte": 1,
        "kb": 1e3,
        "kilobyte": 1e3,
        "mb": 1e6,
        "megabyte": 1e6,
        "gb": 1e9,
        "gigabyte": 1e9,
        "tb": 1e12,
    },
    "share": {"percent": 1, "%": 1},
}.items():
    for _unit, _factor in _table.items():
        UNITS[_unit] = (_dim, _factor)


def unquoted(text):
    """The text without quoted passages and code, which are data and not the writer's claims."""
    return re.sub(
        r'"[^"]*"|“[^”]*”|`[^`]*`|(?<![A-Za-z0-9])\'[^\']+\'(?![A-Za-z0-9])', " ", text
    )


def verbs(action):
    """The verbs of a response: its first word, and each word after "and", "then" or a comma."""
    return re.findall(
        r"(?:^|\band |\bthen |, )(?!and\b|then\b)([a-z]+)", action.lower().strip()
    )


def stem(word):
    w = word.lower().strip("'")
    for end, new in (
        ("ies", "y"),
        ("sses", "ss"),
        ("ing", ""),
        ("ied", "y"),
        ("ed", ""),
        ("es", ""),
        ("s", ""),
    ):
        if w.endswith(end) and len(w) - len(end) >= 3 and not w.endswith("ss"):
            w = w[: -len(end)] + new
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls":
        w = w[:-1]
    return w.rstrip("e") if len(w) > 3 else w


def content(text):
    """The stems that carry meaning, without numbers."""
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    return {
        stem(w)
        for w in words
        if w.lower() not in STOP and w.lower() not in NUMBER_WORDS
    }


def similar(a, b):
    """Shared share of the smaller set, and of both. 1.0 means the same words."""
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b) if a and b else 0.0


def quantities(text):
    """(value in base units, dimension, comparison) for each number in the text."""
    out = []
    words = "|".join(NUMBER_WORDS)
    for m in re.finditer(
        rf"(?<![\w.-])(\d[\d,]*(?:\.\d+)?|{words})(?:[ -]?(%|[A-Za-z]+))?", text, re.I
    ):
        raw = m[1].lower().replace(",", "")
        value = float(NUMBER_WORDS.get(raw, raw))
        unit = (m[2] or "").lower()
        dim, factor = (
            UNITS.get(unit)
            or UNITS.get(unit.rstrip("s"))
            or (stem(unit) if unit and unit not in STOP else "", 1)
        )
        lead = text[max(0, m.start() - 24) : m.start()].lower()
        sign = "="
        if re.search(
            r"\b(at least|no fewer than|no less than|minimum of|more than|over|longer than|above|(?:warm|hott|high|great|larg|bigg|old|lat)er than) *$",
            lead,
        ):
            sign = ">"
        elif re.search(
            r"\b(at most|no more than|up to|maximum of|fewer than|less than|under|within|below|(?:cold|cool|low|small|short|young|earli)er than) *$",
            lead,
        ):
            sign = "<"
        if re.match(r" or (more|longer|above)", text[m.end() :]):
            sign = ">"
        elif re.match(r" or (fewer|less|below|under)", text[m.end() :]):
            sign = "<"
        out.append((value * factor, dim, sign))
    return out
