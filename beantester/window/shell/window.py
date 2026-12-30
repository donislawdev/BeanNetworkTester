"""The window: it draws the program, builds a page the first time it is opened, and refreshes only the
page on screen, and only while something changes by itself.

The program behind it (``core/state.py``) lives on when everything drawn is put away and built again:
the scale, the letters or the language changed. Nobody loses anything.
"""
import ctypes
import importlib

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from ... import appinfo, crashlog, winenv
from ...gui import global_shortcuts
from ...i18n import T
from ..core import files
from ..core.desk import Desk
from ..core.help import opened as help_of
from ..core.pages import FOOTER, LINKS, LISTED, PAGES, PLACES, place_of
from ..core.prefs import NORMAL, SCALES
from ..core.state import CLOCK_WINDOW, FOLDED_RAIL, TICK_MS
from ..look.theme import theme
from ..widgets.floating import inside, main_room, room_at
from ..widgets.ask import Explain
from ..widgets.base import px
from ..widgets.buttons import Sign
from .clock import ClockWindow
from .desk import WindowDesk
from .frame import Notices, PageFrame
from .keymap import Keymap
from .log_panel import LogPanel
from .rail import Rail
from .screens import Screens
from .session_bar import SessionBar

HIDDEN_MS = 1000                # minimised: only the history of the speed is kept going
PLACE = "main_window"
EDGE = 40                       # dots of a screen a window leaves free
CAPTION_COLOR = 35              # DWMWA_CAPTION_COLOR: the bar with the title, on Windows 11


def under_title(room):
    """Where the inside of a window can stand on a screen: the system puts the title above it."""
    return room.adjusted(0, EDGE, 0, 0)


