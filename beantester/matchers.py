"""Reusable filter expressions for user-entered match fields.

One mini-language powers every "which packets / which processes" field in the
tool (target process, destination IP, destination port) and is meant to be the
single source of truth for any filter field added later.

Grammar - a field is a comma-separated list of terms::

    field      := term ("," term)*
    term       := ["!"] atom
    atom       := regex | comparison | range | cidr | wildcard | literal
    regex      := "re:" <python regular expression>
    comparison := (">=" | "<=" | ">" | "<") <numeric value>
    range      := <value> "-" <value>          (inclusive on BOTH ends)
    cidr       := <ip> "/" <prefix length>     (IP fields only)
    wildcard   := literal containing "*" or "?" (shell-style glob)
    literal    := a plain value

Evaluation - positives are OR-ed, negatives ("!") subtract::

    match(v) = (no positives or any(positive)) and not any(negative)

An empty field matches everything; a field with only negatives means
"everything except those". A term that cannot be evaluated for a given value
(no port on an ICMP packet, an IPv6 rule against an IPv4 address) simply does
not match - it never raises, because ``matches()`` runs in the packet hot path.

A comma inside a regular expression must be escaped (``\\,``); the escape is
removed before the pattern is compiled.

Kinds
-----
``KIND_INT``      numbers (ports): ``matches(value)``
``KIND_IP``       IPv4/IPv6 addresses: ``matches(ip_text)``
``KIND_PROCESS``  processes: ``matches(pid, name)``; numeric atoms (literal,
                  range, comparison) test the PID, text atoms (literal,
                  wildcard, regex) test the process name (substring,
                  case-insensitive - the historical behaviour). Comparison
                  operators are rejected on non-numeric operands.

Parsing raises a translated ``ValueError`` (``errors.bad_filter_*`` keys) so
the GUI can show it and the CLI can turn it into a clean error message.
"""
import fnmatch
import functools
import ipaddress
import re
import time
import warnings
from typing import NamedTuple

from .i18n import field_name, translate

KIND_INT = "int"
KIND_IP = "ip"
KIND_PROCESS = "process"

REGEX_PREFIX = "re:"
OPERATORS = (">=", "<=", ">", "<")       # two-character operators come first
PORT_BOUNDS = (0, 65535)                 # usable as the ``bounds`` of a port field
# ...and of a payload-size field: the bytes of transport data one IP packet can
# carry. The same numbers by coincidence (both are 16-bit), which is why it has a
# name of its own: a jumbogram would move this one and leave the ports alone.
PAYLOAD_BOUNDS = (0, 65535)


# -- errors ------------------------------------------------------------------ #
def _err(key, field, term, **fmt):
    """Build a translated ValueError for a bad term (``field`` is an i18n key).

    ``field_name``, not ``translate``: the label ends with a colon for the form,
    and this pastes it into a sentence.
    """
    return ValueError(translate(key, None, field=field_name(field), term=term, **fmt))


# -- value contexts (normalised once per matches() call, not per term) -------- #
class _IpValue:
    """An address normalised for comparison: canonical text, integer, family."""
    __slots__ = ("text", "num", "version")

    def __init__(self, addr):
        self.text = str(addr)
        self.num = int(addr)
        self.version = addr.version


class _ProcValue:
    """A process normalised for comparison: PID and lower-cased name."""
    __slots__ = ("pid", "name")

    def __init__(self, pid, name):
        try:
            self.pid = None if pid is None else int(pid)
        except (TypeError, ValueError):
            self.pid = None
        self.name = str(name or "").lower()


