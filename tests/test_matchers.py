"""Filter expressions: parsing, matching and the translated validation errors.

The mini-language behind the target-process, destination-IP and destination-port
fields (and any future filter field), tested in isolation - no psutil, no
tkinter, no WinDivert.
"""
import pytest

from beantester import (KIND_INT, KIND_IP, KIND_PROCESS, PORT_BOUNDS, Matcher,
                        parse_matcher, port_expression, split_terms,
                        validate_matcher)
from beantester.matchers import whole
from fakes import check


def _port(text):
    return parse_matcher(text, KIND_INT, "fields.port", bounds=PORT_BOUNDS)


def _ip(text):
    return parse_matcher(text, KIND_IP, "fields.ip")


def _proc(text):
    return parse_matcher(text, KIND_PROCESS, "fields.target_process")


# --- empty fields ----------------------------------------------------------- #


def test_empty_expression_matches_everything():
    for matcher, value in ((_port(""), 443), (_ip(None), "8.8.8.8")):
        check("empty expression is empty", matcher.is_empty)
        check("empty expression matches anything", matcher.matches(value))
    check("empty expression is falsy", not _port("   "))
    check("non-empty expression is truthy", bool(_port("80")))


# --- numeric fields (ports) -------------------------------------------------- #


def test_int_single_and_list():
    m = _port("80")
    check("single port matches", m.matches(80) and not m.matches(443))
    m = _port("80, 443 ,8080")
    check("list matches every listed port",
          m.matches(80) and m.matches(443) and m.matches(8080))
    check("list rejects an unlisted port", not m.matches(22))


def test_int_range_is_inclusive_on_both_ends():
    m = _port("1000-2000")
    check("range includes the lower end", m.matches(1000))
    check("range includes the upper end", m.matches(2000))
    check("range includes the middle", m.matches(1500))
    check("range excludes below", not m.matches(999))
    check("range excludes above", not m.matches(2001))
    check("a single-value range is one port",
          _port("80-80").matches(80) and not _port("80-80").matches(81))


def test_int_comparisons():
    check("> excludes the boundary",
          _port(">1024").matches(1025) and not _port(">1024").matches(1024))
    check(">= includes the boundary", _port(">=1024").matches(1024))
    check("< excludes the boundary",
          _port("<80").matches(79) and not _port("<80").matches(80))
    check("<= includes the boundary", _port("<=80").matches(80))


def test_int_exclusion_only_means_everything_else():
    m = _port("!53")
    check("exclusion passes other ports", m.matches(80) and m.matches(443))
    check("exclusion rejects the excluded port", not m.matches(53))
    m = _port("!53,!443")
    check("several exclusions all apply",
          m.matches(80) and not m.matches(53) and not m.matches(443))


def test_int_positive_and_negative_combined():
    m = _port("1000-2000,!1500")
    check("range minus one port keeps the rest", m.matches(1499) and m.matches(1501))
    check("range minus one port drops it", not m.matches(1500))
    m = _port(">1024,!3389")
    check("comparison minus one port", m.matches(5000) and not m.matches(3389))
    # a negative that removes nothing is harmless, not an error
    m = _port("80,443,!8080")
    check("a redundant exclusion changes nothing",
          m.matches(80) and m.matches(443) and not m.matches(8080))


def test_int_wildcard_and_regex():
    m = _port("8*")
    check("wildcard matches the decimal text", m.matches(8) and m.matches(80)
          and m.matches(8080))
    check("wildcard does not match unrelated ports", not m.matches(443))
    m = _port("re:^44")
    check("regex matches the decimal text", m.matches(443) and not m.matches(80))


def test_int_missing_value_never_matches_a_positive():
    # ICMP has no port: a positive rule must not claim it...
    check("no port -> positive rule does not match", not _port("80").matches(None))
    check("no port -> comparison does not match", not _port(">1024").matches(None))
    # ...but "everything except 53" still covers it
    check("no port -> exclusion-only rule matches", _port("!53").matches(None))


def test_int_mixed_expression():
    m = _port("80,443,8000-8100,>9000,!8080")
    for value in (80, 443, 8000, 8100, 9001):
        check(f"mixed expression matches {value}", m.matches(value))
    for value in (22, 8080, 9000):
        check(f"mixed expression rejects {value}", not m.matches(value))


# --- IP fields ---------------------------------------------------------------- #


def test_ip_single_list_and_canonical_form():
    m = _ip("1.2.3.4, 8.8.8.8")
    check("IP list matches both", m.matches("1.2.3.4") and m.matches("8.8.8.8"))
    check("IP list rejects others", not m.matches("9.9.9.9"))
    # comparison is on the address, not the text: shorthand IPv6 still matches
    m = _ip("2001:0db8:0000:0000:0000:0000:0000:0001")
    check("IPv6 shorthand equals its long form", m.matches("2001:db8::1"))


