"""What of the window a frozen build carries, and the check that a built one keeps to it.

``BeanNetworkTester.spec`` asks here for the modules of the window and for what to leave out of the
toolkit, and CI runs ``check`` on the folder it built, so the list is in one place.

* The window loads its pages and its tools by name when a person opens them, which PyInstaller cannot
  see. So every module of the package is named, read from the folder: a page added in ten years is in
  the build without a line here.
* Of Qt the window draws with four libraries. PyInstaller also collects what a plugin COULD need: Qt's
  network, a software OpenGL of 20 MB, twenty formats of pictures. ``KEPT_PLUGINS`` names the plugins that
  are used, everything else of ``plugins`` stays out, and with it what only those needed.
* ``MUST_CARRY`` is what a build without it would ship broken: no window at all, or one without its icons.

    python tools/window_bundle.py check dist/BeanNetworkTester
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join("beantester", "window")

# Data files the window reads beside its modules (the look: themes, sizes, icons, the style sheet).
DATA_ENDINGS = (".json", ".qss")

# folder of ``PySide6/plugins`` -> the starts of the file names that are used
KEPT_PLUGINS = {
    "platforms": ("qwindows", "libqxcb", "libqwayland"),
    # typing Chinese, Japanese and Korean, and letters made of two keys, on Linux
    "platforminputcontexts": ("libcomposeplatforminputcontextplugin", "libibusplatforminputcontextplugin"),
    # the desktop's own window for choosing a file, on Linux
    "platformthemes": ("libqxdgdesktopportal",),
    # what a window on a Wayland desktop needs to have an edge and a surface
    "wayland-decoration-client": ("",),
    "wayland-shell-integration": ("libxdg-shell",),
    # the icon of the program is an .ico
    "imageformats": ("qico", "libqico"),
}
# Libraries of the toolkit nothing of the above asks for. Beginnings of file names, without "lib".
LEFT_OUT = ("Qt6Network", "Qt6Qml", "Qt6Quick", "Qt6Pdf", "Qt6VirtualKeyboard", "Qt6OpenGL", "Qt6EglF",
            "Qt6WlShellIntegration", "opengl32sw", "QtNetwork", "QtQml", "QtQuick", "QtOpenGL")
# Modules of Python only the old window used.
EXCLUDED_MODULES = ("tkinter", "_tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
                    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets")

MUST_CARRY = {
    "win32": ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Svg.dll", "qwindows.dll", "qico.dll"),
    "linux": ("libQt6Core.so", "libQt6Gui.so", "libQt6Widgets.so", "libQt6Svg.so", "libqxcb.so", "libqico.so",
              "libxcb-cursor.so"),
}


def modules(root=ROOT):
    """Every module of the window, by its dotted name."""
    found = []
    for base, dirs, files in os.walk(os.path.join(root, PACKAGE)):
        dirs[:] = [name for name in dirs if name != "__pycache__"]
        for name in files:
            if name.endswith(".py"):
                dotted = os.path.relpath(os.path.join(base, name[:-3]), root).replace(os.sep, ".")
                found.append(dotted.removesuffix(".__init__"))
    return sorted(found)


def data_files(root=ROOT):
    """[(file, its folder in the build)] of what the window reads."""
    found = []
    for base, _dirs, files in os.walk(os.path.join(root, PACKAGE)):
        found += [(os.path.join(base, name), os.path.relpath(base, root)) for name in sorted(files)
                  if name.endswith(DATA_ENDINGS)]
    return found


def left_out(name):
    """True for a file of the toolkit the window never uses. ``name`` is its place in the build."""
    parts = name.replace("\\", "/").split("/")
    if "PySide6" not in parts:
        return False
    parts = parts[parts.index("PySide6") + 1:]
    if "translations" in parts:
        return True
    if "plugins" in parts:
        kind, *rest = parts[parts.index("plugins") + 1:]
        return not (rest and rest[-1].startswith(KEPT_PLUGINS.get(kind, ("\0",))))
    return parts[-1].removeprefix("lib").startswith(LEFT_OUT)


def problems(folder, platform=sys.platform):
    """What is wrong with the build in ``folder``: an empty list when nothing is."""
    places = [os.path.relpath(os.path.join(base, name), folder)
              for base, _dirs, files in os.walk(folder) for name in files]
    if not places:
        return [f"{folder}: no such folder, or an empty one"]
    names = [os.path.basename(place) for place in places]
    wrong = [f"carries {place}, which the window never uses" for place in places if left_out(place)]
    wrong += [f"does not carry {part}" for part in MUST_CARRY[platform]
              if not any(name.startswith(part) for name in names)]
    ends = {place.replace("\\", "/") for place in places}
    wrong += [f"does not carry {end}" for source, base in data_files()
              for end in [f"{base}/{os.path.basename(source)}".replace("\\", "/")]
              if not any(place.endswith(end) for place in ends)]
    return wrong


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != "check":
        print("usage: window_bundle.py check <bundle folder>", file=sys.stderr)
        return 2
    found = problems(argv[1])
    for line in found:
        print(f"window bundle: {line}", file=sys.stderr)
    if not found:
        print(f"window bundle: {len(modules())} modules of the window were named, its toolkit is there, and nothing "
              f"of it that is not used")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