def _as_int(value):
    """Lenient int, or ``None`` when the value is not a whole number."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_ip(value):
    """``_IpValue`` for a valid address, else ``None``."""
    if value is None:
        return None
    if isinstance(value, _IpValue):
        return value
    try:
        return _IpValue(ipaddress.ip_address(str(value).strip()))
    except (ValueError, TypeError):
        return None


# -- terms -------------------------------------------------------------------- #
class _Term:
    """A single parsed term: its predicate, its SHAPE, and the text it came from.

    ``shape`` is what the parser concluded, kept instead of thrown away: a small
    immutable descriptor like ``("eq", 443)`` or ``("ip_range", 4, lo, hi)``, and
    ``None`` for the forms that have no closed description (glob, ``re:``, a
    process name). It exists so a second consumer - compiling the expression down
    into the DRIVER's own filter language, see :func:`windivert_fragment` - can
    read what was parsed instead of parsing the text a second time. A second
    parser of this mini-language is exactly what convention 10 forbids, and the
    reason is drift: two readers of the same syntax stay in step only until one
    of them is edited.

    The hot path never touches this. ``matches()`` still calls the closure.
    """
    __slots__ = ("text", "negated", "_predicate", "shape")

    def __init__(self, text, negated, predicate, shape=None):
        self.text = text
        self.negated = negated
        self._predicate = predicate
        self.shape = shape

    def matches(self, ctx):
        # The predicate runs for every captured packet; a surprise here must
        # never take down the capture thread, so failures mean "no match".
        try:
            return bool(self._predicate(ctx))
        except Exception:
            return False

    def __repr__(self):                                   # pragma: no cover
        return f"<_Term {self.text!r}>"


# -- matchers ----------------------------------------------------------------- #
class Explanation(NamedTuple):
    """What ``Matcher.explain`` found: the verdict and the terms behind it."""
    matched: bool
    selected_by: tuple      # positive terms the value satisfies, as written
    excluded_by: tuple      # "!" terms the value satisfies, as written


class Matcher:
    """A compiled field expression. Compile once, call ``matches()`` per packet."""
    # Annotated because subclasses fill both in, and an unannotated `None`
    # (or `()`) is read as "this attribute is always None" - which makes
    # every subclass an error rather than the point of the base class.
    kind: str | None = None

    def __init__(self, raw, terms):
        self.raw = str(raw or "").strip()
        self.terms = list(terms)
        self._positives = [t for t in self.terms if not t.negated]
        self._negatives = [t for t in self.terms if t.negated]

    @property
    def is_empty(self):
        """True for an empty field - "match everything"."""
        return not self.terms

    @property
    def selects_nothing_in_particular(self):
        """True when the expression names no thing to hit - only things to spare.

        ``!chrome.exe`` is not empty, so every "is a target set?" check written as
        a truth test reads it as narrow. It is the opposite: ``matches()`` skips
        the positive branch entirely, so the expression covers everything except
        the exclusions. Callers that care about BLAST RADIUS (see
        ``settings.unbounded_impairment``) must treat it as unscoped.
        """
        return not self._positives

    # Values a term is tried against to answer "does this name anything in
    # particular?". Deliberately unlike one another, so an expression that
    # matches all of them is one that would match nearly anything.
    #
    # GROUPS, not one flat list, because of address families: a rule can cover
    # the whole of IPv4 and none of IPv6, and that still bounds nothing worth
    # having. Covering any ONE group completely is enough. Processes use the same
    # to hold the names that really own sockets beside the unlikely ones; kinds
    # with no such split declare a single group.
    BLAST_PROBES: tuple[tuple[tuple, ...], ...] = ()

    @property
    def covers_everything(self):
        """True when the positive terms hit every probe - i.e. they bound nothing.

        ``selects_nothing_in_particular`` catches an expression with no positive
        term at all. This catches the other half, which reads as narrow to every
        truth test and is not: ``*`` and ``re:.*`` are positive terms that select
        the whole machine. MEASURED before this existed: ``--target *`` set
        ``targeting_is_set`` to True and silenced the start-time warning, while
        ``--loss 100`` on its own warned - so the expression that bounds nothing
        was treated as safer than no expression at all.

        A heuristic, and named as one. It answers by ASKING the compiled terms
        rather than by inspecting their text, because "matches everything" is not
        a syntactic property: ``>0`` on pids and ``0-999999`` cover every process
        without a wildcard in sight, and ``exe`` - a plain substring - covers
        nearly every process on Windows.

        "Everything" means what the user would notice, not every value there is:
        a group of probes may stand for the values that really occur, and
        covering that group is enough. ``*.exe`` misses ``System`` and still
        impairs the whole machine (see ``ProcessMatcher.BLAST_PROBES``).

        What it cannot see, written down rather than left to be discovered:

        * an expression matching every probe by coincidence. The probes are few,
          so this is possible - and it is the SAFE direction: the caller only
          raises an advisory warning, so a false positive costs one line of text
          and a false negative costs the user's network.
        """
        if not self._positives:
            return False
        for group in self.BLAST_PROBES:
            if group and all(
                    any(t.matches(self._context(*probe)) for t in self._positives)
                    for probe in group):
                return True
        return False

    @property
    def bounds_nothing(self):
        """True when this expression does not narrow the blast radius at all.

        The two halves belong together and are exposed as one property on
        purpose: a caller reaching for either alone gets half a guard, and half a
        guard on this question is what let ``--target *`` through.
        """
        return self.selects_nothing_in_particular or self.covers_everything

    def __bool__(self):
        """A matcher is falsy when empty, so callers can write ``if matcher:``."""
        return not self.is_empty

    def _context(self, *value):
        raise NotImplementedError

    def matches(self, *value):
        if not self.terms:
            return True
        ctx = self._context(*value)
        if self._positives and not any(t.matches(ctx) for t in self._positives):
            return False
        return not any(t.matches(ctx) for t in self._negatives)

    def excluded(self, *value):
        """True when a value is knocked out by an explicit ``!`` term.

        ``matches()`` alone cannot answer "was this *rejected*, or did it merely
        fail to be selected?" - and process targeting needs the difference: a
        socket may be pulled in by its parent process (see ``targeting.py``), but
        never one the user excluded by hand (``chrome, !chromedriver``).
        """
        if not self._negatives:
            return False
        ctx = self._context(*value)
        return any(t.matches(ctx) for t in self._negatives)

    def explain(self, *value):
        """The verdict ``matches()`` gives, together with the terms that decided it.

        For a person asking "why does ``!10.0.0.0/8`` not do what I think?", the
        answer is a TERM, not a boolean - so this names the positive terms that
        selected the value and the ``!`` terms that knocked it out. It runs every
        term instead of stopping at the first that decides, which is exactly why it
        is not what the packet path calls: ``matches()`` stays as it is.

        The verdict is computed from the same two lists by the same rule as
        ``matches()``, and ``tests/test_matchers_properties.py`` holds the two to
        agreement on the same unconstrained inputs the totality test uses - a
        second evaluator of this language is what convention 10 forbids, so it may
        only ever be the first one, written out.
        """
        ctx = self._context(*value)
        selected = tuple(t.text for t in self._positives if t.matches(ctx))
        excluded = tuple(t.text for t in self._negatives if t.matches(ctx))
        matched = (not self._positives or bool(selected)) and not excluded
        return Explanation(matched, selected, excluded)

    def describe(self):
        """Canonical text of the expression - and it PARSES BACK to this matcher.

        The comma escape has to be put back. ``split_terms`` turns ``\\,`` into a
        literal comma inside the term, so a term that contains one (only possible
        in a ``re:`` pattern) would otherwise be emitted as a bare comma - i.e. as
        a TERM SEPARATOR, silently splitting one regex into two nonsense terms.
        Found by a property test (``test_describe_reparses_to_the_same_matcher``).
        """
        return ", ".join(t.text.replace(",", "\\,") for t in self.terms)

    def __str__(self):
        return self.raw

    def __repr__(self):                                   # pragma: no cover
        return f"<{type(self).__name__} {self.raw!r}>"


class _ValueMatcher(Matcher):
    """A matcher over ONE value - a port, an address - that remembers its verdicts.

    ``matches()`` is a pure function of the value: the terms are fixed when the
    matcher is built, and every Apply builds a new one. So the packet path asks the
    terms once per DISTINCT value instead of once per packet (performance review
    2026-09-26, W-A2). MEASURED 2026-10-02 (CPython 3.14.7, paired in one process, 64
    rotating addresses, every decision identical): ``decide()`` with a destination IP
    and port 8.98 -> 3.05 us for IPv4 and 17.7 -> 2.97 us for IPv6, with a block 7.34
    / 16.0 -> ~2.6 us. A remembered verdict costs ~80 ns against ~3.7 us parsed.

    Bounded, and cleared WHOLE when full: at most ``VERDICTS_MAX`` entries (~0.4 MB of
    address strings), so a port scan or a flood of random sources - every value new -
    costs what it did before (measured equal within the noise) plus one clear of
    22-58 us per 4096 new values. A larger memory was SLOWER: 65 536 entries added
    ~0.7 us a miss (memory locality). A plain dict on purpose: ``lru_cache`` on a
    method holds the instance (ruff B019), and a matcher replaced at every Apply would
    then wait for a full collection to be freed - the pause chunk R-1 removed.

    Only values of type exactly ``str`` or ``int`` are remembered. A dict takes
    ``True``, ``1`` and ``1.0`` for one key while this language does not -
    ``_as_int(True)`` is "no value", so ``!1`` passes ``True`` and refuses ``1``.
    Anything else, ``None`` for a portless packet included, takes the long way as it
    always did. ``explain()`` and ``excluded()`` never read the memory.

    No lock, and none needed: the verdict is a pure function, so two threads can only
    ever compute the same answer, and a dict's get, set and clear are each atomic (per
    object in a free-threaded build too). The core's matchers are read by the capture
    thread alone; the connection table compiles its own.
    """
    VERDICTS_MAX = 4096

    def __init__(self, raw, terms):
        super().__init__(raw, terms)
        self._verdicts = {}

    def matches(self, value):
        cls = value.__class__
        if cls is not str and cls is not int:
            return Matcher.matches(self, value)
        verdicts = self._verdicts
        verdict = verdicts.get(value)
        if verdict is None:
            verdict = Matcher.matches(self, value)
            if len(verdicts) >= self.VERDICTS_MAX:
                verdicts.clear()
            verdicts[value] = verdict
        return verdict


class IntMatcher(_ValueMatcher):
    """Numbers - ports today, any numeric field tomorrow."""
    kind = KIND_INT
    BLAST_PROBES = (((1,), (443,), (49152,), (65535,)),)

    @staticmethod
    def _context(value):
        return _as_int(value)


class IpMatcher(_ValueMatcher):
    """IPv4/IPv6 addresses. Rules only ever match their own address family."""
    kind = KIND_IP
    # Both families on purpose: a rule that covers one of them entirely is not
    # flagged, which is stated in Matcher.covers_everything rather than hidden.
    BLAST_PROBES = ((("127.0.0.1",), ("8.8.8.8",), ("192.168.1.1",)),
                    (("::1",), ("2001:db8::1",), ("fe80::1",)))

    @staticmethod
    def _context(value):
        return _as_ip(value)


class ProcessMatcher(Matcher):
    """Processes, matched on ``(pid, name)``."""
    kind = KIND_PROCESS
    # Unlike each other in both halves a term can look at: the pid and the name.
    # The second group is what a machine's sockets are really owned by. Every
    # owner but ``System`` is an ``.exe`` - MEASURED on a real table (external
    # review P3-17): ``*.exe`` matched 33 of 34 owners and 186 of 190 ports, and
    # passed as narrow because the first group holds ``System`` and ``a``. The
    # three names share nothing but ".exe", so ``chrome``, ``s*`` or ``*host*``
    # still narrow.
    BLAST_PROBES = (((4, "System"), (1234, "chrome.exe"),
                     (2, "svchost.exe"), (65000, "a")),
                    ((1234, "chrome.exe"), (2, "svchost.exe"), (65000, "a.exe")))

    @staticmethod
    def _context(pid, name=""):
        return _ProcValue(pid, name)

    @property
    def literal_pids(self):
        """The pids written as a bare number, ``!`` or not: ``1234``, ``!1234``.

        Each one names a PROCESS - the one the user saw under that number - while a
        range or a comparison (``1000-2000``, ``>1000``) is a statement about
        numbers. Windows hands a freed number to a new process within seconds, so
        targeting needs the difference (``ProcessTargeting._as_named``).

        Read from each term's text by the parser's own rule rather than a second
        one: a body of digits alone is the literal branch of ``_parse_int_atom``,
        and nothing ahead of it in ``_parse_process_term`` can claim such a body
        (no ``re:`` prefix, no operator).
        """
        bodies = (_split_negation(term.text)[1] for term in self.terms)
        return frozenset(int(body) for body in bodies if body.isdigit())


_MATCHER_CLASSES = {KIND_INT: IntMatcher, KIND_IP: IpMatcher,
                    KIND_PROCESS: ProcessMatcher}


# -- splitting ----------------------------------------------------------------- #
def split_terms(text):
    """Split a field on commas, honouring the ``\\,`` escape (for regexes).

    ``\\,`` becomes a literal comma inside the term; every other backslash is
    kept as-is so regular expressions such as ``re:^\\d+$`` survive intact.
    """
    parts, buf, escaped = [], [], False
    for ch in str(text or ""):
        if escaped:
            if ch != ",":
                buf.append("\\")
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append("\\")
    parts.append("".join(buf))
    terms = []
    for part in parts:
        term = _without_a_dangling_escape(part.strip())
        if term:
            terms.append(term)
    return terms


def _without_a_dangling_escape(term):
    """``term`` with a trailing backslash that cannot survive being described.

    🔴 The round trip this protects: ``Matcher.describe`` joins terms with ``", "``,
    so a term ENDING in a backslash escapes that separator on the way back in, and
    two terms silently become one. Measured 2026-08-19 with the exact filter this
    tool meets most often::

        C:\\ ,chrome.exe   ->  ['C:\\', 'chrome.exe']      two terms
        describe           ->  'C:\\, chrome.exe'
        parsed again       ->  ['C:, chrome.exe']          ONE term

    A filter that reads as two names and behaves as one is the class of lie
    convention 5 exists to stop, and it reaches the user through the display of the
    filter, the log line and the repro report.

    **Only an ODD count is dangerous**, which is why this drops one rather than
    stripping the tail: an even run escapes itself and already round-trips, so
    ``a\\\\`` is left exactly as it is. The dropped character carries no meaning in
    any kind this language has - a ``re:`` pattern ending in a backslash is not a
    valid regex at all (*bad escape (end of pattern)*), and no address, port or
    process name ends in one - so this repairs a term rather than truncating it.

    Found by ``test_describe_reparses_to_the_same_matcher``, the same property test
    that found the comma-escape half of this in ``describe``.
    """
    trailing = len(term) - len(term.rstrip("\\"))
    return term[:-1] if trailing % 2 else term


def add_term(text, term):
    """Return ``text`` with ``term`` appended, or unchanged if it is already there.

    The Connections context menu builds expressions one row at a time: block this
    address, then that one, then leave this process alone. Appending is the only
    behaviour that makes sense there - replacing would silently drop the two
    addresses the user blocked a moment ago.

    It lives HERE rather than in the GUI because splitting on commas is a question
    about the FILTER SYNTAX, and this module owns that (convention 10). Naive
    string concatenation gets three things wrong that ``split_terms`` already
    knows: an escaped ``\\,`` inside a regex is not a separator, terms carry
    surrounding whitespace that must not become part of the value, and a trailing
    comma from an earlier edit would produce an empty term.

    Duplicates are dropped rather than repeated. ``80,80`` means the same as
    ``80``, so the only thing a repeat changes is that the field looks broken.

    🔴 **The comma escape has to be put back on the way out**, exactly as in
    ``Matcher.describe``. ``split_terms`` turns ``\\,`` into a literal comma inside
    the term, so re-joining without escaping emits it as a SEPARATOR and silently
    splits one regex into two nonsense terms. This function reintroduced that bug
    when it was first written, on the same day its twin was cited as a solved one -
    which is why the round trip is now a test, not a promise.
    """
    term = str(term or "").strip()
    if not term:
        return str(text or "")
    existing = split_terms(text)
    terms = existing if term in existing else existing + [term]
    return ",".join(t.replace(",", "\\,") for t in terms)


# A name that means itself here: a letter first, so it is no number, range, comparison or
# "!", and nothing after it that splits, matches or escapes. (``re:`` has its colon.)
_PLAIN_NAME = re.compile(r"[^\W\d][\w.-]*")


def name_term(name, others=(), spaces=True):
    """The term that means the process ``name`` and none of the ``others`` (small letters):
    the name itself, or an exact match - when it is also a part of another name
    (``host.exe`` in ``svchost.exe``), or would be read as something else (``1234`` is a
    PID, ``render,worker`` two names). ``spaces``: whether a space may stand in a term.

    A term, not yet a field's text: ``add_term`` escapes the comma."""
    small = name.lower()
    plain = _PLAIN_NAME.fullmatch(name.replace(" ", "_") if spaces else name)
    if plain and not any(small in other and small != other for other in others):
        return name
    return REGEX_PREFIX + "^" + "".join(r"\s" if ch.isspace() else re.escape(ch)
                                        for ch in small) + "$"