def test_ip_range_cidr_and_wildcard():
    m = _ip("10.0.0.1-10.0.0.50")
    check("IP range includes both ends",
          m.matches("10.0.0.1") and m.matches("10.0.0.50"))
    check("IP range excludes outside", not m.matches("10.0.0.51"))
    m = _ip("192.168.1.0/24")
    check("CIDR matches inside", m.matches("192.168.1.7"))
    check("CIDR rejects outside", not m.matches("192.168.2.7"))
    m = _ip("192.168.1.*")
    check("IP wildcard matches inside", m.matches("192.168.1.7"))
    check("IP wildcard rejects outside", not m.matches("192.168.2.7"))


def test_ip_comparisons_exclusions_and_regex():
    m = _ip(">10.0.0.5")
    check("IP comparison", m.matches("10.0.0.6") and not m.matches("10.0.0.5"))
    m = _ip("10.0.0.1-10.0.0.50,!10.0.0.7")
    check("IP range minus one host",
          m.matches("10.0.0.6") and not m.matches("10.0.0.7"))
    m = _ip("!8.8.8.8")
    check("IP exclusion-only", m.matches("1.1.1.1") and not m.matches("8.8.8.8"))
    m = _ip("re:^10\\.")
    check("IP regex", m.matches("10.1.2.3") and not m.matches("11.1.2.3"))


def test_ipv6_ranges_cidr_and_families_never_mix():
    m = _ip("2001:db8::1-2001:db8::ff")
    check("IPv6 range includes both ends",
          m.matches("2001:db8::1") and m.matches("2001:db8::ff"))
    check("IPv6 range excludes outside", not m.matches("2001:db8::100"))
    m = _ip("2001:db8::/32")
    check("IPv6 CIDR matches inside", m.matches("2001:db8:1::9"))
    check("IPv6 CIDR rejects outside", not m.matches("2001:dead::1"))
    # an IPv4 rule never matches an IPv6 address and vice versa
    check("IPv4 rule ignores IPv6", not _ip("10.0.0.0/8").matches("2001:db8::1"))
    check("IPv6 rule ignores IPv4", not _ip("2001:db8::/32").matches("10.0.0.1"))
    m = _ip("10.0.0.0/8, 2001:db8::/32")
    check("both families in one expression",
          m.matches("10.1.1.1") and m.matches("2001:db8::5"))


def test_ip_unparsable_value_never_matches_a_positive():
    check("garbage address does not match a positive", not _ip("1.2.3.4").matches("nope"))
    check("missing address does not match a positive", not _ip("1.2.3.4").matches(None))


# --- process fields ------------------------------------------------------------ #


def test_process_name_substring_stays_backward_compatible():
    m = _proc("chrome")
    check("bare name is a case-insensitive substring",
          m.matches(101, "chrome.exe") and m.matches(102, "CHROME.EXE"))
    check("bare name also catches longer names", m.matches(103, "chromedriver.exe"))
    check("bare name rejects others", not m.matches(104, "firefox.exe"))


def test_the_process_example_the_program_shows_finds_it_on_both_systems():
    """The hint under the field, the "?" sheet and ``--help`` show "chrome": a bare
    name, which finds Chrome as Windows names it (chrome.exe) and as Linux does
    (chrome). The example before, "chrome.exe", found nothing on Linux."""
    import json
    import os

    from beantester import cli
    from fakes import LANG_DIR, LANGS
    m = _proc("chrome, !chromedriver")
    check("the example finds Windows' name and Linux's",
          m.matches(1, "chrome.exe") and m.matches(2, "chrome"))
    check("and leaves out what it says it leaves out",
          not m.matches(3, "chromedriver") and not m.matches(4, "chromedriver.exe"))
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            texts = json.load(f)
        for key in ("fields.target_example", "dialogs.match_help"):
            check(f"lang/{code}.json: {key} shows a name that finds it on Linux",
                  "chrome.exe" not in texts[key] and "chrome" in texts[key], f"({texts[key]})")
        # The field's tip said "Requires psutil": not on Windows, which targets from its
        # own tables, and psutil is installed with the program everywhere.
        check(f"lang/{code}.json: the field's tip sends nobody to psutil",
              "psutil" not in texts["tips.target_process"])
    text = cli.build_arg_parser().format_help()
    check("--help too", "chrome.exe" not in text and "--target chrome " in text)


def test_process_list_exclusions_and_wildcards():
    m = _proc("chrome, !chromedriver")
    check("name list minus an exclusion", m.matches(101, "chrome.exe"))
    check("excluded name is dropped", not m.matches(102, "chromedriver.exe"))
    m = _proc("chrome*, firefox*")
    check("wildcards match both apps",
          m.matches(1, "chrome.exe") and m.matches(2, "firefox.exe"))
    check("wildcard is anchored at the start", not m.matches(3, "mychrome.exe"))


