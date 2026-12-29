"""One line chart for the whole program: give it a Chart (its series as data) and points.

It paints at most one point per ``DENSE`` pixels, on the window's own timer, and only while it is on screen.
"""
import math
from itertools import groupby, pairwise, takewhile
from operator import itemgetter

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ...i18n import T
from ..look.theme import theme
from .base import pill, px, rounded, text_width

MISS = 4             # half the size of the cross where an answer is missing, at 100%
DENSE = 2            # pixels for one point: the line itself is as thick
# Points of one stroke. Qt's time for a stroke grows with the square of its length: 1100 points took 237 ms as
# one line and 25 ms in pieces, which look the same (measured 2026-12-29 at 150%).
PIECE = 8


def scale(peak):
    """(step, top, labels) of the axis: round numbers, evenly spaced, and no two alike - so each has
    as many decimals as one step needs."""
    if peak <= 0:
        return 1.0, 4.0, ["0", "1", "2", "3", "4"]
    raw = peak / 4
    power = math.floor(math.log10(raw))
    size = next(s for s in (1, 2, 5, 10) if s * 10.0 ** power >= raw * 0.999)
    if size == 10:
        size, power = 1, power + 1
    step = size * 10.0 ** power
    parts = max(2, math.ceil(peak / step))
    return step, step * parts, [f"{size * n * 10.0 ** power:,.{max(0, -power)}f}" for n in range(parts + 1)]


def figure(value):
    return f"{value:.0f}" if value >= 10 or value == int(value) else f"{value:.1f}"


def shorten(points, room, seconds):
    """About ``room`` points. Of each bunch stay the highest value of every line, a missing answer and the
    lowest point - neither a spike of any line nor a moment without traffic may vanish because the window is
    narrow. A bunch is a slice of time, not a count: counted from the moving end, the bunches would differ on
    every refresh and the whole line would shiver."""
    if len(points) <= room:
        return points
    lines = range(1, len(points[0]))
    high = lambda p, at: -math.inf if p[at] is None else p[at]
    weight = lambda p: math.inf if None in p else max(p[1:])
    slice_s, out = (len(lines) + 1) * seconds / max(2, room), []
    for _bunch, some in groupby(points, lambda p: int(p[0] / slice_s)):
        some = list(some)
        # ``max`` by weight: a missing answer when there is one, otherwise the highest again
        stay = {min(some, key=weight), max(some, key=weight), *(max(some, key=lambda p: high(p, at)) for at in lines)}
        out += sorted(stay, key=itemgetter(0))
    return out


def span(seconds):
    """A stretch of time, as a person says it."""
    if seconds < 120:
        return T("win.time.seconds", n=f"{seconds:.0f}")
    return T("win.time.minutes", n=f"{seconds / 60:.3g}")


LEFT = 52            # room for the numbers of the axis
LEAST_S = 30         # a young session fills the chart instead of hiding in its corner