def _split_negation(raw_term):
    """``(negated, body)`` of one term as ``split_terms`` returned it."""
    negated = raw_term.startswith("!")
    return negated, (raw_term[1:].strip() if negated else raw_term)


# -- atom parsers --------------------------------------------------------------- #
def _check_bounds(number, bounds, field, term):
    if bounds and not (bounds[0] <= number <= bounds[1]):
        raise _err("errors.bad_filter_bounds", field, term,
                   min=bounds[0], max=bounds[1])
    return number


def _parse_int_atom(body, term, field, bounds):
    """``(predicate, shape)`` over an ``int`` context, or ``None`` when not numeric.

    ``None`` lets the caller fall back to the text atoms (the process field
    accepts both PIDs and names in the same expression). ``shape`` is the parsed
    description kept for :func:`windivert_fragment` - see ``_Term``.
    """
    # comparison
    for op in OPERATORS:
        if body.startswith(op):
            operand = body[len(op):].strip()
            if not operand.isdigit():
                # ">chrome" is meaningless: comparisons need a number (a PID)
                raise _err("errors.bad_filter_compare", field, term)
            number = _check_bounds(int(operand), bounds, field, term)
            return _compare_predicate(op, number), ("cmp", op, number)
    # range  a-b  (inclusive)
    if "-" in body:
        lo_text, _, hi_text = body.partition("-")
        lo_text, hi_text = lo_text.strip(), hi_text.strip()
        if lo_text.isdigit() and hi_text.isdigit():
            lo = _check_bounds(int(lo_text), bounds, field, term)
            hi = _check_bounds(int(hi_text), bounds, field, term)
            if lo > hi:
                raise _err("errors.bad_filter_range", field, term)
            return (lambda c: c is not None and lo <= c <= hi), ("range", lo, hi)
    # literal number
    if body.isdigit():
        number = _check_bounds(int(body), bounds, field, term)
        return (lambda c: c == number), ("eq", number)
    return None