def test_process_pids_ranges_and_comparisons():
    m = _proc("101, 2500")
    check("PID list matches", m.matches(101, "a") and m.matches(2500, "b"))
    check("PID list rejects others", not m.matches(7, "c"))
    m = _proc("100-200")
    check("PID range is inclusive", m.matches(100, "a") and m.matches(200, "b"))
    check("PID range excludes outside", not m.matches(201, "c"))
    m = _proc(">1000")
    check("PID comparison", m.matches(2500, "a") and not m.matches(999, "b"))
    m = _proc("chrome, 2500")
    check("names and PIDs mix in one field",
          m.matches(1, "chrome.exe") and m.matches(2500, "firefox.exe"))


def test_a_target_of_nothing_but_numbers_names_no_program():
    for text in ("", "1234", "!77", "1000-2000", ">1000", "<=9, 12, ! 5-6"):
        check(f"{text!r} names none", not _proc(text).names_programs)
    for text in ("chrome", "!chrome.exe", ">1000, slack", "12*", "re:^12$", "7zip.exe", "1000-a"):
        check(f"{text!r} names one", _proc(text).names_programs)


def test_a_pid_written_as_a_bare_number_names_a_process():
    """`1234` names the process the user saw; `1000-2000` and `>1000` are about
    numbers. Targeting keeps the two apart (review P2-9), so the matcher has to
    say which terms are which - by the parser's own reading of each term."""
    m = _proc("1234, !77, ! 88, 0042, 1000-2000, >5, <=9, chrome, re:12, 12*, !re:3")
    check("literals, excluded or not, and nothing else",
          m.literal_pids == {1234, 77, 88, 42}, f"({sorted(m.literal_pids)})")
    check("none where none is written",
          _proc("chrome, 100-200, >5").literal_pids == frozenset())
    check("an empty field has none", _proc("").literal_pids == frozenset())
    for pid in m.literal_pids:
        term = next(t for t in m.terms if t.text.lstrip("!").strip().lstrip("0") ==
                    str(pid))
        check(f"{pid} is a term the parser reads as that very pid",
              term.matches(m._context(pid, "")) and not term.matches(m._context(pid + 1, "")))


def test_process_regex():
    m = _proc("re:^fire")
    check("regex matches the process name", m.matches(1, "firefox.exe"))
    check("regex is anchored as written", not m.matches(2, "mozilla-firefox"))
    m = _proc("re:^(chrome|firefox)\\.exe$")
    check("alternation works", m.matches(1, "chrome.exe") and m.matches(2, "firefox.exe"))
    check("alternation excludes the rest", not m.matches(3, "chromedriver.exe"))


def test_process_comparison_on_a_name_is_rejected():
    with pytest.raises(ValueError) as e:
        _proc(">chrome")
    check("comparison on a name explains itself", "PID" in str(e.value), f"({e.value})")


# --- errors -------------------------------------------------------------------- #


def test_bad_expressions_raise_translated_errors():
    import beantester as n
    n.set_language("en")
    bad = [
        (_port, ">abc", "number"),
        (_port, "2000-1000", "reversed"),
        (_port, "99999", "range"),          # outside 0-65535
        (_port, "abc", "not a number"),
        (_ip, "999.1.1.1", "IP address"),
        (_ip, "10.0.0.1-2001:db8::1", "IPv4 and IPv6"),
        (_ip, "10.0.0.50-10.0.0.1", "reversed"),
        (_ip, "re:[", "regular expression"),
        (_proc, "re:(", "regular expression"),
    ]
    for build, text, fragment in bad:
        with pytest.raises(ValueError) as e:
            build(text)
        check(f"{text!r} rejected with a useful message", fragment in str(e.value),
              f"({e.value})")
    n.set_language("pl")


def test_errors_are_translated_into_the_ui_language():
    import beantester as n
    n.set_language("pl")
    with pytest.raises(ValueError) as e:
        _port("abc")
    check("validation error is Polish in the PL UI", "Pole" in str(e.value),
          f"({e.value})")
    n.set_language("en")
    with pytest.raises(ValueError) as e:
        _port("abc")
    check("validation error is English in the EN UI", "Field" in str(e.value),
          f"({e.value})")
    n.set_language("pl")


def test_error_names_the_offending_field_and_term():
    import beantester as n
    n.set_language("en")
    with pytest.raises(ValueError) as e:
        _port("80,abc,443")
    msg = str(e.value)
    check("error names the field", "Port" in msg, f"({msg})")
    check("error quotes the bad term only", "abc" in msg and "443" not in msg, f"({msg})")
    n.set_language("pl")


def test_validate_matcher_helper():
    check("validate_matcher accepts a good expression",
          validate_matcher("80,443", KIND_INT, "fields.port", PORT_BOUNDS))
    with pytest.raises(ValueError):
        validate_matcher("nope", KIND_INT, "fields.port", PORT_BOUNDS)


# --- parsing details ------------------------------------------------------------ #


