"""The window of the program (PySide6). ``cli.main`` opens it when the program is started without options.

    core/      what the program is and does. No toolkit, not even on demand
    look/      themes, sizes, icons
    widgets/   the parts. They know look/, and neither core/ nor any page
    pages/     layout and bindings only
    shell/     the window around the pages. It knows no page by name

``tests/test_layering.py`` keeps it this way.
"""


def run():
    """Opens it and comes back when it is closed. The toolkit is loaded here, not with the package."""
    from .start import main
    return main()
