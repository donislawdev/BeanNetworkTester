"""The flow table: a dict of what the packet path has to remember, bounded in size and
in age, that never does O(n) work on the capture thread.

``BeanCore`` keeps three: when each flow last carried a packet (NAT mapping expiry),
until when a flow stays reset (RST), and where this computer has sent (NAT filtering).
"""

MAX_FLOWS = 200_000         # hard ceiling on each flow table (see FlowTable)
FLOW_ROTATE_S = 30.0        # a flow survives at least this long without traffic


class FlowTable:
    """Flow bookkeeping that is bounded in SIZE, not only in age, and evicts in O(1).

    Two things have to be true of this table at once, and the old dict was only
    ever one of them:

    * **It must not grow without a ceiling.** The previous version pruned by AGE
      only (drop anything idle for 60 s), so its steady state was
      ``(new flows per second) x 60`` with no upper bound at all. For a browser
      that is a few thousand entries. But this is a network TESTER - it gets
      pointed at load generators, port scans and connection-churn tests, which
      open tens of thousands of short-lived flows a second. Measured: at 50 000
      new flows/s the table settled at **3.2 million entries and 779 MB**.

    * **It must never do O(n) work in the packet hot path.** The age prune rebuilt
      the whole dict, INSIDE ``decide()``, under ``core._lock``. Measured: 30 ms at
      100 000 entries, 124 ms at 640 000, and **1001 ms at 3.2 million - a full
      second with the capture thread frozen, every 5 seconds**. A frozen capture
      thread means WinDivert is queueing the user's packets into a void, which is
      the exact failure FAIL-OPEN exists to prevent. The memory was the symptom;
      this was the disease.

    So: two generations. Writes always land in ``_new``; lookups check ``_new``
    then ``_old``. When ``_new`` fills its half of the budget (or the age window
    passes), ``_old`` is **dropped whole** and ``_new`` takes its place. That is a
    dict deallocation - O(1) - instead of a rebuild, and total residency is capped
    at ``limit``.

    The trade: under heavy churn a flow can be forgotten before it is ``limit``
    seconds old. That is the SAFE direction. A forgotten flow reads back as
    ``None``, which the NAT check treats as "never seen" - so the packet passes.
    Eviction can therefore cost a missed NAT-expiry drop (a false negative); it can
    never invent one (a false positive). Losing an impairment is acceptable; a
    frozen capture thread is not.

    That trade is about the SIZE path. It used to apply to the AGE path as well,
    and there it was not a trade at all but a silent cap: an impairment configured
    to hold longer than the rotation window simply stopped early, with nothing said.
    An ``rst_cooldown`` of 120 s resumed traffic after 30 s; a NAT blackhole ended at
    the first rotation. The age window therefore follows the configuration now -
    see :meth:`keep_for`, called from ``set_rst`` and ``set_nat``. The size ceiling
    is unchanged and still checked on every write, so this can only make the table
    older, never bigger.

    🔴 ``BeanCore.decide`` reads ``_new`` and ``_old`` DIRECTLY to ask "is this table
    empty?" without a Python call per packet (performance review W-A7), and
    ``BeanCore._nat_cut`` to ask "did this computer send there?". A generation
    added or renamed here has to be added there, or the packet path stops pruning,
    stops seeing RST cooldowns or drops everything NAT filtering lets in.
    """

    __slots__ = ("_new", "_old", "_limit", "_half", "_rotate_s", "_last_rotate",
                 "_retired")

    def __init__(self, limit=MAX_FLOWS, rotate_s=FLOW_ROTATE_S):
        self._limit = max(2, int(limit))
        self._half = max(1, self._limit // 2)
        self._rotate_s = float(rotate_s)
        self._new = {}
        self._old = {}
        # WHEN the last rotation happened, not when the next one is DUE. The
        # deadline used to be cached as an absolute time, and ``keep_for`` changed
        # the window without touching it - so a window that had been RAISED could
        # never be lowered again for the life of the session. Measured: set_nat(5)
        # (which raises the window to infinity) followed by set_nat(0) left the
        # table with no age rotation at all, freed only by the SIZE ceiling. Derived
        # live, a change to _rotate_s takes effect on the very next call.
        self._last_rotate = 0.0
        # Retired generations wait here to be freed by the WATCHDOG, not by the
        # capture thread. Dropping the last reference to a dict is O(1) in Python
        # but O(n) in CPython's teardown: freeing a 200 000-entry generation costs
        # ~7 ms (measured), and up to 22 ms in the engine. That is a stall in the
        # packet hot path, inside core._lock - in a tool whose entire job is to
        # inject a PRECISE amount of latency. So the rotation only moves a
        # reference; somebody else pays for the funeral.
        self._retired = []

    def get(self, key, default=None):
        value = self._new.get(key)
        if value is not None:
            return value
        value = self._old.get(key)
        return default if value is None else value

    def set(self, key, value):
        self._new[key] = value
        self._enforce_ceiling()

    def _rotate(self):
        """Retire a generation. Truly O(1): nothing is freed on this thread."""
        if self._old:
            self._retired.append(self._old)    # the watchdog frees it
        self._old = self._new
        self._new = {}

    def _enforce_ceiling(self):
        """The SIZE bound is checked on every write - a ``len()`` and a compare.

        It used to be checked only from ``_prune()``, which is throttled to once a
        second, so between two checks the table could take on a whole second of
        churn unopposed. Measured at 150 000 new flows/s: the table peaked at
        299 999 entries against a 200 000 ceiling - bounded, but 50% over the
        number the tests assert. A ceiling that only holds at the churn rates we
        happened to test is not a ceiling.

        The AGE rotation stays throttled (``maybe_rotate``): time passing is not
        urgent, a table filling up is.
        """
        if len(self._new) >= self._half:
            self._rotate()

    def keep_for(self, seconds):
        """Set the AGE window so a record survives at least ``seconds``.

        Takes effect at once, in BOTH directions. It used to only ever raise: the
        rotation deadline was cached as an absolute time and this never touched it,
        so once ``set_nat`` had pushed the window to infinity, ``set_nat(0)`` -
        which plainly means "back to the default" - could not bring it down again
        for the rest of the session, and the table was then freed only by its SIZE
        ceiling. Every GUI "Apply" runs these setters, so toggling NAT off was
        enough. See ``_last_rotate``.


        A record lives through one rotation and dies at the next, so the window is
        the MINIMUM lifetime: with the default 30 s an entry survives 30-60 s. That
        was fine while nothing configurable outlived it, and wrong the moment an
        impairment could be set to hold longer than the table remembers - a
        ``rst_cooldown`` of 120 s was measured resuming traffic after 30 s, because
        the record that said "still cut" had been retired.

        The SIZE ceiling is untouched and still enforced on every write, so a longer
        window cannot make the table bigger, only older: under churn it rotates on
        size long before the age window matters. That is why this is safe to raise
        as far as the field bounds allow (``nat_timeout`` reaches 24 h).
        """
        self._rotate_s = max(FLOW_ROTATE_S, float(seconds or 0.0))

    def maybe_rotate(self, now):
        """Retire a generation on AGE. O(1): the old dict is handed to the watchdog."""
        if len(self._new) < self._half and (now - self._last_rotate) < self._rotate_s:
            return False
        self._rotate()
        self._last_rotate = now
        return True

    def drain_retired(self):
        """Hand the retired generations to the caller, who pays for freeing them."""
        retired, self._retired = self._retired, []
        return retired

    def clear(self):
        # the caller may be the capture thread (reset_buckets), so the generations
        # go to the graveyard rather than being freed here
        if self._new:
            self._retired.append(self._new)
        if self._old:
            self._retired.append(self._old)
        self._new = {}
        self._old = {}
        self._last_rotate = 0.0

    def __len__(self):
        return len(self._new) + len(self._old)

    def __contains__(self, key):
        return key in self._new or key in self._old