def test_split_terms_handles_spaces_and_escaped_commas():
    check("empty items are dropped", split_terms(" 80 , ,443 , ") == ["80", "443"])
    check("an escaped comma stays inside the term",
          split_terms(r"re:^a{1\,2}$, 80") == [r"re:^a{1,2}$", "80"])
    check("other backslashes survive for the regex",
          split_terms(r"re:^\d+$") == [r"re:^\d+$"])


def test_regex_with_an_escaped_comma_compiles_and_matches():
    m = _proc(r"re:^ch.{1\,8}e\.exe$")
    check("regex with an escaped comma compiles and matches", m.matches(1, "chrome.exe"))


def test_matcher_describe_and_raw():
    m = _port(" 80 , 443 ")
    check("raw keeps what the user typed", m.raw == "80 , 443", f"({m.raw!r})")
    check("describe normalises the spacing", m.describe() == "80, 443", f"({m.describe()!r})")
    check("parse_matcher passes a Matcher through", parse_matcher(m, KIND_INT) is m)


def test_port_expression_normalises_legacy_values():
    check("legacy int port becomes text", port_expression(443) == "443")
    check("legacy float port becomes text", port_expression(443.0) == "443")
    check("legacy 0 means 'no port'", port_expression(0) == "")
    check("None means 'no port'", port_expression(None) == "")
    check("an expression passes through", port_expression(" 80,443 ") == "80,443")


def test_matcher_never_raises_from_matches():
    """The hot path must survive odd values: no exception, just 'no match'."""
    m = _port("80")
    for value in (None, "abc", object(), [1], True):
        check(f"matches({value!r}) returns a bool", isinstance(m.matches(value), bool))
    check("Matcher is the exported base class", isinstance(m, Matcher))


def test_a_term_may_not_end_in_an_escape_that_swallows_the_separator():
    """The other half of the same fault, and the half that reaches a real filter.

    ``describe()`` joins terms with ``", "``. A term ENDING in a backslash escapes
    that comma on the way back in, so two terms silently become one - and the filter
    a user reads is not the filter that runs.

    Measured before the fix, with the shape this tool meets most often - a Windows
    path typed with its trailing separator, then a second name::

        C:\\ ,chrome.exe   ->  ['C:\\', 'chrome.exe']      two terms
        describe             ->  'C:\\, chrome.exe'
        parsed again         ->  ['C:, chrome.exe']          ONE term

    Deliberately NOT left to the property test that found it. That test explores at
    random and passed on CI the same afternoon it failed here, so on its own it
    reports this fault as weather. These three assertions report it as a bug.

    Only an ODD run of trailing backslashes is dangerous - an even run escapes
    itself and already round-tripped - so the even case is pinned too. Widening the
    fix to strip the whole tail would redden that one.
    """
    B = chr(92)

    check("a trailing escape is dropped, and the two terms stay two",
          split_terms("C:" + B + " ,chrome.exe") == ["C:", "chrome.exe"],
          f"({split_terms('C:' + B + ' ,chrome.exe')})")
    check("an odd run loses exactly one backslash, not the run",
          split_terms("a" + B * 3 + " ,b") == ["a" + B * 2, "b"],
          f"({split_terms('a' + B * 3 + ' ,b')})")
    check("an even run is untouched - it already round-tripped",
          split_terms("a" + B * 2 + " ,b") == ["a" + B * 2, "b"],
          f"({split_terms('a' + B * 2 + ' ,b')})")

    described = ", ".join(split_terms("C:" + B + " ,chrome.exe"))
    check("and the described text parses back to the same two terms",
          split_terms(described) == ["C:", "chrome.exe"], f"({described!r})")


def test_describe_round_trips_an_escaped_comma():
    """``describe()`` is the CANONICAL text - it must parse back to the same matcher.

    Found by the property test: ``split_terms`` unescapes ``\\,`` into a literal
    comma inside the term, and ``describe()`` used to emit it bare - i.e. as a term
    SEPARATOR. A regex containing a comma (``re:^a{2,3}$``) therefore came back as
    two broken terms. Only ``describe()`` was affected (``raw`` keeps the text the
    user typed), which is why nothing else caught it.
    """
    from beantester.matchers import KIND_PROCESS, parse_matcher

    original = parse_matcher(r"re:^a{2\,3}$", KIND_PROCESS)
    canonical = original.describe()
    check("the escape survives describe()", "\\," in canonical, f"({canonical})")

    reparsed = parse_matcher(canonical, KIND_PROCESS)
    check("describe() parses back to ONE term", len(reparsed.terms) == 1,
          f"({[t.text for t in reparsed.terms]})")
    for name in ("aa", "aaa", "a", "bbb"):
        check(f"same verdict for {name!r} after a round trip",
              original.matches(1, name) == reparsed.matches(1, name))
    check("and it still matches what it should", original.matches(1, "aa"))
    check("and rejects what it should", not original.matches(1, "a"))


