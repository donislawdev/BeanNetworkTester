"""Being told to stop: SIGTERM, Ctrl+Break and a closed console window.

``install`` makes each of them raise ``Terminated`` once, on the main thread, so the run ends
its normal way - the summary, the repro report, the driver unloaded - with an exit code of
its own. ``close_gate`` makes the rest of them silent while it does, and ``restore`` puts the
old handlers back.
"""
import _thread
import threading

from . import crashlog, winenv


class Terminated(BaseException):
    """SIGTERM / Ctrl+Break / console window closed - the job was cancelled, stop cleanly.

    A BaseException, like KeyboardInterrupt and for the same reason (external
    review P2-24): as an Exception it was caught by every ``except Exception`` on
    its way. Raised inside ``engine.start`` it became "cannot start the capture: "
    with exit 1 and the engine left running; inside ``start_scenario``, "scenario
    error: " with exit 4. ``label`` is what the log calls the signal.
    """

    def __init__(self, label="SIGTERM"):
        super().__init__(label)
        self.label = label


# What the log calls each signal. Ctrl+Break arrives as SIGBREAK, and calling it
# "SIGTERM" sent the reader looking for a job runner that never sent one.
_LABELS = {"SIGTERM": "SIGTERM", "SIGBREAK": "Ctrl+Break"}

# Open while a signal may still interrupt the run. A list and not an Event: the
# handler runs on the main thread between two bytecodes - possibly inside the
# very code that closes the gate - so it must not take a lock. None while the
# handlers are being installed: a signal then is held, not dropped.
_gate = [False]
# The label of the signal held while the handlers were being installed.
_held = [None]

# Closing the console window: Windows sends CTRL_CLOSE_EVENT (wincon.h), and
# the console handler below hands it to the main thread as a SIGBREAK, named
# by this label - set on the handler's thread just before, read by the signal
# handler on the main one. A list, like the gate: one write, one read, no lock.
_CTRL_CLOSE_EVENT = 2
_CONSOLE_CLOSED = "console window closed"
_console_label = [None]
# The handler is registered once per process and never removed (removing it
# while it runs blocks - see winenv.add_console_ctrl_handler), so it asks this
# whether a run is there to end: set by install, cleared first
# thing by restore. Outside a run it answers False and the
# close goes the way it always went.
_console_active = [False]
_console_token = [None]
# How long the console handler holds the process open: longer than Windows
# waits (SPI_GETHUNGAPPTIMEOUT, 5 s by default). The process then ends by the
# main thread's own exit, with its exit code, or by Windows at its timeout -
# never because the handler returned, which ends it on the spot.
_CONSOLE_HOLD_S = 30.0
_interrupt_main = _thread.interrupt_main


def _hold_the_process(seconds):
    threading.Event().wait(seconds)


def _on_console_event(ctrl_type):
    """The console control handler, on a thread Windows creates for it.

    Closing the console window ended the run on the spot (external review
    P2-20, measured): the C runtime turns CTRL_CLOSE_EVENT into SIGBREAK and
    answers TRUE, and Windows ends the process as soon as a handler returns -
    so no Python handler and no ``finally`` ran. Exit 0xC000013A, no summary, no
    repro report, and after a real capture the WinDivert driver stayed loaded.
    The close goes to the main thread now, as the SIGBREAK it already handles,
    and this holds the process open while the run ends its normal way: 143.

    It touches neither the gate nor a lock, since the main thread may be
    anywhere. Everything else goes on to the C runtime: Ctrl+C and Ctrl+Break as
    before, and logoff and shutdown, which Windows does not send to a process
    with user32 loaded (this one has it) and which must not end a run under a
    service if they ever come.
    """
    # Accepted race (review of #240): a close that passes this check just as the
    # run puts its handlers back finds SIGBREAK no longer ours. interrupt_main
    # then does nothing (or Python notes "Signal ignored due to race condition"),
    # the hold lasts until the main thread exits with its own code, and the
    # cleanup has already run by then.
    if ctrl_type != _CTRL_CLOSE_EVENT or not _console_active[0]:
        return False
    import signal
    _console_label[0] = _CONSOLE_CLOSED
    _interrupt_main(signal.SIGBREAK)
    _hold_the_process(_CONSOLE_HOLD_S)
    return True


def close_gate():
    """From here a SIGTERM or Ctrl+Break is ignored: the run is already ending."""
    _gate[0] = False


def _open_gate():
    """From here a SIGTERM or Ctrl+Break ends the run - and so does one that came
    while the handlers were being installed. That one used to be dropped: the
    handler was in place, the gate not yet open, and a job cancelled in its first
    moment went on to run its session. Opened before the held signal is read, so
    a signal between the two lines finds the gate open and raises by itself."""
    _gate[0] = True
    held = _held[0]
    if held is not None:
        _gate[0] = False
        raise Terminated(held)


def install(previous):
    """Make SIGTERM (CI cancellation, docker stop), Ctrl+Break and closing the
    console window a clean, coded shutdown. Fills ``previous`` for
    ``restore`` and opens the gate as its last step.

    The handler raises ONCE, and not at all after ``close_gate``. A
    second signal during the cleanup - the engine stopping, the summary, the
    driver unloading - used to cut that cleanup short, and the driver stayed
    loaded (external review P2-24). The first signal is what the exit code
    reports. Ctrl+C is not routed here: a second one still forces the matter.

    The caller owns ``previous`` and calls this inside its ``try``, so an
    installation stopped half way - by a Ctrl+C, say - still has what it replaced
    put back. Each old handler is recorded BEFORE it is replaced, not taken from
    what ``signal.signal`` returns: an interruption on the bytecode after that
    call would have lost it.
    """
    import signal

    labels = {getattr(signal, name): label for name, label in _LABELS.items()
              if hasattr(signal, name)}
    breaks = getattr(signal, "SIGBREAK", None)

    def handler(signum, _frame):
        label = labels.get(signum, "SIGTERM")
        if signum == breaks and _console_label[0]:   # see _on_console_event
            label = _console_label[0]
        if _gate[0] is None:          # still installing: held for the gate
            _held[0] = _held[0] or label
            return
        if not _gate[0]:
            return
        _gate[0] = False
        raise Terminated(label)

    _console_active[0] = False
    _console_label[0] = None
    _held[0] = None
    _gate[0] = None
    for sig in labels:
        try:
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, handler)
        except (ValueError, OSError) as _exc:
            previous.pop(sig, None)          # not replaced: nothing to put back
            crashlog.note(_exc, "cli")
    # A closed console reaches the run as SIGBREAK, so only when that is ours.
    if breaks in previous:
        if _console_token[0] is None:
            _console_token[0] = winenv.add_console_ctrl_handler(_on_console_event)
        _console_active[0] = True
    _open_gate()


def restore(previous):
    """Put back the handlers ``install`` replaced."""
    import signal
    # The console's first: a close from here on must not be handed to a
    # SIGBREAK handler that is about to stop being ours.
    _console_active[0] = False
    # Left installed, the handler outlived the run with the gate closed, and a
    # process that ran the CLI in-process (the test suite) ignored SIGTERM.
    close_gate()
    for sig, old in previous.items():
        if old is None:                      # installed outside Python: leave it
            continue
        try:
            signal.signal(sig, old)
        except (ValueError, OSError) as _exc:
            crashlog.note(_exc, "cli")