def _compare_predicate(op, number):
    if op == ">":
        return lambda c: c is not None and c > number
    if op == "<":
        return lambda c: c is not None and c < number
    if op == ">=":
        return lambda c: c is not None and c >= number
    return lambda c: c is not None and c <= number


# -- refusing a pattern that cannot be run per packet ---------------------------- #
#
# `re.compile` answers "does this parse", never "will this ever finish". A pattern
# that parses can still backtrack catastrophically, and the compiled matcher is
# then called ON EVERY PACKET, on the capture thread, inside `core._lock`. The
# consequences do not stop at a slow filter: the capture thread stops draining the
# divert, so WinDivert queues the user's traffic and the machine quietly loses its
# network, while the UI thread blocks on the same lock the moment any page asks
# `App.coverage()`. Task Manager becomes the only way out. Reproduced 2026-09-02
# with `re:^([1:]+)+x$` against an ordinary IPv6 address.
#
# So the pattern is TRIED here, at parse time, on the UI or CLI thread, where
# taking a few milliseconds costs nothing and refusing is still possible.
#
# CPython has no timeout to lean on: `re` exposes none, and `Pattern.search` takes
# only `pos`/`endpos` (checked on 3.14.7, not remembered). What makes a wall-clock
# probe bounded instead is the LADDER: catastrophic backtracking grows with input
# length, so the probe walks lengths upward and stops at the first one over budget.
# The worst case is therefore one growth step past the budget, not forever.
#
# MEASURED 2026-09-02, milliseconds per search at 8 / 12 / 16 / 20 / 24 characters:
#   ^([1:]+)+x$    0.016  0.132  2.076  37.4  684
#   ^((a*)*)*b$    7.6    1254
#   ^chrome|firefox   and   ^10\.0\.\d+        0.001 flat at every length
# The margin between "fine" and "not fine" is four orders of magnitude, which is
# why a clock is a fair judge here and why this does not flake on a slow runner.
#
# 🔴 The textbook example is a trap in BOTH directions. `^(a+)+$` is 0.001 ms at
# every length on a run of `a` it MATCHES - the first way through succeeds - and
# this comment once concluded from that that it was harmless. It is not: it blows
# up when the run is followed by something the pattern refuses (refused at 20
# characters once `_REGEX_PROBE_TAILS` adds that, measured 2026-09-28). The ladder
# of matching runs let through every pattern of that shape, `^(\w+\s?)+$` among
# them, which spent 558 ms on ONE real process name.
# The budget covers the WHOLE trial, not each search in it, which is what keeps
# the cost of a refusal small: the ladder stops at the first length that has spent
# it, so a pattern is refused after roughly one growth step rather than after
# finishing the step it exploded on.
#
# 5 ms is chosen against the other side of the gap, not against the attack.
# MEASURED 2026-09-02, worst single search over this whole ladder, for patterns a
# user might reasonably write: 50 alternations 0.0046 ms, a long character class
# with an extension list 0.0036 ms, lookahead plus negative lookahead 0.0011 ms,
# the full IPv6 form 0.0021 ms, a backreference 0.0010 ms, nested groups with
# alternation 0.0049 ms. The heaviest legitimate pattern measured is a THOUSAND
# times under this budget, and the whole ladder costs it 0.03 ms.
REGEX_BUDGET_S = 0.005
# Repeating units, not sentences: what makes a pattern explode is a long run of
# characters it can consume. One per alphabet these fields really carry - ports and
# IPv4 (digits), process names (letters), IPv6 text (hex and colons, the shape the
# reproduction used), dotted names.
_REGEX_PROBE_UNITS = ("1", "a", "1:", "a.")
# Every run is tried as it is AND followed by a character none of the alphabets
# above contains. A repeat inside a repeat explodes when a long run it can consume
# is followed by something that makes the whole match fail, and a bare run always
# matches - so the ladder walked straight past `(a+)+$`, `^(\w+\s?)+$` and
# `^([\d:]+)+$`, the last one on the packet path at 2.7 s per packet on a real
# IPv6 address. MEASURED 2026-09-28 with the tail: all three refused by 20
# characters; the whole ladder for eleven ordinary patterns went from
# 0.013-0.025 ms to 0.021-0.044 ms; and a pattern near the budget that was refused
# 20 times in 40 is now refused 40 in 40.
# What explodes only on characters of its own is `_own_probes`' to find.
_REGEX_PROBE_TAILS = ("", "!")
# Up to 45, the longest IPv6 address in text form, which is the longest value an
# IP matcher is ever handed - and addresses and ports are the only values matched
# per packet. A process pattern runs on process NAMES (the resolver, the UI
# thread), and a name can be longer: the shapes that still pass the tail probe
# were measured at no more than ~1 ms per search at 256 characters (2026-09-28).
#
# Close steps at the bottom on purpose. The cost of a refusal is whatever the
# first over-budget length cost, so the rungs have to be near each other exactly
# where the explosion starts - `^((a*)*)*b$` is 7.6 ms at 8 characters and 1254 ms
# at 12, and a ladder that stepped straight from 8 to 12 would pay the second
# number to learn what the first already showed.
_REGEX_PROBE_LENGTHS = (6, 8, 10, 12, 14, 16, 20, 24, 32, 45)
# The ladder itself, built once. Lengths outer, alphabets inner, tails innermost:
# the ladder climbs for every alphabet at once, so a pattern that explodes on
# letters but not on digits is caught at the shortest length that shows it rather
# than after a full pass over the other.
_REGEX_PROBES = tuple((unit * length)[:length] + tail
                      for length in _REGEX_PROBE_LENGTHS
                      for unit in _REGEX_PROBE_UNITS
                      for tail in _REGEX_PROBE_TAILS)


