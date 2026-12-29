"""The smallest event source that works without a toolkit."""


class Notifier:
    """Call me, and stop calling me."""

    def __init__(self):
        self._views, self._stays = [], []

    def connect(self, call, stays=False):
        """``stays``: outlives the views. The window rebuilds them all when the scale, the letters or
        the language change, and then every other listener is dropped at once by ``forget_views``."""
        (self._stays if stays else self._views).append(call)

    def forget_views(self):
        self._views.clear()

    def emit(self, *args):
        self._tell(iter((*self._stays, *self._views)), args)

    def _tell(self, left, args):
        """Everybody is told, also after one of them broke. The fault goes on its way when they were."""
        for call in left:
            try:
                call(*args)
            except Exception:
                self._tell(left, args)
                raise
