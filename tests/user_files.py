"""Point every file the app writes for the USER at a throwaway directory.

One place, two callers: ``gui_harness.run_gui`` (which builds an App per test in a
subprocess) and ``smoke_gui.py``. It used to live only in the harness, so the smoke
script - run by ``tests/test_gui_smoke.py`` and by CI - wrote the developer's real
``bean_network_tester_ui.json`` and a ``crashes/`` folder into the repository root
on every test run. Both are git-ignored, so nothing ever showed it: running the
suite quietly reset the remembered window geometry, language and sort order.

Call it BEFORE the App is built - the stores read their path at construction.
"""
import atexit
import os
import shutil
import sys
import tempfile


def redirect_to_temp(directory=None):
    """Send UI state, profiles, the crash log and the AI assistants' window channel
    to ``directory`` (a temp dir).

    Returns the directory, so a caller can assert against it. One made here is removed
    when this interpreter exits (``smoke_gui.py``): nobody else knows its name, and one
    per run piled up in the temporary folder (339 of them on 2026-11-04). One the caller
    passes is the caller's to remove - the GUI harness passes its own, because a child
    it kills at the timeout runs no exit handler.
    """
    if directory is None:
        directory = tempfile.mkdtemp(prefix="bnt-test-")
        atexit.register(shutil.rmtree, directory, ignore_errors=True)

    import beantester.gui.ui_state as ui_state
    import beantester.gui.profiles as profiles
    from beantester import crashlog, paths

    # The window channel for AI assistants (``beantester/localchannel``) is found
    # through a file in the data folder (Windows) and a socket in the runtime folder
    # (Linux). A test's window must never offer itself where a real assistant's
    # server would look, nor find a real window open on this machine and step aside.
    os.environ[paths.DATA_DIR_ENV] = directory
    if sys.platform.startswith("linux"):
        runtime = os.path.join(directory, "run")
        os.makedirs(runtime, mode=0o700, exist_ok=True)
        os.chmod(runtime, 0o700)
        os.environ["XDG_RUNTIME_DIR"] = runtime
        # Root's folder too: a run as root (sudo) offers and looks there, not in
        # XDG_RUNTIME_DIR.
        from beantester.localchannel import linux
        linux.ROOT_DIR = os.path.join(directory, "root-run")

    # The stores take their path as a default argument, which is what the App
    # relies on; rebinding the default is what makes an already-imported module
    # follow us without touching production code.
    ui_state.UiStateStore.__init__.__defaults__ = (
        os.path.join(directory, "ui.json"),)
    profiles.ProfileStore.__init__.__defaults__ = (
        os.path.join(directory, "profiles.json"),)
    crashlog.user_data_dir = lambda: directory
    return directory
