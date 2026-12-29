"""The session's connection log: one row per flow, and the eviction that caps it.

Carved out of ``engine.py`` on 2026-09-06, the same way ``damage.py`` was: this is
a store with its own state (rows, its own lock, its own sampling RNG) and its own
cap policy, and it was reachable only as seven methods on ``BeanEngine`` - which
had grown to 72.

**Why it may live behind one more attribute lookup.** The connection log is on the
per-packet path, so the question was asked before the move rather than after:
MEASURED 2026-07-29, disabling the WHOLE connection log is **1.012x** end to end
(the number and its conditions are in PROJECT_NOTES, "Gorace sciezki"). A feature
worth 1.2% of the pipeline cannot lose anything measurable to one attribute hop,
and the same section records that every remaining lever in this pipeline is
<= 1.02x. What is NOT negotiable is what the lock does and does not cover, so both
of those rules travel here in full, in the docstrings that carry their
measurements.

**Owner resolution stays on the engine.** ``process_for`` and ``pid_for`` arrive as
callables rather than being moved in with the rows, and that is deliberate: they
read the port table and the live socket map, both of which the engine swaps at
start and stop. A second reference to those, kept here and updated separately,
would be a new way for the two to disagree - and their two failure domains are
pinned by ``tests/test_owner_attribution.py``, which reads ``engine.py``.
"""
import heapq
import random
import threading
import time

from .ice import PROBE_FIRST, IceWatch
from .wallclock import WallClock