# A second ladder, from the characters the PATTERN is written with. The fixed one asks
# about digits and the letter "a", so `^(b+)+$` was accepted and then ran for over 4 s on
# a process name of thirty b's (old review R01, 2026-12-23). A repeat can only run away on
# what it consumes, and that is written in it - or left out of it (`[^x]`, `\D`), which is
# what the tails are for. MEASURED the same day over eighteen ordinary patterns: 0.03-0.6 ms
# for the whole ladder, 1.5 ms for the heaviest (`^\w+[-_ ]?\w+[-_ ]?\w+$`).
# Known limit: a word of four letters or more repeated inside a repeat - a name would have
# to be that word fifteen times over.
#
# Judged by the single search, not by the sum: there are hundreds of these, and the sum of
# the heaviest ordinary pattern is a third of the budget - on a machine at full load it was
# refused. One search that runs away is far past the budget at any load. The sum has a
# limit of its own, for a pattern that is merely slow on everything.
_OWN_LADDER_S = 10 * REGEX_BUDGET_S
_OWN_LENGTHS = (8, 12, 16, 18, 20, 24)      # repeats of a character, or of a short word
_OWN_LONGEST = 48                           # characters, whatever the word
_OWN_TAILS = ("!", "1", "a", " ")
_PATTERN_TOKEN = re.compile(r"\\.|.", re.DOTALL)
_PATTERN_SYNTAX = frozenset("^$*+?{}[]()|.")
_NEGATED_SET = re.compile(r"\[\^((?:\\.|[^\]])+)")


