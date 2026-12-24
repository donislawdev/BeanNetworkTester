"""``beantester/neighbours.py`` and ``beantester/makers.py``: who is at an address of this
network, and who made it. The Windows walk runs here over a table built in memory, the
Linux one over the kernel's own message layout, so both are read on every system."""
import ctypes
import struct
import sys

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import makers, neighbours, rtnetlink
from beantester.neighbours import ABSENT, KNOWN, MET, Neighbour
from fakes import check
from fuzzing import finds, inputs


# -- Windows --------------------------------------------------------------------------- #
class FakeTable:
    """iphlpapi's two calls over ``(adapter, address, MAC bytes, state)`` rows."""

    def __init__(self, *rows, count=None, code=0):
        data = struct.pack("<Q", len(rows) if count is None else count)
        for index, address, mac, state in rows:
            row = neighbours._Row(index=index, mac_length=len(mac), state=state)
            row.address[4:8] = bytes(map(int, address.split(".")))
            row.mac[:len(mac)] = mac
            data += bytes(row)
        self._data, self.code, self.freed = ctypes.create_string_buffer(data), code, 0

    def GetIpNetTable2(self, family, table):
        check("only IPv4 is asked for", family == neighbours.AF_INET)
        table._obj.value = 0 if self.code else ctypes.addressof(self._data)
        return self.code

    def FreeMibTable(self, _table):
        self.freed += 1


MAC = bytes.fromhex("0003930a0b0c")


def test_a_windows_row_is_88_bytes():
    """The size Learn's MIB_IPNET_ROW2 has: one field off and every row after the first
    is read from the middle of another."""
    check("the row", ctypes.sizeof(neighbours._Row) == 88, f"({ctypes.sizeof(neighbours._Row)})")


def test_the_windows_table_is_read_by_adapter_and_freed():
    table = FakeTable((7, "192.0.2.1", MAC, 5), (7, "192.0.2.2", MAC, 4), (7, "192.0.2.3", b"", 0),
                      (9, "192.0.2.4", MAC, 5), (7, "192.0.2.5", bytes(6), 6), (7, "192.0.2.6", MAC, 77))
    read = neighbours.read(7, neighbours._Windows(table))
    check("the adapter's rows, each with what its state is worth", read == {
        "192.0.2.1": Neighbour(MET, "00-03-93-0A-0B-0C"), "192.0.2.2": Neighbour(KNOWN, "00-03-93-0A-0B-0C"),
        "192.0.2.3": Neighbour(ABSENT), "192.0.2.5": Neighbour(MET),
        "192.0.2.6": Neighbour(ABSENT, "00-03-93-0A-0B-0C")}, f"({read})")
    check("the system's memory is given back", table.freed == 1)


@pytest.mark.parametrize("table", [FakeTable(code=5), FakeTable(count=neighbours.MAX_ROWS + 1)],
                         ids=["the call fails", "an impossible count"])
def test_a_windows_table_that_cannot_be_read_is_an_error(table):
    with pytest.raises(OSError):
        neighbours._Windows(table).rows()


# -- Linux ----------------------------------------------------------------------------- #
def _neighbour_message(index, address, mac, state, family=rtnetlink.LINUX_AF_INET):
    payload = struct.pack("=BBHiHBB", family, 0, 0, index, state, 0, 1)
    for kind, value in ((neighbours.NDA_DST, bytes(map(int, address.split(".")))),
                        (neighbours.NDA_LLADDR, mac)):
        payload += struct.pack("=HH", 4 + len(value), kind) + value + bytes(-len(value) % 4)
    return payload


def test_the_linux_table_is_read_by_adapter(monkeypatch):
    messages = [_neighbour_message(3, "192.0.2.1", MAC, 0x02), _neighbour_message(3, "192.0.2.2", MAC, 0x10),
                _neighbour_message(3, "192.0.2.3", b"", 0x20), _neighbour_message(4, "192.0.2.4", MAC, 0x02),
                _neighbour_message(3, "192.0.2.5", MAC, 0x02, family=10)]
    asked = []

    def dump(kind, body, _talk, _what):
        asked.append((kind, len(body)))
        return messages, 0

    monkeypatch.setattr(rtnetlink, "dump", dump)
    read = neighbours.read(3, neighbours._Linux(talk=None))
    check("the kernel is asked for its neighbours", asked == [(30, 12)], f"({asked})")
    check("reachable, probing and failed read as what they are worth", read == {
        "192.0.2.1": Neighbour(MET, "00-03-93-0A-0B-0C"), "192.0.2.2": Neighbour(KNOWN, "00-03-93-0A-0B-0C"),
        "192.0.2.3": Neighbour(ABSENT)}, f"({read})")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="a live kernel's table")