class ConnectionLog:
    """Flow rows for one session: ``flowkey -> dict``.

    A key is ``(local port, remote address, remote port, protocol)``, or ``(protocol,
    remote address)`` for what has no ports (a ping). The protocol is part of it because TCP
    and UDP on the same ports are two conversations: in one row their packets and bytes were
    added together under whichever name came last (DNS and HTTP/3 beside HTTPS do this).

    Threading, and it is not uniform - each rule is measured where it is written:

    * ``log``, ``charge``, ``snapshot``, ``trim`` and ``ice_tick`` take the lock.
    * ``credit_delivered`` deliberately does NOT - see its docstring.
    * Nor does the core's call scope, which looks a flow's row up through ``rows.get``
      (``BeanCore.read_call_flows_from``) to see whether it has carried STUN.
      On the CAPTURE thread, inside the core's lock - convention 20 again: taking this
      one there would put a lock order core -> log on the packet path. The ICE label
      it reads has one writer, ``log`` on that same thread, and ``trim`` (upkeep
      thread) removes rows in place, so one lookup sees a row or does not.

    The ICE column (``ice.IceWatch``) lives under the same lock: its state is per
    flow, it is written from ``log`` and forgotten with the rows, so one lock keeps
    the two from ever disagreeing about which flows exist.
    """

    # The cap IS the memory budget: 200k flows is what a long capture on a busy
    # machine needs if the tables are to show the session honestly instead of an
    # arbitrary slice. A row costs ~800 B with its key and address strings, so the
    # full log is ~150 MiB - MEASURED 2026-10-03 (CPython 3.14.7, tracemalloc,
    # rows made by log() itself: 785 B/row at 10k, 809 at 100k and 200k). It was
    # documented as ~350 B / 70-100 MB, and the cap was chosen on that figure
    # (performance review W-D7). A slotted row class would be smaller, but every
    # reader takes these rows as dicts (tables, CSV, repro, CLI).
    MAX_CONNS = 200_000
    EVICT_KEEP = 0.9                    # trim back to this fraction of the cap
    EVICT_SAMPLES = 2000                # stamps sampled to estimate the cutoff
    EVICT_CHUNK = 1000                  # rows deleted in one hold of the lock
    EVICT_PAUSE_S = 0.001               # between two of them, so the capture thread gets in

    def __init__(self, process_for, pid_for):
        self.rows = {}                  # connection log: flowkey -> stats
        self._lock = threading.Lock()
        # Sampling RNG for trim(). Deliberately NOT the engine's seeded RNG: that
        # one drives the packet decisions, so drawing from it here would make a
        # session's impairments depend on how often the table happened to be
        # trimmed - i.e. it would silently break reproducibility.
        self._rng_evict = random.Random(0)
        self._process_for = process_for
        self._pid_for = pid_for
        self._ice = IceWatch()
        # Rows that were ever in impairment scope, since clear(), and those of them that had a
        # packet there while the session changed traffic. One that was trimmed stays counted,
        # and counts again if its flow comes back as a new row.
        self.in_scope = self.affected = 0
        # Off while the session only watches: with nothing chosen every flow is in scope. A dropped
        # packet changes its flow all the same ("Reset now" in a session that watches).
        self.changing = True
        # Keys of the rows in scope that are not in ``affected`` yet. Beside the rows, because
        # one more key would double each of them (see ``log``).
        self._only_seen = set()
        # What time of day a row's ``first`` and ``last`` were. Noted where a session
        # begins (clear) and on every tick of the upkeep (trim), never per packet.
        self.clock = WallClock()

    def __len__(self):
        return len(self.rows)

    def clear(self):
        self.clock.note(time.monotonic(), time.time())
        with self._lock:
            self.rows.clear()
            self._ice.clear()
            self._only_seen.clear()
            self.in_scope = self.affected = 0

    def ice_tick(self, now):
        """The event log's line when the ICE path with the data changed, or ``None``
        (``IceWatch.tick``). For the UPKEEP thread: at most once a second it reads
        the few flows that are path candidates, under the lock, for microseconds."""
        with self._lock:
            return self._ice.tick(now)

    def snapshot(self, limit=200):
        """Rows of the connection log.

        ``limit=<int>``  the ``limit`` most recently active flows, newest first.
                         Uses ``heapq.nlargest``: O(n log limit), not a full sort
                         of a table that may hold 200 000 rows.
        ``limit=None``   every flow, UNSORTED - a pointer copy, cheap (see below).
                         This is what the virtualised tables ask for: they sort by
                         the column the user picked anyway, so sorting here as well
                         was the same work done twice per refresh.

        The copy is taken under the lock; any sorting happens outside it. A sort
        under the lock would stall the CAPTURE thread, and a stalled capture
        thread means WinDivert is queueing the user's packets into a void. THAT is
        why the sort is outside - not the cost of the copy, which is small:

        Measured 2026-07-21 (Win11 AMD64, CPython 3.14.6, synthetic rows, median of
        7): the pointer copy is **0.7 ms at the 200k cap** and 2.4 ms at 500k, while
        a full sort of the same 200k rows through ``views.filter_sort_connections``
        is ~29 ms. An earlier revision of this docstring claimed ~25 ms for the copy
        and ~100 ms for the sort; neither reproduced.
        """
        with self._lock:
            values = list(self.rows.values())
        if limit is None:
            return values
        return heapq.nlargest(limit, values, key=lambda c: c["last"])

    def packets_of(self, key):
        """``(captured, in impairment scope, when the row began)`` of the flow ``key``, or
        None when the log has no row for it (the capture never saw it). The third tells
        two readings of one row from those of a row and the one after it.

        For the Tools tab, whose tools say what the session does to THEIR packets
        from this log rather than guessing from the settings - a guess is how two
        surfaces came to contradict each other once (``gui/scope.py``). One lookup
        under the lock, once per ping: nothing on the packet path waits for it.
        """
        with self._lock:
            row = self.rows.get(key)
            return None if row is None else (row["packets"], row["scoped_packets"], row["first"])

    def trim(self):
        """Evict the oldest flows once the log outgrows its cap.

        Runs on the UPKEEP thread, never on the capture thread, and holds the lock
        only for moments. The old version sorted the whole table from inside
        ``log()`` - i.e. on the capture thread, under the lock. At the previous
        2000-row cap nobody could feel it; at 200 000 it is a ~300 ms freeze of the
        capture thread, and a frozen capture thread means WinDivert is quietly
        queueing (and then dropping) the user's packets.

        The rows to go are found outside the lock and deleted ``EVICT_CHUNK`` at a time,
        each asked again. Found and deleted in one hold, they held the capture thread for
        up to 14.7 ms on Linux, where it otherwise waits 1.4 ms at most (MEASURED
        2026-12-23 at the cap). The cutoff is an estimate, so the table lands near - not
        exactly on - ``EVICT_KEEP``; for dropping stale flows that is good enough.

        Called every tick, so it also keeps the rows' clock true (``wallclock.py``).
        """
        self.clock.note(time.monotonic(), time.time())
        with self._lock:
            if len(self.rows) <= self.MAX_CONNS:
                return
            # pointer copies, not deep ones: cheap even at 200k. They also keep the rows
            # deleted below alive until this returns, so nothing is FREED under the lock.
            keys, values = list(self.rows), list(self.rows.values())
        # ---- outside the lock: estimate the activity cutoff from a sample ----
        target_drop = len(values) - int(self.MAX_CONNS * self.EVICT_KEEP)
        if target_drop <= 0:
            return
        sample = [values[self._rng_evict.randrange(len(values))]["last"]
                  for _ in range(min(self.EVICT_SAMPLES, len(values)))]
        sample.sort()
        index = int(len(sample) * target_drop / len(values))
        cutoff = sample[min(index, len(sample) - 1)]
        # The cutoff is a SAMPLED estimate and the comparison is inclusive, so
        # rows sharing one timestamp all fall on the same side of it. With
        # enough ties that is far more than the estimate intended - and with
        # every row on one stamp it is the WHOLE table. Measured against a
        # 1000-row cap: 1200 rows trimmed to 0 instead of 900.
        #
        # Not reachable from ordinary traffic on this machine (time.monotonic()
        # resolves to ~100 ns here, so a 1200-row burst still produced 865
        # distinct stamps and trimmed correctly), but it costs one slice to
        # make the estimate incapable of emptying the log, and a coarser clock
        # is a platform property this code should not have to rely on.
        doomed = [k for k, c in zip(keys, values, strict=True) if c["last"] <= cutoff][:target_drop]
        # ---- the lock again, a moment at a time --------------------------------
        for start in range(0, len(doomed), self.EVICT_CHUNK):
            with self._lock:
                # In one hold with its rows: a flow that comes back in between would meet
                # the ICE state of the row it lost.
                self._ice.forget(self._drop_idle(doomed[start:start + self.EVICT_CHUNK], cutoff))
            time.sleep(self.EVICT_PAUSE_S)

    def _drop_idle(self, keys, cutoff):
        """Delete those of ``keys`` still silent since ``cutoff`` and return them. The caller
        holds the lock.

        Asked again, because the list was made without it: a flow may have carried a
        packet since, or its key may belong to the session after (``clear``)."""
        gone = []
        for key in keys:
            row = self.rows.get(key)
            if row is not None and row["last"] <= cutoff:
                del self.rows[key]
                self._only_seen.discard(key)
                gone.append(key)
        return gone

    def log(self, key, remote_ip, remote_port, local_port, is_out, size, now,
            proto="IP", dropped=False, scoped=False, packet=None):
        """Count one packet on its flow's row, creating the row on the first.

        ``packet`` is what the ICE column reads (``ice.IceWatch.observe``): the bytes
        as the application sent them, so the caller passes it BEFORE any corruption.
        A row is read only while ``ice_n`` is above zero - a UDP row starts at
        ``ice.PROBE_FIRST``, any other at 0 - so a flow that is done costs one dict
        read per packet.
        """
        if key is None:
            return
        with self._lock:
            c = self.rows.get(key)
            if c is None:
                # NO eviction here: trimming is the upkeep's job (trim()).
                # Doing it on the capture thread meant a new flow could pay for a
                # full sort of the table while holding the lock.
                # bytes/bytes_in/bytes_out are what this flow OFFERED (captured);
                # sent/sent_in/sent_out are what actually went back on the wire.
                # The two used to be one set of numbers under headings the session
                # panel used for delivered - a row could read 5 122 600 B received
                # while the application got 409 600 B.
                # 21 keys, in ONE constructor call, and the count has a ceiling that
                # is not obvious: MEASURED 2026-11-04 (CPython 3.14.10 and 3.15.2,
                # tracemalloc, rows made here, 10k-200k of them, ``internal_tools``
                # probes ``2026-11-04-ice-path``), the two
                # ICE keys cost nothing - 705-729 B a row at 18 keys and at 20 - while
                # a 22nd key costs 454 B more on every row: the table doubles.
                # MEASURED again 2026-11-09 for the 21st (CPython 3.15.2, 200k rows
                # from one constructor call): 679.0 B at 20 keys, 680.3 at 21, 1048.3
                # at 22. This row is FULL: the next key doubles every row's table.
                c = dict(remote_ip=remote_ip, remote_port=remote_port,
                         local_port=local_port, proto=proto, packets=0, bytes=0,
                         bytes_in=0, bytes_out=0, sent=0, sent_in=0, sent_out=0,
                         dropped=0, first=now, last=now,
                         dir="", scoped=False, scoped_packets=0,
                         proc=self._process_for(local_port),
                         pid=self._pid_for(local_port),
                         ice="", ice_n=PROBE_FIRST if proto == "UDP" else 0)
                self.rows[key] = c
            elif not c["proc"] and local_port is not None:
                # the socket may not have been in the table yet when the flow
                # appeared - try again while packets keep coming, otherwise the
                # row would stay a "?" forever (resolve the pid on the same retry).
                # Not for a row with no local port - a ping, keyed by its peer: the
                # owner is looked up BY PORT, so that retry could never succeed and
                # cost two lookups for every packet (performance review W-A8).
                c["proc"] = self._process_for(local_port)
                if not c.get("pid"):
                    c["pid"] = self._pid_for(local_port)
            c["packets"] += 1
            c["bytes"] += size
            if is_out:
                c["bytes_out"] += size
            else:
                c["bytes_in"] += size
            if dropped:
                c["dropped"] += 1
            # scoped is STICKY: once a flow has been in impairment scope it stays
            # marked, for the life of the session's connection log. It is the audit
            # answer to "was this connection impaired", not "is its port in the
            # target set right now" - those differ the instant a socket closes, and
            # a browser closes hundreds a minute. A live check flipped every
            # finished flow to "not impaired" the moment it closed (its ephemeral
            # port left the socket table), so a run that impaired all of chrome read
            # as a table full of "no". The row highlight
            # (gui/pages/conns.py::_tag_of) reads this same stored record, so the
            # colour and the "impaired?" column can never disagree.
            #
            # scoped_packets counts them, because the answer is not always the
            # flow's: the call scope splits ONE flow (a call's checks and its media
            # share a port pair), and a process target set mid-session leaves the
            # packets before it out. The flag alone read "yes" for a call whose
            # media all passed. Both come from this packet's own verdict.
            if scoped:
                if not c["scoped"]:
                    c["scoped"] = True
                    self._enters_scope(key, self.changing or dropped)
                elif self._only_seen and (self.changing or dropped) and key in self._only_seen:
                    self._only_seen.discard(key)
                    self.affected += 1
                c["scoped_packets"] += 1
            c["last"] = now
            c["dir"] = "out" if is_out else "in"
            if c["ice_n"] > 0 and packet is not None:
                try:
                    self._ice.observe(c, key, packet.raw, is_out)
                except Exception as _exc:
                    # This is the CAPTURE thread: an exception here would end the
                    # session. A label is worth less than that - this flow is not
                    # read again, and the failure is recorded once.
                    c["ice_n"] = 0
                    from . import crashlog
                    crashlog.once("connlog.ice", _exc)

    def _enters_scope(self, key, changed):
        """The first packet of a row in scope. The caller holds the lock."""
        self.in_scope += 1
        if changed:
            self.affected += 1
        else:
            self._only_seen.add(key)

    def credit_delivered(self, key, size, is_out):
        """Credit bytes that actually went back on the wire to their flow's row.

        Whether they count toward the session's scoped totals is NOT asked here: the
        row's flag says "some packet of this flow was in scope", and a call scope
        puts a call's checks in scope while its media pass, so the flag counted all
        of the media as targeted traffic. The packet's own verdict rides through the
        delay queue to ``engine._log_delivered`` instead.

        Called from the INJECT thread, once per delivered packet, and deliberately
        WITHOUT the lock - the same reasoning as ``SocketWatcher.pid_for`` (see
        convention 20): taking a maintenance lock on a per-packet path puts that
        path in the queue behind the upkeep's trimming. Measured with the lock:
        160.4k -> 152.0k pkt/s on the synthetic path, a 5% regression bought for
        nothing.

        Safe because ``sent``/``sent_in``/``sent_out`` have exactly ONE writer -
        this thread. The capture thread creates the row (with these at 0) BEFORE
        the packet is queued, and never touches them again; readers only ever read
        them, and an int rebind is atomic, so a reader sees the old value or the
        new one, never a torn one. Any other counter shared with the capture thread
        still goes through ``charge()``, which does take the lock.

        A row can be missing when the upkeep trimmed the flow while its packet
        sat in the delay queue. Then there is nothing to credit, and the row is
        gone from the table anyway.
        """
        if key is None:
            return
        c = self.rows.get(key)
        if c is None:
            return
        c["sent"] += size
        if is_out:
            c["sent_out"] += size
        else:
            c["sent_in"] += size

    def charge(self, key, field, n=1):
        """Add to one counter on one flow's row (no row = nothing to charge).

        For losses discovered AFTER the capture thread has moved on: a queue that
        overflowed, a session that ended with packets still parked, an injection
        that failed. Those never reached the row before, so a flow could show
        `dropped=0` in a session that threw 5 500 of its packets away.
        """
        if key is None:
            return
        with self._lock:
            c = self.rows.get(key)
            if c is not None:
                c[field] += n
