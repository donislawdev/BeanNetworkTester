"""Who made the program, which version this is, what it sends, where its files are."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ... import legal
from ...appinfo import APP_NAME, AUTHOR, COPYRIGHT, LICENSE_NAME, __version__
from ...i18n import T
from ...paths import user_data_dir
from ..widgets.ask import Explain
from ..widgets.base import label, px, row
from ..widgets.boxes import Banner, Card, Columns
from ..widgets.buttons import Button
from ..widgets.scroll import beside


def _lines(card, *lines):
    for text, ink in lines:
        words = card.add(label(text, ink=ink, wrap=True))
        words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)


class AboutPage(QWidget):
    def __init__(self, _window):
        super().__init__()
        program = Card(APP_NAME, T("about.version", version=__version__))
        _lines(program, (T("about.author", author=AUTHOR), "text"), (T("about.license", license=LICENSE_NAME), "text"),
               (T("about.license_terms"), "soft"), (T("about.no_warranty"), "soft"), (COPYRIGHT, "muted"))
        private = Card(T("win.about.privacy"))
        private.add(Banner("good", T("win.about.sends_nothing")))
        _lines(private, (T("win.about.sends_when"), "soft"))
        private.add(row(Button(T("win.about.sends_what"), "info", on_click=self._sends), stretch_last=True))
        files = Card(T("win.about.files"))
        _lines(files, (T("win.about.data_dir", path=user_data_dir()), "soft"))
        libraries = Card(T("win.about.libraries"), T("win.about.libraries_about"))
        _lines(libraries, (T("about.licenses_dir", path=legal.licenses_dir()), "soft"))
        libraries.add(row(Button(T("win.about.libraries_list"), "list", on_click=self._libraries), stretch_last=True))
        box = QVBoxLayout(self)
        box.setContentsMargins(px("space_xl"), 0, beside(), px("space_xl"))
        box.addWidget(Columns([program, files, private, libraries], "settings_width"))
        box.addStretch(1)

    def _sends(self):
        Explain(self.window(), T("win.about.sends_what"), T("about.no_telemetry")).exec()

    def _libraries(self):
        def read():
            """Asked for only now: finding out the versions takes a moment."""
            return "\n".join(line for name, version, licence, url in legal.component_rows()
                             for line in (f"{name}  {version}", f"    {licence}", f"    {url}", "")).strip()
        Explain(self.window(), T("win.about.libraries"), read=read).exec()