def _own_probes(pattern):
    """Runs of each character and of each two or three letter word in ``pattern``, each
    followed by something it may refuse."""
    pattern = pattern.lower()               # matched without regard to case
    words = [""]
    for token in _PATTERN_TOKEN.findall(pattern):
        escaped = token[1:]                 # "" for a single character
        if escaped.isalnum() or (not escaped and token in _PATTERN_SYNTAX):
            words.append("")                # a class (\w), a group, a repeat: ends a word
        else:
            words[-1] += escaped or token
    units = list(dict.fromkeys(["1", "a", *"".join(words)]))[:40]
    units += list(dict.fromkeys(word for word in words if 2 <= len(word) <= 3))[:8]
    refused = "".join(body[:4] for body in _NEGATED_SET.findall(pattern))[:8]
    tails = tuple(dict.fromkeys([*_OWN_TAILS, *refused]))
    for length in _OWN_LENGTHS:
        for unit in units:
            run = unit * min(length, _OWN_LONGEST // len(unit))
            for tail in tails:
                yield run + tail


def _blows_the_budget(rx):
    """True when climbing the ladder spends more than the budget, or when the pattern
    runs away on what it is written with."""
    deadline = time.perf_counter() + REGEX_BUDGET_S
    for probe in _REGEX_PROBES:
        rx.search(probe)
        if time.perf_counter() > deadline:
            return True
    return _runs_away(rx, _own_probes(rx.pattern))


def _runs_away(rx, probes):
    deadline = time.perf_counter() + _OWN_LADDER_S
    for probe in probes:
        # The same search again before it is believed: backtracking repeats, a thread that
        # lost the processor does not. MEASURED at full load: 10 runs in 150 lost it.
        if all(_is_slow(rx, probe) for _ in range(3)) or time.perf_counter() > deadline:
            return True
    return False


def _is_slow(rx, probe):
    began = time.perf_counter()
    rx.search(probe)
    return time.perf_counter() - began > REGEX_BUDGET_S


class _Refused(Exception):
    """A pattern that will not be used, the ``errors.*`` key that says why, and for a
    pattern ``re`` refused, the key of the reason it gave ("" when there is none)."""

    def __init__(self, key, reason=""):
        super().__init__(key)
        self.key = key
        self.reason = reason


# What ``re`` says about a pattern it refuses, as a reason a person can act on - by
# the start of its message (the wording of CPython's own parser). The comma hint the
# error used to give every refused pattern belongs to ONE case only, a pattern a comma
# cut in two, and ``parse_matcher`` is where that case is known (UX audit 2026-11-13,
# UX-GUI-009: "re:^fire(" was told to escape a comma it did not have).
_REGEX_REASONS = (("missing )", "errors.regex_unclosed_group"),
                  ("unbalanced parenthesis", "errors.regex_extra_paren"),
                  ("unterminated character set", "errors.regex_unclosed_set"),
                  ("nothing to repeat", "errors.regex_nothing_to_repeat"),
                  ("multiple repeat", "errors.regex_multiple_repeat"),
                  ("bad escape", "errors.regex_bad_escape"),
                  ("bad character range", "errors.regex_bad_range"))


def _regex_reason(exc):
    """The i18n key of why ``re`` refused a pattern, "" when the table does not know."""
    if isinstance(exc, (OverflowError, RecursionError)):
        return "errors.regex_too_big"
    message = str(getattr(exc, "msg", "") or "")
    return next((key for start, key in _REGEX_REASONS if message.startswith(start)), "")


class _BadRegex(ValueError):
    """A term whose pattern ``re`` refuses, said with the reason it gave (each reason
    key is the whole sentence). A ValueError like every refusal here;
    ``parse_matcher`` swaps it for the comma hint when the comma that split the
    expression belongs to the pattern (``_comma_cut``)."""

    def __init__(self, field, term, reason):
        super().__init__(str(_err(reason or "errors.bad_regex", field, term)))


def _comma_cut(raws, index):
    """True when the refused pattern of ``raws[index]`` compiles once the commas after
    it are put back: "re:(chrome,firefox)" read as two terms, where "escape the
    comma" is the fix. "re:[x, chrome.exe" stays refused with its comma back, so it
    keeps the reason ``re`` gave. Compiled only, never run: no packet sees it."""
    body = _split_negation(raws[index])[1][len(REGEX_PREFIX):]
    for end in range(index + 1, len(raws)):
        try:
            re.compile(",".join([body, *raws[index + 1:end + 1]]).strip())
        except (re.error, OverflowError, RecursionError):
            continue
        return True
    return False


@functools.lru_cache(maxsize=256)
def _accepted_regex(pattern):
    """The compiled pattern, once it has been judged fit to run per packet.

    CACHED, and only what is accepted: ``lru_cache`` keeps nothing for a call that
    raises. The judgement is a wall clock, so the same text could pass when the
    form validated it and fail a moment later when "Apply" compiled it again - a
    field that validated and then did not apply (external review, P3-13). Once
    accepted, a pattern stays accepted for the life of the process, which also
    spares the probe to every later apply, scenario step and keystroke; a refused
    one is judged afresh each time, so one unlucky run does not stick.

    The probe runs TWICE before refusing, and the second run decides, because a
    wall clock cannot tell "this pattern burned five milliseconds" from "this
    thread lost the CPU for five milliseconds". The obvious answer to that is a CPU
    clock, and it does not work here: `time.get_clock_info("thread_time")` REPORTS
    a resolution of 1e-07 on this platform and MEASURES 15.625 ms (200 000 reads
    returned six distinct values, 2026-09-02), which cannot see a 5 ms budget at
    all. A second run can: a scheduling hiccup does not repeat in the same place,
    and backtracking does, every time, deterministically. A good pattern never
    pays for this - it takes the first run only, at 0.1-1.6 ms.
    """
    try:
        # A user pattern like "[a-z[0-9]]" makes `re` emit a FutureWarning ("possible
        # nested set"). It is not an error and the pattern still compiles - but the
        # warning goes to stderr, which in a windowed build DOES NOT EXIST, and in the
        # CLI lands in the middle of the log channel. Either way it is noise the user
        # can do nothing about, so it is swallowed here; a pattern that is genuinely
        # broken still raises below.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            rx = re.compile(pattern, re.IGNORECASE)
    # Not only re.error: `a{99999999999}` raises OverflowError and a few thousand
    # nested groups RecursionError, and neither is a ValueError - the one thing every
    # caller catches. MEASURED 2026-09-28: `--dry-run` exited 1 instead of CONFIG, the
    # expression tester raised although it promises it never does, and the Control
    # page raised on every keystroke. This is the single place all of them pass.
    except (re.error, OverflowError, RecursionError) as exc:
        raise _Refused("errors.bad_filter_regex", _regex_reason(exc)) from exc
    if _blows_the_budget(rx) and _blows_the_budget(rx):
        raise _Refused("errors.filter_regex_too_slow")
    return rx


def _compile_regex(pattern, field, term):
    pattern = pattern.strip()
    if not pattern:
        raise _BadRegex(field, term, "")
    try:
        return _accepted_regex(pattern)
    except _Refused as refused:
        if refused.key == "errors.bad_filter_regex":
            raise _BadRegex(field, term, refused.reason) from refused
        raise _err(refused.key, field, term) from refused


def _is_glob(body):
    return "*" in body or "?" in body


def _parse_int_term(body, term, field, bounds):
    """``(predicate, shape)``; ``shape`` is ``None`` for the undescribable forms."""
    if body.lower().startswith(REGEX_PREFIX):
        rx = _compile_regex(body[len(REGEX_PREFIX):], field, term)
        return (lambda c: c is not None and rx.search(str(c)) is not None), None
    atom = _parse_int_atom(body, term, field, bounds)
    if atom is not None:
        return atom
    if _is_glob(body):
        # glob over the decimal text: "8*" matches 8, 80, 8080 (see the docs -
        # a range is almost always what you actually want)
        pattern = body
        return (lambda c: c is not None and fnmatch.fnmatchcase(str(c), pattern)), None
    raise _err("errors.bad_filter_number", field, term)


def _parse_ip_term(body, term, field):
    """``(predicate, shape)``; ``shape`` is ``None`` for the undescribable forms."""
    if body.lower().startswith(REGEX_PREFIX):
        rx = _compile_regex(body[len(REGEX_PREFIX):], field, term)
        return (lambda c: c is not None and rx.search(c.text) is not None), None
    # comparison
    for op in OPERATORS:
        if body.startswith(op):
            operand = _as_ip(body[len(op):].strip())
            if operand is None:
                raise _err("errors.bad_filter_ip", field, term)
            version, num = operand.version, operand.num
            base = _compare_predicate(op, num)
            # B023 is false here: the loop RETURNS in this iteration, so `version`
            # and `base` cannot change under the lambda - late binding needs a
            # second pass to bite.
            return ((lambda c: c is not None and c.version == version and base(c.num)),  # noqa: B023
                    ("ip_cmp", version, op, num))
    # CIDR
    if "/" in body:
        try:
            net = ipaddress.ip_network(body, strict=False)
        except (ValueError, TypeError) as exc:
            raise _err("errors.bad_filter_ip", field, term) from exc
        lo = int(net.network_address)
        hi = int(net.broadcast_address)
        version = net.version
        return ((lambda c: c is not None and c.version == version and lo <= c.num <= hi),
                ("ip_range", version, lo, hi))
    # range a-b (IPv6 text never contains "-", so this is unambiguous)
    if "-" in body:
        lo_text, _, hi_text = body.partition("-")
        lo_ip, hi_ip = _as_ip(lo_text), _as_ip(hi_text)
        if lo_ip is None or hi_ip is None:
            raise _err("errors.bad_filter_ip", field, term)
        if lo_ip.version != hi_ip.version:
            raise _err("errors.bad_filter_ip_family", field, term)
        if lo_ip.num > hi_ip.num:
            raise _err("errors.bad_filter_range", field, term)
        lo, hi, version = lo_ip.num, hi_ip.num, lo_ip.version
        return ((lambda c: c is not None and c.version == version and lo <= c.num <= hi),
                ("ip_range", version, lo, hi))
    # wildcard over the canonical text (IPv6 canonical form is lower-case)
    if _is_glob(body):
        pattern = body.lower()
        return ((lambda c: c is not None
                 and fnmatch.fnmatchcase(c.text.lower(), pattern)), None)
    # plain address
    literal = _as_ip(body)
    if literal is None:
        raise _err("errors.bad_filter_ip", field, term)
    num, version = literal.num, literal.version
    return ((lambda c: c is not None and c.version == version and c.num == num),
            ("ip_eq", version, num))


def _parse_process_term(body, term, field):
    """``(predicate, None)`` - a process term NEVER carries a shape.

    Not an oversight and not laziness: the shape exists only to compile a term
    into the driver's filter, and the NETWORK layer has no notion of a process.
    ``processId == 1234`` is rejected by ``WinDivertHelperCompileFilter`` with
    "bad token for layer" (checked 2026-07-28), so there is nothing a shape could
    ever be turned into here.
    """
    if body.lower().startswith(REGEX_PREFIX):
        rx = _compile_regex(body[len(REGEX_PREFIX):], field, term)
        return (lambda c: rx.search(c.name) is not None), None
    # comparison operators only make sense on a PID; on a name they are an error
    for op in OPERATORS:
        if body.startswith(op):
            operand = body[len(op):].strip()
            if not operand.isdigit():
                raise _err("errors.bad_filter_compare_name", field, term)
            base = _compare_predicate(op, int(operand))
            return (lambda c: c.pid is not None and base(c.pid)), None  # noqa: B023
    # numeric atoms (literal PID / PID range) reuse the int parser
    numeric = _parse_int_atom(body, term, field, None)
    if numeric is not None:
        predicate = numeric[0]
        return (lambda c: predicate(c.pid)), None
    # wildcard over the process name
    if _is_glob(body):
        pattern = body.lower()
        return (lambda c: fnmatch.fnmatchcase(c.name, pattern)), None
    # plain name: case-insensitive substring (historical behaviour - "chrome"
    # still finds "chrome.exe"); use a wildcard or re: when you need precision
    needle = body.lower()
    return (lambda c: needle in c.name), None


# -- public API ------------------------------------------------------------------ #
def parse_matcher(text, kind, field="fields.filter", bounds=None):
    """Compile a field expression into a :class:`Matcher`.

    ``kind``   one of ``KIND_INT`` / ``KIND_IP`` / ``KIND_PROCESS``
    ``field``  i18n key of the field label, used in error messages
    ``bounds`` optional ``(min, max)`` for numeric fields (ports: ``PORT_BOUNDS``)

    Raises a translated ``ValueError`` on a malformed expression.
    """
    if isinstance(text, Matcher):
        return text
    try:
        cls = _MATCHER_CLASSES[kind]
    except KeyError as exc:
        raise ValueError(f"unknown matcher kind: {kind!r}") from exc

    terms = []
    raws = list(split_terms(text))
    for index, raw_term in enumerate(raws):
        negated, body = _split_negation(raw_term)
        if not body:
            raise _err("errors.bad_filter_term", field, raw_term)
        try:
            predicate, shape = _parse_term(kind, body, raw_term, field, bounds)
        except _BadRegex as bad:
            if _comma_cut(raws, index):
                # the comma after this pattern was its own: say how to keep it in
                raise _err("errors.bad_filter_regex", field, raw_term) from bad
            raise
        terms.append(_Term(raw_term, negated, predicate, shape))
    return cls(text, terms)


def _parse_term(kind, body, raw_term, field, bounds):
    if kind == KIND_INT:
        return _parse_int_term(body, raw_term, field, bounds)
    if kind == KIND_IP:
        return _parse_ip_term(body, raw_term, field)
    return _parse_process_term(body, raw_term, field)


def validate_matcher(text, kind, field="fields.filter", bounds=None):
    """Parse and discard - raises the translated ``ValueError`` on bad input."""
    parse_matcher(text, kind, field, bounds)
    return True


# -- compiling an expression down into the DRIVER's own filter language ---------- #
#
# Why this is worth doing at all: with a destination target set, the tool still
# captures EVERYTHING and re-injects almost all of it untouched. Measured
# 2026-07-28: 1944 packets diverted, 0 of them impairable, and 1632 diverted with
# 8 impairable. Every one of those cost a recv plus a send for nothing. The
# WinDivert filter runs IN THE DRIVER, so an expression that can be compiled into
# it is traffic that never reaches this process in the first place.
#
# THE ONLY invariant that matters: the fragment must match AT LEAST everything the
# matcher matches. Over-capturing is free (decide() still filters); under-capturing
# is a silent regression - traffic the user asked to impair would never arrive, and
# every counter would read healthy. So anything that cannot be proven a superset
# returns None, and the caller keeps the wide filter.
#
# Three things make that provable rather than hopeful:
#   * only POSITIVE terms are compiled. Negatives are dropped, which only widens.
#   * a term with no ``shape`` (glob, ``re:``) makes the whole expression give up:
#     one unbounded member of an OR makes the OR unbounded.
#   * BOTH directions are emitted. This is the trap that nearly got through:
#     ``engine._capture_loop`` reads the remote endpoint as the DESTINATION on an
#     outbound packet and as the SOURCE on an inbound one, so a fragment testing
#     only ``DstAddr`` would have quietly stopped impairing everything coming back.

_WD_PORT_FIELDS = ("tcp.DstPort", "tcp.SrcPort", "udp.DstPort", "udp.SrcPort")
_WD_ADDR_FIELDS = {4: ("ip.DstAddr", "ip.SrcAddr"),
                   6: ("ipv6.DstAddr", "ipv6.SrcAddr")}


def _wd_address(version, num):
    return str(ipaddress.IPv4Address(num) if version == 4
               else ipaddress.IPv6Address(num))


def _wd_int_term(shape):
    kind = shape[0]
    if kind == "eq":
        return " or ".join("%s == %d" % (f, shape[1]) for f in _WD_PORT_FIELDS)
    if kind == "range":
        return " or ".join("(%s >= %d and %s <= %d)" % (f, shape[1], f, shape[2])
                           for f in _WD_PORT_FIELDS)
    if kind == "cmp":
        return " or ".join("%s %s %d" % (f, shape[1], shape[2])
                           for f in _WD_PORT_FIELDS)
    return None


def _wd_ip_term(shape):
    kind = shape[0]
    version = shape[1]
    fields = _WD_ADDR_FIELDS.get(version)
    if fields is None:                                   # pragma: no cover
        return None
    if kind == "ip_eq":
        value = _wd_address(version, shape[2])
        return " or ".join("%s == %s" % (f, value) for f in fields)
    if kind == "ip_range":
        lo, hi = _wd_address(version, shape[2]), _wd_address(version, shape[3])
        return " or ".join("(%s >= %s and %s <= %s)" % (f, lo, f, hi) for f in fields)
    if kind == "ip_cmp":
        value = _wd_address(version, shape[3])
        return " or ".join("%s %s %s" % (f, shape[2], value) for f in fields)
    return None


def windivert_fragment(matcher):
    """A driver-filter fragment matching AT LEAST everything ``matcher`` does.

    ``None`` when no narrowing can be proven - an empty expression, one made only
    of exclusions ("everything except X" is not a narrowing), or one containing a
    wildcard or ``re:`` pattern, which the driver's language cannot express.

    The result is deliberately free of address-dependent terms (``outbound``,
    ``loopback``): those live in ``WINDIVERT_ADDRESS`` rather than in the packet,
    so keeping them out is what lets the guard test evaluate this against
    synthetic packets and still mean something.

    The caller must still COMPILE the result before trusting it - the driver's
    parser has a length limit (200 ORed terms compile, 1000 do not, checked
    2026-07-28), and a fragment that will not compile has to fall back the same
    way an unprovable one does.
    """
    if matcher is None or getattr(matcher, "is_empty", True):
        return None
    positives = [t for t in matcher.terms if not t.negated]
    if not positives:
        return None
    emit = _wd_int_term if matcher.kind == KIND_INT else (
        _wd_ip_term if matcher.kind == KIND_IP else None)
    if emit is None:
        return None                     # process expressions: see _parse_process_term
    parts = []
    for term in positives:
        if term.shape is None:
            return None
        piece = emit(term.shape)
        if piece is None:               # pragma: no cover - shape kinds are closed
            return None
        parts.append("(%s)" % piece)
    return "(%s)" % " or ".join(parts)


def port_expression(value):
    """Normalise a port field that may still hold a legacy number.

    The port used to be an ``int`` (with ``0`` meaning "no port"); config files,
    profiles and scenarios written by older versions still carry that shape.
    Numbers become their decimal text, ``0`` (the old "unset" sentinel) and
    ``None`` become an empty expression, and text passes through untouched.
    """
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if value == 0:
        return ""
    return str(value).strip()
