"""One theme at a time: colours, sizes, fonts and icons, asked for by the NAME of their role.

A view never holds a value. It says ``ink="muted"`` or ``theme.color("accent")``. The colours come
from ``themes/`` (see palette.py), where a new theme is a new JSON file and no code.
"""
import json
import pathlib
import string

from PySide6.QtCore import QByteArray, QObject, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter,
                           QPalette, QPixmap)

from .icons import svg
from .palette import DEFAULT, read_themes

HERE = pathlib.Path(__file__).parent
SYSTEM = "system"
NORMAL_POINTS = {"windows": 9.0}     # the system's own font size when nobody has changed it
FIXED = {"windows": "Consolas"}      # elsewhere the system's own choice; the one of Windows is Courier New
# The same Chinese sign has another shape in each of these languages. Left alone, the system takes signs from the
# fonts of several, thin beside thick. The first one that is here is used for what the main font lacks.
OWN_SIGNS = {"ja": ("Yu Gothic UI", "Noto Sans CJK JP"), "ko": ("Malgun Gothic", "Noto Sans CJK KR"),
             "zh": ("Microsoft YaHei UI", "Noto Sans CJK SC"),
             "zh-hant": ("Microsoft JhengHei UI", "Noto Sans CJK TC")}
LEAST_FONT = 10                      # pixels: below it nobody reads, whatever two small scales multiply to