def test_add_term_appends_without_breaking_the_expression():
    """Row actions build an expression one click at a time, so appending must be safe.

    Replacing would silently drop the two addresses the user blocked a moment ago,
    which is why the Connections menu appends. The cases below are the ones naive
    concatenation gets wrong.
    """
    from beantester.matchers import add_term

    check("appending to an empty field just sets it", add_term("", "8.8.8.8") == "8.8.8.8")
    check("a second term is appended", add_term("8.8.8.8", "1.1.1.1") == "8.8.8.8,1.1.1.1")
    check("a repeat is dropped, not doubled", add_term("8.8.8.8", "8.8.8.8") == "8.8.8.8")
    check("surrounding spaces do not become part of a value",
          add_term("8.8.8.8 , 1.1.1.1", "9.9.9.9") == "8.8.8.8,1.1.1.1,9.9.9.9")
    check("a trailing comma does not produce an empty term",
          add_term("8.8.8.8,", "1.1.1.1") == "8.8.8.8,1.1.1.1")
    check("an empty term changes nothing", add_term("x", "  ") == "x")
    check("an exclusion is just another term",
          add_term("chrome.exe", "!msedge.exe") == "chrome.exe,!msedge.exe")


@pytest.mark.parametrize("name, others, wanted", [
    ("chrome.exe", {"svchost.exe", "chrome.exe"}, "chrome.exe"),
    ("host.exe", {"svchost.exe"}, r"re:^host\.exe$"),          # a part of another name
    ("Microsoft Teams.exe", {"chrome.exe"}, "Microsoft Teams.exe"),
    ("1234", set(), "re:^1234$"),                               # alone: a PID
    ("render,worker", set(), r"re:^render\,worker$"),           # alone: two names
    ("re:.*", set(), r"re:^re:\.\*$"), ("!x.exe", set(), r"re:^!x\.exe$"),
])
def test_a_program_name_is_written_so_that_it_means_that_program(name, others, wanted):
    from beantester.matchers import add_term, name_term
    assert add_term("", name_term(name, others)) == wanted


def test_add_term_keeps_the_comma_escape_of_a_regex():
    r"""The bug this function shipped with for about ten minutes, now pinned.

    ``split_terms`` turns ``\,`` into a literal comma INSIDE the term. Re-joining
    without escaping it emits that comma as a SEPARATOR, so one regex silently
    becomes two nonsense terms - the same failure a property test once found in
    ``Matcher.describe``. Appending to a field containing a regex is rare, and
    "rare plus silent" is exactly what a regression test is for.
    """
    from beantester.matchers import add_term, split_terms

    out = add_term(r"re:^a\,b$", "1.1.1.1")
    check("the escape survives the round trip", r"\," in out, f"({out})")
    check("the expression still has exactly two terms", len(split_terms(out)) == 2,
          f"({split_terms(out)})")
    check("the regex term is intact", split_terms(out)[0] == "re:^a,b$",
          f"({split_terms(out)[0]!r})")


# --- a pattern that would never finish on the packet path ---------------------- #
#
# `re.compile` answers "does this parse", never "will this ever finish", and the
# compiled matcher is then called on EVERY packet, on the capture thread, inside
# `core._lock`. The consequence is not a slow filter: the capture thread stops
# draining the divert, WinDivert queues the machine's traffic, and the UI thread
# blocks on the same lock the moment a page asks `App.coverage()`.
#
# The reproduction, 2026-09-02: `re:^([1:]+)+x$` against an ordinary IPv6 address
# did not return in 25 seconds.


def test_a_pattern_that_cannot_finish_is_refused_at_parse_time():
    """The two shapes that explode even on the runs the ladder feeds them.

    Measured 2026-09-02, milliseconds at 8 / 12 / 16 / 20 / 24 characters:
    `^([1:]+)+x$` is 0.016 / 0.132 / 2.076 / 37.4 / 684, and `^((a*)*)*b$` is
    7.6 / 1254. This docstring used to add "NOT `^(a+)+$`, CPython optimises it
    away" - true only on a run it matches. With a character after the run it
    explodes too; see the next test.
    """
    for text, kind, field in ((r"re:^([1:]+)+x$", KIND_IP, "fields.ip"),
                              (r"re:^((a*)*)*b$", KIND_PROCESS, "fields.target")):
        with pytest.raises(ValueError) as caught:
            parse_matcher(text, kind, field)
        # A ValueError like every other parse error, because every caller already
        # handles that one: the CLI turns it into exit code CONFIG, the form marks
        # the field red, `apply_settings` logs it and leaves the field as it was
        # rather than killing a scenario thread.
        check(f"{text}: says it is too SLOW, not that it is malformed",
              "too slow" in str(caught.value).lower()
              or "za wolne" in str(caught.value).lower(),
              f"({str(caught.value)[:90]!r})")