class Window(QMainWindow):
    def __init__(self, program, icon, icon_running):
        super().__init__()
        self.program, self.icons = program, (icon, icon_running)
        program.desk = WindowDesk(self, program.settle)
        self.pages, self.kept, self.log_open, self.small, self.focused = {}, {}, False, None, None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        for source, call in ((program.form.changed, lambda keys: self.bar.refresh()),
                             (program.scenario.changed, lambda: self.bar.refresh()),
                             (program.session.changed, self._session_changed),
                             (program.session.marked, self._marked), (program.events.noted, self._noted),
                             (program.warnings.changed, self._warned),
                             (program.log.changed, lambda: self.log.refresh()),
                             (program.moved, self._go), (program.unarranged, self._as_at_first),
                             (program.tools.changed, self._tools_changed),
                             (program.prefs.changed, self._pref_changed)):
            source.connect(call, stays=True)
        theme.changed.connect(self._dress)
        theme.room_changing.connect(self._put_away)
        theme.room_changed.connect(self._build_again)
        self._build()
        self.keymap = Keymap(self, self._acts())
        self.screens = Screens(self)
        self.screens.changed.connect(self._screens_changed)
        program.settle()                     # what was said before there was a window
        self._least()
        self._place()
        self.winId()                         # before that it has no handle, which is what knows its screen
        self.windowHandle().screenChanged.connect(self._other_screen)
        self._go()
        self._session_changed()
        self.centralWidget().setFocus()      # no ring on anything before a key is pressed

    def _warned(self):
        self.notices.refresh()
        self.bar.refresh()

    def _acts(self):
        program = self.program
        return {"start_stop": lambda: self.bar.main.click(), "apply": program.session.apply,
                "save": lambda: files.save_settings(program), "load": lambda: files.open_settings(program),
                "next_tab": lambda: self._step(1), "prev_tab": lambda: self._step(-1),
                "settings": lambda: program.go("settings"), "countdown_window": program.toggle_clock,
                "mark_bug": program.events.mark, "clear_log": program.log.clear, "help": self.help,
                "find": self.to_search, "log": self.toggle_log, "rail": self.toggle_rail,
                "bigger": lambda: self.zoom(1), "smaller": lambda: self.zoom(-1), "normal": lambda: self.zoom(0),
                "catalogue": lambda: program.go("catalogue")}

    # -- built, put away, built again --------------------------------------------------------------- #
    def _build(self):
        """Everything drawn, new. Pages come when they are opened."""
        program = self.program
        self.rail = Rail(PLACES, FOOTER, program.go_to_place,
                         [(*link, lambda page=link[0]: program.follow(page)) for link in LINKS],
                         program.ui.get(FOLDED_RAIL) is True, self.toggle_rail)
        self.bar, self.notices = SessionBar(program), Notices(program)
        self.stack, self.log = QStackedWidget(), LogPanel(program.log, self.log_open, self.toggle_log)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        for widget in (self.bar, self.notices, self.stack, self.log):
            right.addWidget(widget, 1 if widget is self.stack else 0)
        body = QWidget()
        box = QHBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.rail)
        box.addLayout(right, 1)
        self.setCentralWidget(body)             # Qt deletes the old one

    def _put_away(self):
        """Before the style changes: afterwards the old views are already as long as the new ones."""
        self.focused = self._holder(self.focusWidget())
        for page_id, (view, frame) in self.pages.items():
            self.kept[page_id] = (frame.area.keep(), view.keep() if hasattr(view, "keep") else None)
        program = self.program
        for source in (program.form.changed, program.networks.changed, program.last_programs.changed,
                       program.scenario.changed, program.samples.taken,
                       program.session.changed, program.connections.changed, program.prefs.changed, program.host.changed):
            source.forget_views()
        program.tools.forget_views()
        self.setUpdatesEnabled(False)
        self._put_clock_away()
        self.pages = {}
        self.setCentralWidget(QWidget())        # and Qt has nothing left to dress twice

    def _build_again(self):
        """The same window in another size or language: the page, its scroll, the text in a search, the
        order of a table and the control with the keyboard stay where they were."""
        held = self.focused
        try:
            self._build()
            self._least()
            self._session_changed()
            self._go()
        finally:
            self.setUpdatesEnabled(True)
        same = self._found_again(held)
        if same is None:
            self.centralWidget().setFocus()
            return
        same.setFocus(Qt.FocusReason.OtherFocusReason)
        frame = self.pages[self.program.page][1]
        if frame.isAncestorOf(same):
            QTimer.singleShot(0, same, lambda: frame.area.ensureWidgetVisible(same))

    def _alike(self, at, kind):
        """The controls of one kind on the screen, in one part of the window: the open page, or what is around it."""
        part = (self.pages[self.program.page][1], self.rail, self.bar, self.notices, self.log)[at]
        return [widget for widget in part.findChildren(kind) if widget.isVisibleTo(part)]

    def _holder(self, widget):
        """What to know the control with the keyboard by, when everything is new: its name, and its place among
        the others of its kind, because in another language it has another name."""
        for at in range(5) if widget is not None else ():
            alike = self._alike(at, type(widget))
            if widget in alike:
                return at, type(widget), widget.accessibleName(), alike.index(widget), len(alike)
        return None

    def _found_again(self, held):
        if held is None:
            return None
        at, kind, name, place, count = held
        alike = self._alike(at, kind)
        same = [number for number, widget in enumerate(alike) if name and widget.accessibleName() == name]
        if not same and len(alike) == count:
            same = [place]
        return alike[min(same, key=lambda number: abs(number - place))] if same else None

    def speak_soon(self, code):
        """Asked for by a list of this window: not from inside it, because it is about to be deleted."""
        QTimer.singleShot(0, self, lambda: self.speak(code))

    def speak(self, code):
        """Another language, at once and also while a session runs."""
        if self.program.set_language(code):
            self._put_away()
            theme.write_in(QApplication.instance(), code)
            self._build_again()

    # -- how big and where ---------------------------------------------------------------------------- #
    def _least(self):
        """The least size, never larger than this screen: at 150% a Full HD screen is 1280 x 720 to a
        program. A window that grew past the edge of its screen comes back."""
        room = self.screen().availableGeometry()
        self._no_larger_than(room)
        if self.isVisible() and not self.isMaximized():
            self.move(inside(self.frameGeometry(), room).topLeft())

    def _no_larger_than(self, room):
        self.setMinimumSize(min(px("window_min_width"), room.width()),
                            min(px("window_min_height"), room.height() - EDGE))

    def _other_screen(self, screen):
        """Moved by a person to a smaller screen, the window must be able to get as small as that one."""
        self._no_larger_than(screen.availableGeometry())

    def _screens_changed(self):
        """One is gone, or another size now. What stood on it comes to where it can be reached."""
        room = self.screen().availableGeometry()
        self._no_larger_than(room)
        if room_at(self.frameGeometry().center()) is None and not self.isMaximized():
            self.setGeometry(inside(self.geometry(), under_title(room)))
        if self.small is not None:
            self.small.come_back()

    def _place(self):
        """Where the window was, if that screen is still there. Otherwise the middle, as large as designed."""
        saved = self.program.ui.get(PLACE)
        try:
            box = QRect(*(int(saved[side]) for side in ("x", "y", "w", "h")))
        except (TypeError, ValueError, KeyError, OverflowError):
            box = None
        there = room_at(box.center()) if box is not None and box.isValid() else None
        room = there or main_room()
        self._no_larger_than(room)              # this can be a smaller screen than the first one
        room = under_title(room)
        if there is None:
            box = QRect(0, 0, min(px("window_width"), room.width() - EDGE), min(px("window_height"), room.height()))
            box.moveCenter(room.center())
        self.setGeometry(inside(box, room))
        if there is not None and saved.get("max") is True:
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def _as_at_first(self):
        """In the middle, as large as designed, every table as designed."""
        self.setWindowState(Qt.WindowState.WindowNoState)
        self._place()
        self._put_away()
        for page_id, (scrolled, _state) in self.kept.items():
            self.kept[page_id] = (scrolled, None)
        self._build_again()

    def _remember_place(self):
        box = self.normalGeometry()
        self.program.ui.set(PLACE, {"x": box.x(), "y": box.y(), "w": box.width(), "h": box.height(),
                                    "max": self.isMaximized()})

    def fits(self, interface, text):
        """Would the least window still have room on this screen at these two sizes (in percent)?"""
        sizes, room = theme.sizes_at(interface / 100, text / 100), self.screen().availableGeometry()
        return sizes["window_min_width"] <= room.width() and sizes["window_min_height"] <= room.height() - EDGE

    def zoom(self, step):
        """Ctrl and +, - or 0, as in a browser: a way back also when the settings are hard to read."""
        prefs, steps = self.program.prefs, SCALES["interface_size"]
        now = prefs["interface_size"]
        if not step:
            prefs.put("text_size", NORMAL)
        wanted = steps[max(0, min(len(steps) - 1, steps.index(now) + step))] if step else NORMAL
        if self.fits(wanted, prefs["text_size"]):
            prefs.put("interface_size", wanted)
            self.program.log.say(T("win.zoom.now", percent=wanted))
        else:
            self.program.log.say(T("win.zoom.stays", percent=now, wanted=wanted))

    def _pref_changed(self, key):
        if key in SCALES:           # not from inside the list that was clicked: a rebuild deletes it
            QTimer.singleShot(0, self, self._scale)
        elif key == "theme":
            theme.choose(QApplication.instance(), self.program.prefs[key])
        elif key.startswith("key."):
            self.keymap.read()
            self.bar.name_keys()
        elif key.startswith("global"):
            global_shortcuts.sync(self.program.app)
        elif key == CLOCK_WINDOW:
            self._small_clock()

    def _scale(self):
        prefs = self.program.prefs
        theme.set_scale(QApplication.instance(), prefs["interface_size"] / 100, prefs["text_size"] / 100)

    # -- places ----------------------------------------------------------------------------------------- #
    def _go(self):
        """Shows the page the program is on."""
        page = PAGES[self.program.page]
        if page.id not in self.pages:
            module, name = page.view.split(":")
            view = getattr(importlib.import_module(f"..pages.{module}", __package__), name)(self)
            marks = (Sign("question", T("win.help.tip"), self.help), *getattr(view, "title_marks", ()))
            frame = PageFrame(page, view, getattr(view, "head_actions", ()), self._way_back(page), marks)
            self.stack.addWidget(frame)
            self.pages[page.id] = (view, frame)
            self._bring(page.id)
        view, frame = self.pages[page.id]
        self.stack.setCurrentWidget(frame)
        self.rail.mark(place_of(page.id))
        self.bar.on_page(page)
        self.notices.refresh()
        if self.program.card and hasattr(view, "open_card"):
            view.open_card(self.program.card)
        self.program.card = ""
        self._refresh(view)
        self._pace()                        # a page that goes on by itself needs the clock, the last one no longer

    def _way_back(self, page):
        """(what it says, what it does), for a page that was opened from another one."""
        return (T(PAGES[page.under].back), lambda: self.program.go(page.under)) if page.under else None

    def _bring(self, page_id):
        """What the page showed before the views were built again."""
        if page_id in self.kept:
            view, frame = self.pages[page_id]
            scrolled, state = self.kept.pop(page_id)
            if state is not None:
                view.bring(state)
            frame.area.bring(scrolled)

    def _step(self, by):
        places = [page.id for page in (*PLACES, *FOOTER)]
        here = place_of(self.program.page)
        at = places.index(here) if here in places else 0
        self.program.go_to_place(places[(at + by) % len(places)])

    def help(self):
        """About the page on screen."""
        title, what = help_of(self.program, self.program.page)
        Explain(self, title, **what).exec()

    def to_search(self):
        view = self.pages[self.program.page][0]
        if hasattr(view, "to_search"):
            view.to_search()

    def toggle_rail(self):
        """The left panel with the names of the places, or only their icons. The next start remembers it."""
        folded = self.program.ui.get(FOLDED_RAIL) is not True
        self.program.ui.set(FOLDED_RAIL, folded)
        self.program.keep_ui()
        self.rail.fold(folded)

    def toggle_log(self):
        self.log_open = not self.log_open
        self.log.open(self.log_open)

    # -- the clock ---------------------------------------------------------------------------------------- #
    def _session_changed(self):
        running = self.program.session.running
        self.bar.refresh()
        self._light()
        self.setWindowIcon(self.icons[running])
        self.setWindowTitle(f"{appinfo.APP_NAME}  {T('app.title.running')}" if running else appinfo.APP_NAME)
        self.program.warnings.look()
        self._small_clock()
        self._pace()
        if self.program.page in self.pages:
            self._refresh(self.pages[self.program.page][0])

    def _light(self):
        """A dot in the rail beside a place where something is going on."""
        for page in PLACES:
            self.rail.items[page.id].set_live(self.program.session.running and page.shows_session)
        self.rail.items[LISTED].set_live(bool(self.program.tools.working))

    def _tools_changed(self):
        self._light()
        self._pace()

    def _small_clock(self):
        wanted = self.program.session.running and self.program.prefs[CLOCK_WINDOW]
        if wanted and self.small is None:
            # after the click: the session can end while a person writes, and this small window goes with it
            self.small = ClockWindow(self.program, lambda: QTimer.singleShot(0, self, self.write_last_note))
            self.small.show()
        elif not wanted:
            self._put_clock_away()

    def _marked(self):
        if self.small is not None:
            self.small.say_marked()
        self._noted()

    def _noted(self):
        self._refresh(self.pages[self.program.page][0])

    def write_last_note(self):
        """Asked for in the small window, which stands over another program: this one comes to the front for it."""
        bugs = self.program.story.bugs()
        if bugs:
            if self.isMinimized():
                self.showNormal()
            self.raise_()
            self.activateWindow()
            self.program.events.write(bugs[-1])

    def _put_clock_away(self):
        if self.small is not None:
            self.small.close()
            self.small.deleteLater()
            self.small = None

    def _pace(self):
        """No clock while nothing changes by itself: an idle window does not wake the processor."""
        if self.program.session.state == "stopped" and not self.program.tools.beats:
            self.timer.stop()
            return
        wanted = HIDDEN_MS if self.isMinimized() else TICK_MS
        if not self.timer.isActive() or self.timer.interval() != wanted:
            self.timer.start(wanted)

    @staticmethod
    def _refresh(view):
        if hasattr(view, "tick"):
            view.tick()

    def tick(self):
        self.program.tick()
        self._pace()
        if self.small is not None:
            self.small.refresh()
        if not self.isMinimized() and self.isVisible():
            self.bar.clock()
            self._refresh(self.pages[self.program.page][0])

    # -- the system's own frame, and the end ------------------------------------------------------------------ #
    def _dress(self):
        """The title bar in the colour of the window (Windows 11; older ones ignore it)."""
        dwmapi = winenv.dwmapi()
        if dwmapi is not None and self.isVisible():
            color = theme.color("nav")
            value = ctypes.c_int(color.red() | color.green() << 8 | color.blue() << 16)
            dwmapi.DwmSetWindowAttribute(int(self.winId()), CAPTION_COLOR, ctypes.byref(value), ctypes.sizeof(value))

    def showEvent(self, event):
        """Also comes when the window is brought back: no waiting for the next tick."""
        super().showEvent(event)
        self._dress()
        if self.timer.isActive():
            self.tick()

    def closeEvent(self, event):
        program = self.program
        asks = program.session.running and program.prefs["confirm_close"] and not QApplication.instance().isSavingSession()
        if asks and not program.desk.sure(T("dialogs.confirm_close_title"), T("dialogs.confirm_close_running"),
                                          T("win.close.now")):
            event.ignore()
            return
        self.timer.stop()
        program.closing()
        with crashlog.quiet("window.close"):
            self._remember_place()
            if self.small is not None:
                self.small.close()
            self.hide()                     # what follows can take seconds, and the window would not answer
        program.close()
        program.desk = Desk()               # a thread that ends now has nobody to wake
        event.accept()
        QApplication.quit()