class Theme(QObject):
    changed = Signal()
    room_changing = Signal()         # everything will need other room (another scale, other letters): put away
    room_changed = Signal()          # and now build it again

    def __init__(self):
        super().__init__()
        self._tokens = json.loads((HERE / "sizes.json").read_text(encoding="utf-8"))
        self.interface, self.text = 1.0, 1.0        # what the person chose, 1.25 = 125%
        self.system_text = 1.0                      # what the system asks for
        self.sizes = {}
        self.themes = read_themes()
        self.chosen, self.active = None, None
        self._colors, self._pixmaps, self._fonts = {}, {}, {}
        self.calm = False                # the system asked for less motion
        self.blends = True               # it draws windows that can be seen through (``screen.sees_through``)
        self.families = {}               # kind of letters -> the font of this system
        self.signs = []                  # the font for the signs of the chosen language, if it needs one
        self._measure()

    # -- what a component asks --------------------------------------------- #
    def color(self, role):
        found = self._colors.get(role)
        if found is None:
            found = self._colors[role] = QColor(self.active["colors"][role])
        return found

    def size(self, name):
        """A token by its name, or a detail of a painted component as a number of dots at 100%."""
        if isinstance(name, str):
            return self.sizes[name]
        return max(1, round(name * self.interface)) if name else 0

    def words(self, dots):
        """As ``size`` of a number, for room that holds words: it grows with the text too."""
        return max(1, round(dots * self.interface * self.text * self.system_text))

    def sizes_at(self, interface, text):
        """Every token at these scales. Also answers "would the window still fit" before anything changes."""
        letters = interface * text * self.system_text
        out = {k: max(1, round(v * interface)) for k, v in self._tokens["boxes"].items()}
        out.update({k: max(1, round(v * letters)) for k, v in self._tokens["with_text"].items()})
        out.update({k: max(LEAST_FONT, v) for k, v in out.items() if k.startswith("font_")})
        # smaller letters are for seeing more, so the least window does not shrink with them
        out.update({k: max(v, out[k]) for k, v in self._tokens["with_text"].items() if k.startswith("window_min_")})
        return {**out, **self._tokens["fixed"]}

    def _measure(self):
        self.sizes = self.sizes_at(self.interface, self.text)

    def set_scale(self, app, interface, text):
        """Both take effect at once. Whoever built a window builds it again from its state."""
        if (interface, text) == (self.interface, self.text):
            return
        self.room_changing.emit()
        self.interface, self.text = interface, text
        self._measure()
        self._fonts.clear()
        self._pixmaps.clear()
        app.setFont(self.font())
        app.setStyleSheet(self.sheet())
        self.room_changed.emit()

    def write_in(self, app, language):
        """The letters of this language. Before a window is built: it does not change one that stands."""
        self.signs = [name for name in OWN_SIGNS.get(language.lower(), ()) if QFontDatabase.hasFamily(name)][:1]
        self._fonts.clear()
        app.setFont(self.font())

    def corner(self, radius):
        """``radius`` is the name of a size or a number; a theme with square corners has none."""
        if self.active["corners"] == "square":
            return 0
        return self.sizes[radius] if isinstance(radius, str) else radius

    def font(self, role="font_body", bold=False, fixed=False):
        """Shared, so it is asked for on every paint and made once. Do not change it: copy it.
        ``fixed``: every letter as wide as the next one, for text that stands in columns."""
        found = self._fonts.get((role, bold, fixed))
        if found is None:
            found = self._fonts[role, bold, fixed] = QFont(QGuiApplication.font())
            found.setFamilies([self.families["fixed" if fixed else self.active["font"]], *self.signs])
            found.setPixelSize(self.sizes[role])
            found.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        return found

    def pixmap(self, name, role, size, ratio):
        key = (name, role, size, ratio)
        found = self._pixmaps.get(key)
        if found is None:
            from PySide6.QtSvg import QSvgRenderer
            side = round(size * ratio)
            found = QPixmap(side, side)
            found.fill(Qt.GlobalColor.transparent)
            painter = QPainter(found)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            QSvgRenderer(QByteArray(svg(name, self.active["colors"][role]).encode())).render(
                painter, QRectF(0, 0, side, side))
            painter.end()
            found.setDevicePixelRatio(ratio)
            self._pixmaps[key] = found
        return found

    def icon(self, name, role, ratio, side, gap=0):
        """For a button, with its greyed-out twin, so that Qt changes them by itself.

        ``gap`` is empty room after the drawing (below zero: before it): Qt puts the text too close.
        """
        key = ("icon", name, role, ratio, side, gap)
        if key not in self._pixmaps:            # a new QIcon each time would fill Qt's own 10 MB cache
            both = self._pixmaps[key] = QIcon()
            for ink, mode in ((role, QIcon.Mode.Normal), ("text_disabled", QIcon.Mode.Disabled)):
                both.addPixmap(self._padded(self.pixmap(name, ink, side, ratio), ratio, side, gap), mode)
        return self._pixmaps[key]

    @staticmethod
    def _padded(drawn, ratio, side, gap):
        if not gap:
            return drawn
        wide = QPixmap(round((side + abs(gap)) * ratio), round(side * ratio))
        wide.fill(Qt.GlobalColor.transparent)
        wide.setDevicePixelRatio(ratio)
        painter = QPainter(wide)
        painter.drawPixmap(max(-gap, 0), 0, drawn)
        painter.end()
        return wide

    # -- choosing one -------------------------------------------------------- #
    def start(self, app, theme_id=DEFAULT):
        base = app.font().pointSizeF()
        normal = NORMAL_POINTS.get(QGuiApplication.platformName())
        self.system_text = min(max(base / normal, 1.0), 1.5) if normal and base > 0 else 1.0
        self._measure()
        fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        self.families = {"system": app.font().family(), "fixed": FIXED.get(QGuiApplication.platformName(), fixed)}
        app.setStyle("Fusion")
        hints = app.styleHints()
        motion = hints.accessibility().motionPreference()
        self.calm = motion == Qt.MotionPreference.ReducedMotion
        follow = lambda _new: self.chosen == SYSTEM and self.choose(app, SYSTEM)
        hints.colorSchemeChanged.connect(follow)
        hints.accessibility().contrastPreferenceChanged.connect(follow)
        hints.accessibility().motionPreferenceChanged.connect(self._motion)
        self.choose(app, theme_id)

    def _motion(self, wanted):
        self.calm = wanted == Qt.MotionPreference.ReducedMotion

    def choose(self, app, theme_id):
        hints = app.styleHints()
        if theme_id != SYSTEM and theme_id not in self.themes:
            theme_id = DEFAULT          # its file is gone; the choice itself stays in the settings
        self.chosen = theme_id
        if theme_id == SYSTEM:
            hints.unsetColorScheme()
            theme_id = "light" if hints.colorScheme() == Qt.ColorScheme.Light else "dark"
            if hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast:
                theme_id = "contrast_dark"
        theme, before = self.themes[theme_id], self.active
        if self.chosen != SYSTEM:       # also from "as the system" to the theme it was showing
            hints.setColorScheme(Qt.ColorScheme.Light if theme["scheme"] == "light" else Qt.ColorScheme.Dark)
        if theme is before:
            return
        letters = bool(before) and before["font"] != theme["font"]
        if letters:
            self.room_changing.emit()
        self.active = theme
        self._fonts.clear()
        self._colors.clear()
        self._pixmaps.clear()
        app.setFont(self.font())
        app.setPalette(self._palette())
        app.setStyleSheet(self.sheet())
        self.changed.emit()
        if letters:
            self.room_changed.emit()

    def _palette(self):
        palette, role = QPalette(), QPalette.ColorRole
        for target, name in ((role.Window, "window"), (role.WindowText, "text"),
                             (role.Base, "input"), (role.AlternateBase, "card_alt"),
                             (role.Text, "text"), (role.Button, "control"),
                             (role.ButtonText, "text"), (role.ToolTipBase, "tip"),
                             (role.ToolTipText, "tip_text"), (role.Highlight, "accent"),
                             (role.HighlightedText, "on_accent"),
                             (role.PlaceholderText, "text_muted"), (role.Link, "accent_text")):
            palette.setColor(target, self.color(name))
        for target in (role.WindowText, role.Text, role.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, target, self.color("text_disabled"))
        return palette

    def sheet(self):
        sizes = dict(self.sizes)
        sizes.update({name: self.corner(name) for name in sizes if name.startswith("radius_")})
        inner = sizes["control_height"] - 2
        sizes.update(control_inner=inner, control_inner_focus=inner - 2,
                     action_inner=sizes["action_height"] - 2,
                     space_s_less=sizes["space_s"] - 1, space_l_less=sizes["space_l"] - 1,
                     head_pad=sizes["space_m"] + 3,     # a cell's text sits 3 px inside its padding
                     scroll=self.size("scroll_bar"), scroll_gap=self.size(3), scroll_least=self.size(32),
                     search_pad=sizes["space_s"] * 2 + sizes["icon"])
        text = (HERE / "sheet.qss").read_text(encoding="utf-8")
        return string.Template(text).substitute(self.active["colors"], **sizes)


theme = Theme()
