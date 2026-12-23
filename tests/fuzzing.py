"""How hard the random-input tests look, in one place, and the inputs they share.

A pull request and the weekly run ask two different questions of the same tests:

* **on a pull request** Hypothesis repeats the SAME inputs every time (its own ``ci``
  profile sets ``derandomize``), so a change never goes red over an input it has
  nothing to do with;
* **in the weekly run** ``BEAN_FUZZ_DEPTH`` multiplies the number of inputs and turns the
  randomness back on (the ``fuzz`` job in ``ci.yml``). Without that second half the
  longer run would look at the same first inputs every Monday.

An input the weekly run finds becomes an ordinary test with that input written out:
the database Hypothesis keeps is local to one machine.
"""
import os

import pytest
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

DEPTH = max(1, int(os.environ.get("BEAN_FUZZ_DEPTH") or 1))


def inputs(count, **more):
    """``@settings`` of a random-input test: ``count`` inputs, times BEAN_FUZZ_DEPTH."""
    if DEPTH > 1:
        more.update(derandomize=False, print_blob=True)
    return settings(max_examples=count * DEPTH, deadline=None,
                    suppress_health_check=list(HealthCheck), **more)


def finds(prop, count=300, raises=AssertionError, **strategies):
    """``prop`` goes red for some random input - the canary of a random-input test.

    Called with a fault planted in the code ``prop`` checks. The inputs are the same on
    every run, so a canary cannot pass one day and fail the next.
    """
    @settings(max_examples=count, deadline=None, database=None, derandomize=True,
              phases=[Phase.generate], report_multiple_bugs=False,
              suppress_health_check=list(HealthCheck))
    @given(**strategies)
    def run(**drawn):
        prop(**drawn)

    with pytest.raises(raises):
        run()


# -- any JSON at all ------------------------------------------------------------ #
# Half of the values come from here: each has got past a reader somewhere that expected a
# number, a name or a choice (a list does not hash, 10 ** 400 is OverflowError and not
# ValueError, "nan" is a number to float()), and among random ones each comes up too rarely.
ODD = [None, True, False, 0, -1, 1e308, 5e-324, 10 ** 400, -10 ** 400, "", "  ", "0", "-1", "1e400",
       "nan", "inf", "true", "80,443", "re:[", "x" * 300, [], {}, [None], [[1]], {"col": 3}]
json_values = st.sampled_from(ODD) | st.recursive(
    st.none() | st.booleans() | st.integers() | st.integers(-5, 70000)
    | st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=12),
    lambda inner: st.lists(inner, max_size=4)
    | st.dictionaries(st.text(max_size=8), inner, max_size=4), max_leaves=8)

# -- addresses, ports, names and the expressions made of them -------------------- #
octet = st.integers(0, 255)
port = st.integers(0, 65535)
ipv4_text = st.tuples(octet, octet, octet, octet).map(lambda t: ".".join(map(str, t)))
ipv6_text = st.ip_addresses(v=6).map(str)

port_term = st.one_of(
    port.map(str), st.tuples(port, port).map(lambda p: f"{min(p)}-{max(p)}"),
    st.tuples(st.sampled_from([">", "<", ">=", "<="]), port).map(lambda t: f"{t[0]}{t[1]}"),
    port.map(lambda p: f"!{p}"), port.map(lambda p: f"{str(p)[:2]}*"),
    st.sampled_from(["re:^44", "re:4{2}3", "re:(80|443)", "*"]))
ip_term = st.one_of(
    ipv4_text, ipv6_text, ipv4_text.map(lambda a: "!" + a),
    st.tuples(ipv4_text, st.integers(0, 32)).map(lambda t: f"{t[0]}/{t[1]}"),
    st.tuples(ipv6_text, st.integers(0, 128)).map(lambda t: f"{t[0]}/{t[1]}"),
    st.tuples(octet, octet).map(lambda t: f"{t[0]}.{t[1]}.*"),
    st.sampled_from(["re:^10", "::1", "192.168.0.0-192.168.0.9"]))
name_term = st.one_of(
    st.text(alphabet="abcXYZ019 ._-+()[]&^%$#@!~'={}`", min_size=1, max_size=14),
    st.sampled_from(["chrome.exe", "!chrome.exe", "re:^edge", "chr*", "1234", 're:a"b',
                     "re:a\\d{2}$", "-x.exe", "--loss", "C:\\a b\\c.exe", "a\\"]))


def expression(term):
    """One to four terms with commas between them, as a person types them."""
    return st.lists(term, min_size=1, max_size=4).map(",".join)


schedule = st.lists(
    st.tuples(st.floats(0.01, 1000), st.integers(0, 10 ** 6), st.integers(0, 10 ** 6))
    .map(lambda t: f"{t[0]}:{t[1]}:{t[2]}"), min_size=1, max_size=3).map(",".join)


# -- the settings of a session, from the field registry --------------------------- #
def _value_of(field):
    from beantester import fields as F
    from beantester.filters import CLI_FILTERS
    if field.kind == F.NUMBER:
        low, high = field.bounds
        return st.one_of(st.floats(low, high), st.integers(int(low), int(high)),
                         st.sampled_from([low, high, (low + high) / 3]),
                         st.floats(low, min(high, 1.0)))
    simple = {F.BOOL: st.booleans(), F.SEED: st.integers(-1, 2 ** 63),
              F.CHOICE: st.sampled_from(sorted(CLI_FILTERS)), F.SCHEDULE: schedule}
    if field.kind in simple:
        return simple[field.kind]
    return expression({"int": port_term, "ip": ip_term}.get(field.expr_kind, name_term))


def session_fields():
    """The fields a command, a config file and a scenario can carry."""
    from beantester.fields import FIELD_DEFS
    return [f for f in FIELD_DEFS if f.cli and not f.ui_only]


some_settings = st.deferred(lambda: st.fixed_dictionaries(
    {}, optional={f.key: _value_of(f) for f in session_fields()}))


# -- damage ----------------------------------------------------------------------- #
@st.composite
def damaged(draw, good):
    """One of the byte strings in ``good`` with up to six bytes changed, and perhaps cut."""
    raw = bytearray(draw(st.sampled_from(good)))
    for _ in range(draw(st.integers(0, 6))):
        if raw:
            raw[draw(st.integers(0, len(raw) - 1))] = draw(octet)
    if draw(st.booleans()):
        raw = raw[:draw(st.integers(0, len(raw)))]
    return bytes(raw)
