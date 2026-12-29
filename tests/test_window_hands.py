"""The new window under random hands (``window_hands.py``): no order of presses, typed text, pages, menus,
dialogs, sizes, START and STOP may raise, make Qt complain or reach the network.

The seeds are fixed, so a pull request walks the same way every time; the weekly run adds seeds.
"""
import os
import socket

import pytest
import window_rig as rig
from fuzzing import DEPTH

rig.needs_qt()

from window_hands import Hands  # noqa: E402

pytestmark = pytest.mark.hypothesis         # what the weekly run selects its tests by

STEPS = 250


def shipped():
    """Every file a hand may open, and when it was written: hands that save must never save over one. Only what
    the repository ships: another test may write its own numbers beside it at this very moment."""
    names = ["README.md", *(os.path.join("scenarios", name) for name in os.listdir("scenarios"))]
    return {name: os.stat(name).st_mtime_ns for name in names}


def walk(folder, seed, patch, steps=STEPS, plant=None):
    with rig.shown(folder) as window:
        hands = Hands(window, seed, str(folder), patch)
        if plant is not None:
            plant(window)
        return hands.walk(steps)


@pytest.mark.parametrize("seed", range(1, 1 + 3 * DEPTH))
def test_no_order_of_presses_breaks_the_window(tmp_path, monkeypatch, seed):
    before = shipped()
    assert walk(tmp_path, seed, monkeypatch) == []
    assert shipped() == before


def _breaks(_page):
    raise IndexError("a planted fault")


def _sends(_page):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        line.sendto(b"x", ("192.0.2.1", 9))


def _sends_on_a_line_that_is_open(_page):
    """Connecting a UDP socket sends nothing and is allowed. What is sent through it afterwards is not."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        line.connect(("127.0.0.1", 9))
        line.send(b"x")


def _used_after_its_end(_page):
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    box = QWidget()
    box.setLayout(QHBoxLayout())
    QHBoxLayout(box)                        # Qt says: "which already has a layout"


@pytest.mark.parametrize("fault, said", [(_breaks, "IndexError"), (_sends, "tried to send to the network"),
                                         (_sends_on_a_line_that_is_open, "tried to send to the network"),
                                         (_used_after_its_end, "Qt: QLayout")])
def test_what_is_broken_is_found(tmp_path, monkeypatch, fault, said):
    found = walk(tmp_path, 1, monkeypatch, 60, lambda window: window.program.moved.connect(lambda: fault(None)))
    assert any(said in one for one in found), found