def test_a_live_linux_kernel_answers():  # pragma: no cover - Linux only
    check("the table of the loopback adapter can be read", isinstance(neighbours.read(1), dict))


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="the live Windows table")
def test_the_live_windows_table_answers():  # pragma: no cover - Windows only
    rows = neighbours._Windows().rows()
    check("every row is an adapter, an address and a neighbour",
          all(index > 0 and address.count(".") == 3 and entry.state in (MET, KNOWN, ABSENT)
              for index, address, entry in rows), f"({rows[:3]})")


def test_a_short_linux_message_is_a_named_error(monkeypatch):
    monkeypatch.setattr(rtnetlink, "dump", lambda *_a: ([b"\x02\x00"], 0))
    with pytest.raises(OSError):
        neighbours._Linux(talk=None).rows()


# -- who made it ------------------------------------------------------------------------- #
LIST = ("Apple|000393|A4B197\n"
        "Big Block Owner|70B3D5\n"
        "Part Owner|70B3D5C\n"
        "Small Part|70B3D5C55\n"
        "Zeta|FFFFF0\n")


@pytest.fixture
def listed(tmp_path):
    path = tmp_path / "makers.txt"
    path.write_text(LIST, encoding="utf-8", newline="\n")
    return str(path)


def test_the_longest_block_names_the_maker(listed):
    asked = {"00-03-93-0A-0B-0C": "Apple", "A4-B1-97-00-00-01": "Apple", "70-B3-D5-11-22-33": "Big Block Owner",
             "70-B3-D5-C1-22-33": "Part Owner", "70-B3-D5-C5-52-33": "Small Part"}
    found = makers.names([*asked, "00-11-22-33-44-55", ""], listed)
    check("each by its longest prefix, an unknown one not at all", found == asked, f"({found})")


def test_an_address_the_device_made_up_names_nobody(listed):
    """FF-FF-F0 is in the list above, and the second lowest bit of FF says "made up"."""
    check("the bit is read", makers.is_random("DA-A1-19-00-00-01") and makers.is_random("02-00-00-00-00-01")
          and not makers.is_random("00-03-93-0A-0B-0C") and not makers.is_random(""))
    check("and such an address is not looked up", makers.names(["FF-FF-F0-00-00-01"], listed) == {})


def test_a_missing_list_names_nobody_and_is_noted(monkeypatch, tmp_path):
    noted = []
    monkeypatch.setattr(makers.crashlog, "note", lambda exc, area: noted.append(area))
    check("no name", makers.names(["00-03-93-0A-0B-0C"], str(tmp_path / "none.txt")) == {})
    check("and a note of why", noted == ["makers"], f"({noted})")


def any_list_names_or_not(data, tmp_path_factory):
    path = tmp_path_factory.mktemp("makers") / "makers.txt"
    path.write_bytes(data)
    found = makers.names(["00-03-93-0A-0B-0C"], str(path))
    assert set(found) <= {"00-03-93-0A-0B-0C"} and all(isinstance(name, str) for name in found.values())


@inputs(100)
@given(data=st.binary(max_size=60) | st.text(alphabet="|0039 3AB\n", max_size=60).map(str.encode))
def test_a_damaged_list_never_raises(data, tmp_path_factory):
    any_list_names_or_not(data, tmp_path_factory)


def test_a_reader_that_trusts_the_list_is_noticed(monkeypatch, tmp_path_factory):
    monkeypatch.setattr(makers, "_maker", lambda data, _digits: data.decode("utf-8"))
    finds(lambda data: any_list_names_or_not(data, tmp_path_factory), raises=UnicodeDecodeError,
          data=st.binary(max_size=60))


def test_the_list_in_the_program_is_whole():
    """The file the program ships, read the way a scan reads it. One maker with a 24-bit
    block, one with a 28-bit and one with a 36-bit block, taken from IEEE's lists."""
    found = makers.names(["00-03-93-00-00-01", "B8-27-EB-00-00-01", "6C-DF-FB-60-00-01", "70-B3-D5-B1-A0-01"])
    check("Apple and the Raspberry Pi are known", found["00-03-93-00-00-01"] == "Apple"
          and found["B8-27-EB-00-00-01"].startswith("Raspberry Pi"), f"({found})")
    check("and the small blocks", (found.get("6C-DF-FB-60-00-01"), found.get("70-B3-D5-B1-A0-01"))
          == ("AAON", "Aaronia"), f"({found})")
