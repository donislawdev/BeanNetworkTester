"""The top line of the window: its name, its author, the running state and the way out of it.

``build`` makes it on every build of the window (a language change rebuilds it), and ``fit``
decides on every resize what a narrow window may lose: the author line, never a button.
The widgets other modules read are App attributes: ``status`` (the running state),
``btn_gear`` (its tooltip carries the shortcut), ``lang_var`` (the Settings window binds to it,
and ``chosen_language`` answers for what is picked there).
"""
import tkinter as tk
from tkinter import ttk

from .. import crashlog
from ..appinfo import APP_NAME, AUTHOR
from ..i18n import FALLBACK_LANGUAGE, T, available_languages, set_language
from . import dialogs, links
from .icon import gear_button
from .theme import MUT, size, space
from .tooltip import add_tooltip

AREA = "gui.header"


def build(app):
    """The header of a fresh build, and the two ways ``fit`` gets to look at it."""
    header = ttk.Frame(app.root)
    header.pack(side="top", fill="x", padx=space("window"), pady=(space("title"), space("hair")))
    ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(side="left")
    app.author_label = ttk.Label(header, text=T("app.author", author=AUTHOR),
                                 style="Author.TLabel")
    app.author_label.pack(side="left", padx=(space("aside"), 0),
                          anchor="s", pady=(0, space("baseline")))
    app.author_shown = True       # our own state: see ``fit``
    app.status = ttk.Label(header, text=T("app.status.stopped"),
                           style="Status.Bad.TLabel")
    app.status.pack(side="right")
    add_tooltip(app.status, "tips.status")
    app.lang_name2code = {name: code for code, name in available_languages()}
    # The language box lives in the Settings window, but the App owns
    # the variable and the name<->code map: the Settings combobox binds to
    # lang_var, and smoke / _switch_language rely on it existing even when the
    # window is closed. lang_cb is set by the Settings window while it is open
    # (and back to None on close).
    app.lang_var = tk.StringVar(value=_language_name(app))
    app.lang_cb = None
    # Header entry point to the Settings window: a gear where the language box
    # used to sit. Icon-only keeps the header narrow (the donate button already
    # clips at 1366x768 - see ``fit``) and is language-proof.
    gear = gear_button(header, MUT, size("gear"), T("buttons.settings"),
                       lambda: app.open_window("settings"))
    gear.pack(side="right", padx=(0, space("aside")))
    app.btn_gear = add_tooltip(gear, "tips.settings")
    # Donate and GitHub (gui/links.py). Visible, but deliberately NOT next to
    # the language box: a mis-click on a button that opens a browser is worse
    # than one that changes a combobox.
    app.link_btns = links.header_buttons(header, app.log)
    # ``fit`` once pack has laid the children out at the new width. Handled in the
    # event itself, the buttons still reported the OLD layout's widths: MEASURED
    # on real Tk, one jump from 760 to 620 px left the author line up and the
    # Polish "Wesprzyj projekt" cut to 107/121, and the jump back hid the line.
    header.bind("<Configure>", lambda e: app.root.after_idle(fit, app, header, e.width), add="+")
    # ...and once more when the geometry has actually settled: the first
    # <Configure> arrives before anything is laid out
    app.root.after_idle(lambda: fit(app, header, header.winfo_width()))


def _language_name(app):
    """The window's language by the name the Settings list shows it under."""
    return next((name for name, code in app.lang_name2code.items() if code == app._lang), app._lang)


def chosen_language(app):
    """The language picked in Settings, or the one there was when its file is damaged.

    A language file is read when its language is asked for, so this is the first moment
    its damage can show. The list then goes back to what the window speaks, and a dialog
    says why.
    """
    name = app.lang_var.get()
    picked = app.lang_name2code.get(name, FALLBACK_LANGUAGE)
    if set_language(picked) == picked:
        return picked
    set_language(app._lang)
    app.lang_var.set(_language_name(app))
    # Over the Settings window: with the main one as its parent the dialog brought that
    # to the front, and the list the person was in went behind it.
    parent = app.lang_cb.winfo_toplevel() if app.lang_cb else app.root
    dialogs.show_error(parent, T("log.error"), T("dialogs.language_damaged", name=name))
    return app._lang


def fit(app, header, width):
    """Hide the author line when the header cannot fit everything else.

    Tk's pack gives the LAST widget packed whatever space is left over, and the
    page buttons (Donate, GitHub) are last - so on a narrow header one of THEM
    is what gets clipped. At 1366x768 (the minimum resolution this tool
    documents) the Polish "Wesprzyj projekt" rendered as "Wesp": the button
    asked for 143 px and was given 64. English "Donate" fits, which is why
    nothing caught it. With GitHub added, the one cut is GitHub (packed last),
    so the check covers every page button, not the first.

    The fix drops the one element up there that is purely decorative - the
    author line. Two things make this fiddly, and both were bugs first:

    * "does it fit" is not arithmetic - ``links.clipped`` asks the widgets.
    * ``winfo_ismapped()`` is NOT the state to branch on. The first
      ``<Configure>`` arrives before the header has been laid out - the button
      reports a width of 1 and the label is not mapped yet - so a check for
      "is the label showing" answers *no* and the hide branch never runs. We
      track it ourselves.

    That first ``<Configure>`` therefore always hides the line, and getting it
    BACK is the half that went wrong with the second button. The room left over
    is what the header ASKS Tk for (``winfo_reqwidth`` of the frame: the packed
    children with their padding - the hidden line is not one of them) against
    what it has. It used to be the sum of every child's request, which counted
    the hidden line too and then asked for its width again on top: MEASURED on
    real Tk at 760 px, the line never came back in any language once GitHub
    was there, though it fits with 15 px (pl), 47 (en) and 66 (zh) to spare.
    """
    label = getattr(app, "author_label", None)
    buttons = getattr(app, "link_btns", None)
    if label is None or not buttons or width <= 1:
        return
    with crashlog.quiet(AREA):
        clipped = links.clipped(buttons)
        if clipped and app.author_shown:
            label.pack_forget()
            app.author_shown = False
        elif not app.author_shown and not clipped:
            spare = width - header.winfo_reqwidth()
            if spare > label.winfo_reqwidth() + space("slack"):
                label.pack(side="left", padx=(space("aside"), 0), anchor="s",
                           pady=(0, space("baseline")), before=app.status)
                app.author_shown = True