def test_the_patterns_a_person_would_actually_write_are_still_accepted():
    """The half that matters more: a refusal breaks somebody's working filter.

    Every one of these is heavier than average and none of them backtracks.
    Measured 2026-09-02, worst SINGLE search over the whole probe ladder: 0.0046 ms
    for the alternation, 0.0036 ms for the character class. The budget is 5 ms, so
    the gap between "fine" and "not fine" is three orders of magnitude - which is
    why a wall clock is a fair judge here and why this does not flake on a loaded
    runner. Re-measured 2026-12-23 over the pattern's own characters too: the WHOLE
    ladder costs an ordinary pattern 1-6 ms on a busy machine.

    🔴 `^((a|b|c)+(d|e)*)+$` stood on this list as "nested groups, fine" and was
    the proof of the ladder's blind spot, not of its accuracy: a repeat inside a
    repeat over the same letters, harmless only on runs it matches. It is refused
    now and listed with the others in the next test; the unambiguous form
    `^((a|b|c)(d|e)*)+$` takes its place here.
    """
    # The repeat counts carry `\,`, which is the mini-language's escape and what a
    # user has to type: an unescaped comma is a TERM SEPARATOR, so `{1,40}` splits
    # the expression in two. Both halves happen to compile, so writing it the
    # natural way makes this test pass while measuring something else entirely -
    # found by writing it the natural way first.
    fine = [
        (r"re:^chrome|firefox$", KIND_PROCESS),
        (r"re:" + "|".join(f"proc{n}" for n in range(50)), KIND_PROCESS),
        (r"re:^[a-zA-Z0-9._\-]{1\,40}\.(exe|dll|sys)$", KIND_PROCESS),
        (r"re:^(?=.*chrome)(?!.*helper).*$", KIND_PROCESS),
        (r"re:^((a|b|c)(d|e)*)+$", KIND_PROCESS),
        (r"re:.*chrome.*helper.*", KIND_PROCESS),
        (r"re:^(svchost|chrome|msedge)\.exe$", KIND_PROCESS),
        (r"re:^10\.0\.\d+", KIND_IP),
        (r"re:^([0-9a-f]{1\,4}:){7}[0-9a-f]{1\,4}$", KIND_IP),
        (r"re:^(fe80|fd[0-9a-f]{2}):", KIND_IP),
        (r"re:.*", KIND_PROCESS),
        (r"re:^8(0|443)$", KIND_INT),
    ]
    for text, kind in fine:
        try:
            parse_matcher(text, kind, "fields.target")
        except ValueError as exc:
            check(f"{text[:40]}: accepted", False, f"({exc})")
        else:
            check(f"{text[:40]}: accepted", True)


def test_a_pattern_that_fails_only_at_its_end_is_refused_too():
    """The blind spot of a ladder made only of runs the pattern MATCHES.

    A repeat inside a repeat blows up when a long run it can consume is followed by
    something that makes the whole match fail. The ladder fed bare runs, which
    these patterns match at once, so every one of them passed. MEASURED 2026-09-28:
    `^(\\w+\\s?)+$` spent 558 ms on StartMenuExperienceHost.exe, and
    `^([\\d:]+)+$` in the destination field 2.7 s per packet on a real IPv6
    address - on the capture thread, inside `core._lock`.
    """
    for text, kind in ((r"re:^(\w+\s?)+$", KIND_PROCESS),
                       (r"re:(a+)+$", KIND_PROCESS),
                       (r"re:^([\d:]+)+$", KIND_IP),
                       (r"re:^(\d+)+$", KIND_INT),
                       (r"re:^((a|b|c)+(d|e)*)+$", KIND_PROCESS)):
        with pytest.raises(ValueError) as caught:
            parse_matcher(text, kind, "fields.target")
        check(f"{text}: refused as too slow",
              "too slow" in str(caught.value).lower()
              or "za wolne" in str(caught.value).lower(),
              f"({str(caught.value)[:90]!r})")


OWN_LETTERS = (r"re:^(b+)+$", r"re:(x+x+)+y", r"re:^([b-f]+)+$", r"re:^(\D+)+$",
               r"re:^([^a]+)+$", r"re:^(q|qq)+$", r"re:^(go|g|o)+$", r"re:^(abc|a|bc)+$",
               "re:^(\u00e9+)+$", r"re:^((z*)*)*b$", r"re:^(-+_*)+$", r"re:([xz_]+c?)+\.exe$",
               r"re:(q|q_|_)+q$",
               r"re:^.{12}((b+)+)+$", "re:^" + "(" * 25 + "b+" + ")+" * 25 + "$")


def _too_slow(text):
    try:
        parse_matcher(text, KIND_PROCESS, "fields.target")
    except ValueError as exc:
        return "too slow" in str(exc).lower() or "za wolne" in str(exc).lower()
    return False


