"""The whole window under random hands (``tests/window_monkey.py``).

The field tests press one thing and check its effect. This one checks what nobody listed:
that no order of presses, typed text, pages, dialogs, START and STOP makes a command raise,
ends a thread or leaves an entry in the crash log. It found the row limit of ``1e400`` that
stopped the connections table from refreshing.

The seeds are fixed, so a pull request walks the same way every time; the weekly run adds
seeds (``fuzzing.DEPTH``).
"""
import pytest

from fuzzing import DEPTH
from gui_harness import run_gui
from window_monkey import NOWHERE

pytestmark = pytest.mark.hypothesis         # what the weekly run selects its tests by

STEPS = 800
WALK = """
    import tempfile, shutil
    import window_monkey
    folder = tempfile.mkdtemp(prefix="bnt-monkey-")
    try:
        getattr(window_monkey, %r)(root)
        found = window_monkey.Monkey(app, root, %d, folder).run(%d)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert not found, "\\n    ".join(["random hands broke the window:", *found[:4]])
"""


@pytest.mark.parametrize("seed", range(1, 1 + 3 * DEPTH))
def test_no_order_of_presses_breaks_the_window(seed):
    run_gui(WALK % ("plant_nothing", seed, STEPS), lang="en", allow_faults=(NOWHERE,))


@pytest.mark.parametrize(("planted", "said"), [
    ("plant_broken_buttons", "IndexError"), ("plant_broken_export", "IndexError"),
    ("plant_sending_buttons", "tried to send to the network"),
    ("plant_resetting_buttons", "tried to reset a connection")])
def test_what_is_broken_is_found(planted, said):
    with pytest.raises(AssertionError, match="random hands broke the window(?s:.)*" + said):
        run_gui(WALK % (planted, 1, STEPS), lang="en", allow_faults=(NOWHERE,))