class LineChart(QWidget):
    """``points()`` gives (seconds, value of each series...), oldest first."""
    def __init__(self, chart, points, waiting="", least="chart_height"):
        """``waiting``: what it says while it has no line. ``least``: the lowest it may get, on a page
        that does not scroll less than elsewhere."""
        super().__init__()
        self.chart, self.points, self.waiting = chart, points, waiting
        self.live = True                # off when nothing is added any more: its end is not "now"
        self.unit, self.factor, self.write, self.most = chart.unit, 1.0, figure, chart.seconds
        self._mouse = None
        self.setMouseTracking(True)
        self.setMinimumHeight(px(least))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName(", ".join(T(s.title) for s in chart.series))

    def read_in(self, unit, factor, write, seconds):
        """Another unit or length. The points stay as they are; the axis is round in the unit READ."""
        self.unit, self.factor, self.write, self.most = unit, factor, write, seconds
        self.update()

    def mouseMoveEvent(self, event):
        self._mouse = event.position().x()
        self.update()

    def leaveEvent(self, _event):
        self._mouse = None
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(theme.font("font_caption"))
        self.line = painter.fontMetrics().height() + 2              # the room of one line of its words
        bottom, top = self.line + px(6), px(12)
        points = self.points()
        now = points[-1][0] if points else 0.0
        points = list(takewhile(lambda p: now - p[0] <= self.most, reversed(points)))[::-1]
        peak = max((v for p in points for v in p[1:] if v is not None), default=0)
        _step, limit, labels = scale(peak * self.factor * 1.04)
        limit /= self.factor
        left = max(px(LEFT), painter.fontMetrics().horizontalAdvance(f"{labels[-1]} {self.unit}") + px(10))
        area = self.area = QRectF(left, top, self.width() - left - px(8), self.height() - top - bottom)
        age = now - points[0][0] if points else 0
        self.seconds = min(self.most, max(LEAST_S, math.ceil(age / LEAST_S) * LEAST_S))
        nothing = len(points) < 2
        self._axes(painter, area, labels, bare=nothing)
        if nothing:
            self._say_waiting(painter, area)
            return
        points = shorten(points, int(area.width()) // DENSE, self.seconds)
        across = lambda t: area.right() - (now - t) / self.seconds * area.width()
        up = lambda v: area.bottom() - v / limit * area.height()
        painter.setClipRect(area.adjusted(0, -px(4), px(4), 1))
        for at, series in reversed(list(enumerate(self.chart.series, 1))):
            for there, some in groupby(points, lambda p, at=at: p[at] is not None):
                if there:
                    self._line(painter, area, [QPointF(across(p[0]), up(p[at])) for p in some], theme.color(series.color))
                elif self.chart.dots:       # no value: the line stops here, it does not guess
                    self._misses(painter, area, [across(p[0]) for p in some])
        painter.setClipping(False)
        if self._mouse is not None and area.left() <= self._mouse <= area.right():
            self._reading(painter, area, points, across, up, now)

    def _say_waiting(self, painter, area):
        """In the middle, with a gap in the line that would go through the words."""
        painter.setFont(theme.font())
        way = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        room = painter.boundingRect(area, way, self.waiting)
        painter.fillRect(room.adjusted(-px("space_s"), 0, px("space_s"), 0), theme.color("card"))
        painter.setPen(theme.color("text_muted"))
        painter.drawText(area, way, self.waiting)

    def _axes(self, painter, area, labels, bare=False):
        """``bare``: without the numbers and the times. While there is no line they would be invented."""
        grid, last = QPen(theme.color("chart_grid"), 1), len(labels) - 1
        every = math.ceil(self.line / max(1, area.height() / last))      # a low chart: fewer numbers, not a pile
        for part, said in enumerate(labels):
            y = area.bottom() - area.height() * part / last
            painter.setPen(grid)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)      # sharp on a 150% screen too
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if bare or (last - part) % every:
                continue
            painter.setPen(theme.color("text_muted"))
            painter.drawText(QRectF(0, y - self.line / 2, area.left() - px(8), self.line),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             f"{said} {self.unit}" if part == last else said)
        if not bare:
            self._times(painter, area)

    def _times(self, painter, area):
        """How long ago the beginning and the middle were, and what the end is."""
        ago, end = ("win.chart.ago", "chart.now") if self.live else ("win.chart.earlier", "win.chart.end")
        for part, side in ((0, Qt.AlignmentFlag.AlignLeft), (0.5, Qt.AlignmentFlag.AlignHCenter),
                           (1, Qt.AlignmentFlag.AlignRight)):
            text = T(end) if part == 1 else T(ago, time=span(self.seconds * (1 - part)))
            wide = area.width() / 3
            box = QRectF(area.left() + (area.width() - wide) * part, area.bottom() + px(5), wide, self.line)
            painter.drawText(box, side, text)

    @staticmethod
    def _misses(painter, area, places):
        half = px(MISS)
        y = area.bottom() - 2 * half
        painter.setPen(QPen(theme.color("bad"), px(2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for x in places:
            painter.drawLine(QPointF(x - half, y - half), QPointF(x + half, y + half))
            painter.drawLine(QPointF(x - half, y + half), QPointF(x + half, y - half))

    def _path(self, dots):
        path = QPainterPath(dots[0])
        for one, two in pairwise(dots):
            if self.chart.dots:                 # separate answers: nothing is known between them
                path.lineTo(two)
                continue
            middle = (one.x() + two.x()) / 2
            path.cubicTo(QPointF(middle, one.y()), QPointF(middle, two.y()), two)
        return path

    def _line(self, painter, area, dots, color):
        if len(dots) < 2:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(dots[0], px(3), px(3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            return
        pieces = [dots[at:at + PIECE + 1] for at in range(0, len(dots) - 1, PIECE)]
        paths = [self._path(piece) for piece in pieces]
        shade = QLinearGradient(0, area.top(), 0, area.bottom())
        for stop, alpha in ((0, 70), (1, 4)):
            tint = type(color)(color)
            tint.setAlpha(alpha)
            shade.setColorAt(stop, tint)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)      # smooth edges would show the seams
        for piece, path in zip(pieces, paths, strict=True):
            below = QPainterPath(path)
            below.lineTo(piece[-1].x(), area.bottom())
            below.lineTo(piece[0].x(), area.bottom())
            painter.fillPath(below, shade)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, px(2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for path in paths:
            painter.drawPath(path)
        if self.chart.dots:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            for dot in dots:
                painter.drawEllipse(dot, px(3), px(3))
            painter.setBrush(Qt.BrushStyle.NoBrush)

    def _reading(self, painter, area, points, across, up, now):
        """What the values were under the pointer."""
        point = min(points, key=lambda p: abs(across(p[0]) - self._mouse))
        x = across(point[0])
        painter.setPen(QPen(theme.color("control_edge"), 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        when = "win.chart.ago" if self.live else "win.chart.before_end"
        lines = [(T(when, time=span(now - point[0])), "text_muted")]
        for at, series in enumerate(self.chart.series, 1):
            if point[at] is None:
                continue
            painter.setPen(QPen(theme.color("card"), 2))
            painter.setBrush(theme.color(series.color))
            painter.drawEllipse(QPointF(x, up(point[at])), px(5), px(5))
            lines.append((f"{T(series.title)}: {self.write(point[at])} {self.unit}", "text"))
        metrics = painter.fontMetrics()
        gap = px("space_m")
        width = max(metrics.horizontalAdvance(t) for t, _ in lines) + 2 * gap
        height = len(lines) * self.line + px(14)
        side = x + gap if x + gap + width < area.right() else x - gap - width
        box = QRectF(side, area.top() + px(4), width, height)
        painter.setPen(theme.color("line"))
        painter.setBrush(theme.color("card_alt"))
        rounded(painter, box, "radius_control")
        for at, (text, ink) in enumerate(lines):
            painter.setPen(theme.color(ink))
            painter.drawText(QRectF(box.x() + gap, box.y() + px(7) + at * self.line, width, self.line),
                             Qt.AlignmentFlag.AlignVCenter, text)


class Legend(QWidget):
    """Which line is which, with its value now."""
    MARK, SHORT = 20, 14    # the short line before a name with its gap, and without it

    def __init__(self, chart):
        super().__init__()
        self.chart, self.values = chart, [""] * len(chart.series)
        self.setFixedHeight(px("control_height"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.refit()

    def refit(self, least=0):
        """Room for the names and the longest values so far, so the heading beside does not jump."""
        texts = [f"{T(s.title)}  {v}".rstrip() for s, v in zip(self.chart.series, self.values, strict=True)]
        need = sum(text_width(t) + px(self.MARK) for t in texts) + px("space_l") * (len(texts) - 1) + 2
        self.setMinimumWidth(max(need, least))

    def put(self, *values):
        """What stands beside each name, unit included; "" = the name alone."""
        self.values = values
        self.refit(self.minimumWidth())
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self.width()
        for series, value in reversed(list(zip(self.chart.series, self.values, strict=True))):
            text = f"{T(series.title)}  {value}".rstrip()
            width = painter.fontMetrics().horizontalAdvance(text)
            x -= width
            painter.setPen(theme.color("text_soft"))
            painter.drawText(QRectF(x, 0, width + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, text)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color(series.color))
            pill(painter, QRectF(x - px(self.MARK), self.height() / 2 - px(2), px(self.SHORT), px(4)))
            x -= px(self.MARK) + px("space_l")
