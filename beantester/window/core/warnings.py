"""What a person must know whatever page they look at, in the order of weight.

Each is a sentence in ``lang/``. They are read from the program anew on every tick, so none can stay after
its reason went away.
"""
from ... import capture_backend, crashlog, driverwait
from ...gui import assistant_link, session_repro
from ...gui.banners import reach_text
from ...i18n import T
from ...matchers import split_terms
from ..words import sentences
from . import questions
from .notify import Notifier

# The first counter above zero is named. What the person can act on comes first: a lower latency or rate
# frees the queue. Then what an overloaded Linux driver did, which Windows does not have. A packet the
# system refused last.
ENGINE = (("drop_overflow", "win.warn.overflow"), ("kernel_bypassed", "win.warn.bypassed"),
          ("driver_dropped", "win.warn.driver_dropped"))
SEND = (("drop_send", "warn.send_failed"),)

# The program did not keep up. Both ways to give it less to do: (the words of the button, the page, the card on it).
LESS_WORK = (("win.card.traffic", "simulation", "traffic"), ("win.name.narrow_filter", "settings", "narrow_filter"))
WAYS = {"engine": LESS_WORK, "driver": LESS_WORK}

# The bar at the top says this one on every page, in the same colour. As a banner, which takes room from the page, it
# stands only where a person can answer it.
ONLY_ON = {"reach": "simulation"}

# These say that the session affects nothing yet, whatever its settings are.
NOBODY = ("target", "call", "unused")


class Warnings:
    def __init__(self, program):
        self.program = program
        self.now = ()                   # ((id, kind, words), ...)
        self._closed = set()            # put away by a person, until its reason is gone and comes back
        self.changed = Notifier()       # ()

    def look(self):
        true = [(name, kind, sentences(words, T("win.warn.less_work")) if name in WAYS else words)
                for name, kind, words in self._read() if words]
        self._closed &= {name for name, _kind, _words in true}
        found = tuple(one for one in true if one[0] not in self._closed)
        if found != self.now:
            self.now = found
            self.changed.emit()

    def close(self, name):
        self._closed.add(name)
        self.look()

    def on(self, page):
        """The ones to show above this page."""
        return tuple(one for one in self.now if ONLY_ON.get(one[0], page) == page)

    @property
    def everything(self):
        """Is every program affected, and nobody said that this is what they want?"""
        return any(name == "reach" for name, _kind, _words in self.now)

    @property
    def idle(self):
        """Does a session run that has nothing to affect yet?"""
        return any(name in NOBODY for name, _kind, _words in self.now)

    def _read(self):
        program, session = self.program, self.program.session
        yield "fault", "bad", session.fault
        if not program.may_capture:
            yield "rights", "warn", T(capture_backend.current().rights_banner())
        stats = program.samples.stats
        for name, counted in (("engine", ENGINE), ("send", SEND)):
            said = next((T(words) for key, words in counted if stats.get(key, 0) > 0), "")
            yield name, "bad", said
        # A driver that counts what it lost says it above. WinDivert does not count, so its wait is the only sign there is.
        yield "driver", "warn", T("win.warn.driver_wait") if not capture_backend.current().counts_overload \
            and stats.get("driver_wait_peak_ms", 0) >= driverwait.WARN_MS else ""
        if session.running:
            yield from self._target()
            met = session.engine.call_parts_met()       # None: no part of a call was chosen
            yield "call", "warn", T("win.warn.no_part") if met is False else ""
            matched = getattr(session.engine.targeting(), "matched", True)
            yield "unused", "warn", T("win.warn.no_traffic", whose=self._whose()) \
                if matched and met is not False and session.unused else ""
        yield "reach", "warn", T("win.warn.everything") if reach_text(
            session.running, session_repro.settings_of(program.app)) else ""
        yield "assistant", "info", T("warn.assistant_test") if assistant_link.test_running(program.app) else ""

    def _whose(self):
        """The traffic the session is aimed at now. A step of a scenario may have aimed it elsewhere."""
        targeting = self.program.session.engine.targeting()
        return T("win.whose.chosen") if targeting is None else questions.whose({"target": targeting.expression})

    def _target(self):
        """A target that matches nothing breaks nothing, and that looks just like a program that held up.

        It follows the ENGINE, not the field: a scenario can change the target too, and what is typed but
        not applied changes nothing yet."""
        session = self.program.session
        targeting = session.engine.targeting()
        names = questions.few(split_terms(session.target if targeting is None else targeting.expression))
        if targeting is None:                   # nothing narrows the session: news only when it was asked to
            yield "wide", "warn", T("win.warn.not_narrow", names=names) if session.target else ""
            return
        if targeting.refreshes == 0:
            if session.engine.is_running():
                return                          # nobody has looked yet: the next tick knows
            with crashlog.quiet("window.warnings"):
                targeting.refresh()
        yield "target", "warn", "" if targeting.matched else T("win.warn.no_program", names=names)