@pytest.mark.parametrize("text", OWN_LETTERS)
def test_a_pattern_that_explodes_only_on_its_own_characters_is_refused(text):
    """The ladder asked about digits and the letter "a": these passed it, and the first one
    then ran for over 4 s on a process name of thirty b's (old review R01)."""
    check(f"{ascii(text)}: refused as too slow", _too_slow(text))


def test_without_its_own_characters_the_ladder_lets_them_through(monkeypatch):
    from beantester import matchers
    monkeypatch.setattr(matchers, "_own_units", lambda pattern: ((), ""))
    let_through = [text for text in OWN_LETTERS if not _too_slow(text + "(?#canary)")]
    check("the test above measures the pattern's own characters", len(let_through) >= 6,
          f"({len(let_through)} of {len(OWN_LETTERS)})")


def _longest_single_search(monkeypatch, factor, late=0, every=1, first=0):
    """The ladder over a pattern whose time grows ``factor`` times with every character past
    the ``late`` first ones, and only when the length is ``first`` past a multiple of
    ``every`` - on a clock of its own: a real one that runs away would hang the test, not
    fail it."""
    from beantester import matchers
    clock, spent = [0.0], []

    class Pattern:
        pattern = "[xz_]b"

        def search(self, probe):
            grown = max(len(probe) - 1 - late, 0) if len(probe) % every == first else 0
            spent.append(3e-7 + 3e-8 * factor ** grown)
            clock[0] += spent[-1]

    with monkeypatch.context() as patched:
        patched.setattr(matchers.time, "perf_counter", lambda: clock[0])
        refused = matchers._blows_the_budget(Pattern())
    check(f"x{factor}: refused", refused or every > 1)
    return max(spent)


@pytest.mark.parametrize("factor", [1.7, 2, 3, 5, 9, 20, 60])
def test_no_single_search_of_the_ladder_runs_away_itself(factor, monkeypatch):
    """It is judged on a keystroke, and a search cannot be interrupted: rungs at fixed
    lengths took 27 s to refuse ``([xz_]+c?)+\\.exe$``."""
    longest = _longest_single_search(monkeypatch, factor)
    check(f"x{factor}: the longest search is short", longest < 0.5, f"({longest:.3f} s)")


