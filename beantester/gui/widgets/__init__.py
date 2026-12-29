"""Reusable GUI widgets.

Loaded on demand (PEP 562): ``columns`` is arithmetic that needs no tkinter, and the new window
(``beantester/window``) uses it.
"""
__all__ = ["SortableTree", "make_room"]


def __getattr__(name):
    if name in __all__:
        from . import sortable_tree
        return getattr(sortable_tree, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