@pytest.mark.parametrize("factor", [1.7, 2, 3, 4])
def test_nor_when_the_pattern_begins_to_run_away_late_or_on_some_lengths_only(factor, monkeypatch):
    """``^.{12}(b+)+$``, and ``(q|q_|_)+q$``: at once on "q_q", never on "q_q_"."""
    for late in (0, 5, 12, 20):
        for every, first in ((1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (3, 2)):
            longest = _longest_single_search(monkeypatch, factor, late, every, first)
            check(f"x{factor}, from {late}, every {every}+{first}: the longest search is short",
                  longest < 1, f"({longest:.3f} s)")


def test_a_ladder_that_skips_the_short_lengths_is_noticed(monkeypatch):
    from beantester import matchers
    monkeypatch.setattr(matchers, "_EVERY_LENGTH_TO", 1)
    monkeypatch.setattr(matchers, "_STEP", 6)
    longest = _longest_single_search(monkeypatch, 20)
    check("the test above measures the distance between rungs", longest > 0.5, f"({longest:.3f} s)")


@pytest.mark.parametrize("text", [
    r"re:^\w+[-_ ]?\w+[-_ ]?\w+$", r"re:.*a.*b.*c.*d", r"re:.*.*host.*\.exe$", r"re:^([a-z]+\.)*exe$",
    r"re:^(?:[a-z0-9]+[ ._-])*[a-z0-9]+\.exe$", r"re:^(svc|svchost|s)+\.exe$",
    "re:the quick brown fox jumps over the lazy dog 0123456789", r"re:^my app \(x64\)\.exe$"])
def test_a_pattern_heavy_in_its_own_characters_is_still_accepted(text):
    check(f"{text}: accepted", parse_matcher(text, KIND_PROCESS, "fields.target") is not None)


def test_a_pattern_the_parser_cannot_build_is_a_value_error_on_every_kind():
    """`re` raises more than ``re.error``, and every caller catches only ValueError.

    MEASURED 2026-09-28 before the fix: `a{99999999999}` raised OverflowError and a
    few thousand nested groups RecursionError, straight out of `parse_matcher` -
    `--dry-run` exited 1 instead of CONFIG, the expression tester raised although
    it promises never to, and the Control page raised on every keystroke.
    """
    from beantester import matchers
    deep = "re:" + "(" * 2000 + "a" + ")" * 2000
    for text in ("re:a{99999999999}", deep):
        for kind in (KIND_INT, KIND_IP, KIND_PROCESS):
            with pytest.raises(ValueError) as caught:
                parse_matcher(text, kind, "fields.target")
            said = matchers._err("errors.regex_too_big", "fields.target", text)
            check(f"{text[:20]} ({kind}): the ordinary 'not a valid regular "
                  "expression' error, with its reason", str(caught.value) == str(said),
                  f"({str(caught.value)[:90]!r})")


def test_a_refused_pattern_says_why_and_the_comma_hint_only_where_a_comma_cut_it():
    """UX audit 2026-11-13 (UX-GUI-009): "re:^fire(" was told to escape a comma it
    did not have. The reason is the one ``re`` gave; the comma hint is for a pattern
    a comma cut in two - one that compiles with the comma after it put back. A
    broken pattern before another term keeps its own reason."""
    from beantester import matchers
    cases = [("re:^fire(", "re:^fire(", "errors.regex_unclosed_group"),
             ("re:a)", "re:a)", "errors.regex_extra_paren"),
             ("re:[abc", "re:[abc", "errors.regex_unclosed_set"),
             ("re:*a", "re:*a", "errors.regex_nothing_to_repeat"),
             ("re:a**", "re:a**", "errors.regex_multiple_repeat"),
             ("re:[z-a]", "re:[z-a]", "errors.regex_bad_range"),
             ("re:", "re:", "errors.bad_regex"),
             ("chrome.exe, re:[x", "re:[x", "errors.regex_unclosed_set"),
             ("re:[x, chrome.exe", "re:[x", "errors.regex_unclosed_set"),
             ("re:^fire(, chrome.exe", "re:^fire(", "errors.regex_unclosed_group"),
             ("re:^(a,b)$", "re:^(a", "errors.bad_filter_regex"),
             ("!re:(a,b,c), chrome.exe", "!re:(a", "errors.bad_filter_regex")]
    for text, term, key in cases:
        with pytest.raises(ValueError) as caught:
            parse_matcher(text, KIND_PROCESS, "fields.target")
        said = str(matchers._err(key, "fields.target", term))
        check(f"{text!r}: {key}", str(caught.value) == said, f"({str(caught.value)!r})")


def test_an_accepted_pattern_is_not_judged_again(monkeypatch):
    """Validated by the form, refused by "Apply" a moment later (report P3-13).

    The judgement is a wall clock, so one text could get two answers - MEASURED:
    a pattern near the budget was refused 20 times in 40. Apply compiled it again,
    and a refusal there used to switch the field off. Now an accepted pattern stays
    accepted for the life of the process, while a refusal is not remembered, so one
    unlucky run cannot stick either.
    """
    from beantester import matchers
    getattr(matchers._accepted_regex, "cache_clear", lambda: None)()
    judged = []
    real = matchers._blows_the_budget
    monkeypatch.setattr(matchers, "_blows_the_budget",
                        lambda rx: judged.append(rx.pattern) or real(rx))
    good = r"re:^r4-accepted-once\d+$"
    _proc(good)
    _proc(good)
    check("an accepted pattern is timed once, then remembered",
          judged == [r"^r4-accepted-once\d+$"], f"({judged})")

    # From here the judge refuses EVERYTHING.
    judged.clear()
    monkeypatch.setattr(matchers, "_blows_the_budget",
                        lambda rx: judged.append(rx.pattern) or True)
    _proc(good)
    check("what was accepted is still accepted, without a second trial", judged == [],
          f"({judged})")
    for _ in range(2):
        with pytest.raises(ValueError):
            _proc(r"re:^r4-refused\d+$")
    check("a refusal is judged afresh each time (two runs per trial, two trials)",
          judged.count(r"^r4-refused\d+$") == 4, f"({judged})")


@pytest.mark.parametrize("text", ["{}", ">{}", "1-{}", "!{}", "80,{}"])
def test_a_number_of_any_length_is_answered_in_our_words(text):
    """Python reads 4300 digits and refuses the next one in words for a programmer."""
    huge = "9" * 5000
    with pytest.raises(ValueError) as refused:
        _port(text.format(huge))
    assert "int_max_str_digits" not in str(refused.value) and "65535" in str(refused.value)
    assert _proc(text.format(huge)) is not None, "a process has no such number, and saying so is no mistake"


@pytest.mark.parametrize("zero", ["0", chr(0x0660)])
def test_zeros_in_front_change_no_number(zero):
    for count in (0, 1, 39, 5000):
        assert _port(zero * count + "80").matches(80), count
    assert whole("9" * 40) == int("9" * 40)


def test_refusing_a_slow_pattern_changes_nothing_about_a_good_one():
    """The regression a speed guard can cause: matching quietly narrowing.

    A check that runs the pattern before handing it over could leave it consumed,
    recompiled differently, or anchored somewhere it was not. So this asserts the
    BEHAVIOUR of an accepted regex, not that parsing returned an object.
    """
    m = _proc(r"re:^chrome")
    check("regex still matches what it should", m.matches(1, "chrome.exe"))
    check("regex still rejects what it should not", not m.matches(1, "notchrome.exe"))
    ip = _ip(r"re:^10\.0\.")
    check("ip regex still matches", ip.matches("10.0.0.1"))
    check("ip regex still misses", not ip.matches("10.1.0.1"))
