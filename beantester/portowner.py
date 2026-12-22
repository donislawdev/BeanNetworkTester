"""Whose a local port is, right now.

Two things in a session ask: every connection row, for its process and pid, and the target,
for the ports it impairs. Two sources can answer, and both are held here:

* ``table`` - the polled port table (``portmap``), always there;
* ``watcher`` - the live map fed by the driver's socket events (``socketwatch``), only while
  a session that has such events is running.

The engine keeps what is not about ports: its locks, which session may retire a watcher, and
the moment the target moves from one source to the other.
"""
from . import capture_backend, crashlog, portmap
from .socketwatch import SocketWatcher


class PortOwners:
    """The table, this session's live map, and the choice between them."""

    def __init__(self):
        self.table = portmap.default_table()
        # Set by ``watch`` and cleared by ``detach``, both from the thread that starts or
        # stops a session; every other thread reads it ONCE into a local.
        self.watcher = None

    def source(self):
        """The socket table targeting resolves against: the live SOCKET-event map
        when this session has one, else the polling port table (no real WinDivert,
        or the SOCKET handle could not open). Both expose the same read surface, so
        this is the single place the choice is made.

        Read ONCE: a STOP clears the watcher from another thread, and a second read
        would hand targeting None for a table.
        """
        watcher = self.watcher
        return self.table if watcher is None else watcher

    def process_for(self, local_port):
        """Process name owning ``local_port`` right now ("" when unknown).

        Resolved HERE, at capture time, and stored in the connection record: the
        GUI used to look the port up when it *displayed* the row, seconds later,
        by which time the socket was long closed - which is why the process
        column was mostly "?" even when running as Administrator.
        """
        try:
            # NOTHING here may reach the OS - this is the capture thread. The pid comes
            # from pid_for (live socket map first, poller second) and the NAME comes
            # from the cache with cheap=True: never a refresh, never a psutil call.
            # process_for_port() used to be called instead, and its allow_refresh=False
            # was load-bearing for the same reason - left on, it would call
            # refresh_if_stale(miss=True) for every unknown port, i.e. four iphlpapi
            # calls (sometimes a psutil walk) in the packet path, measured at ~16 a
            # second against synthetic traffic. The watchdog keeps the table fresh and
            # warms the names instead, exactly as it already does eviction and rotation.
            #
            # A brand-new pid can therefore reach the row BEFORE its name does: the
            # watcher supplies the pid instantly, while the name waits for the
            # watchdog's warm_names. That is the honest split - a PID with no name yet
            # is still an answer, and _log_conn keeps retrying the name while packets
            # arrive, so the row fills itself in rather than staying "?" for ever.
            pid = self.live_pid(local_port)
            if pid is None:
                return ""
            return self.table.name_of(pid, cheap=True)
        except Exception as _exc:
            # once(), not note(): this is the capture thread. A port table that
            # started failing turns every row's process into "?" - worth one
            # traceback, not one per packet.
            crashlog.once("engine.ports", _exc)
            return ""

    def pid_for(self, local_port):
        """PID owning ``local_port`` right now (None when unknown).

        Resolved at capture time and stored, because the socket is usually gone by the
        time the row is displayed - and asked of the LIVE socket-event map first, the
        poller second. That order is the point: the poller is a snapshot taken a few
        times a second, so a flow that opens AND finishes inside one refresh interval
        left a row with no owner at all, and short-lived connections are exactly what
        this tool gets pointed at. The watcher is told the owner BEFORE the SYN reaches
        the NETWORK layer - measured 2026-07-28 at 0.018-0.027 ms ahead, 10 runs out of
        10 - so the row can usually be stamped from its first packet. "Usually": that
        margin is the gap at the DRIVER, and whether the watcher's own handling fits
        inside a few tens of microseconds is not measured (see socketwatch.py).

        Neither path may touch the OS from here - this is the capture thread. The
        watcher lookup is a lock-free dict read (see ``SocketWatcher.pid_for``) and the
        poller's is a plain ``get`` on an already-cached map. Guarded by
        ``tests/test_hot_path.py``.
        """
        try:
            return self.live_pid(local_port)
        except Exception as _exc:
            crashlog.once("engine.ports.pid", _exc)
            return None

    def live_pid(self, local_port):
        """The owning pid: live socket map first, poller second. MAY RAISE.

        Deliberately without a handler of its own, because its two callers are two
        different FAILURE DOMAINS and each has to be able to report for itself: a
        broken pid lookup is ``engine.ports.pid``, a broken name lookup is
        ``engine.ports``. Wrapping it here collapsed both into one record and
        ``tests/test_processes.py::test_engine_records_a_broken_port_table_instead_of_going_quiet``
        caught exactly that - a port table that broke would have reported half of what
        it does now.
        """
        watcher = self.watcher      # read ONCE: stop() clears it concurrently
        if watcher is not None:
            pid = watcher.pid_for(local_port)
            if pid is not None:
                return pid
        return self.table.pid_for(local_port)

    def watch(self, real_windivert, socket_source, open_with_retry):
        """Start the live socket-event map for this session, when one is available.

        Runs only on the REAL WinDivert path (or with an injected source, for
        tests): the SOCKET-layer handle needs the same driver the NETWORK handle
        does. On the synthetic/simulate path there is nothing to open, so the engine
        keeps using the polling port table - the testable-without-WinDivert contract
        holds. This method only keeps the map LIVE; pointing targeting at it is
        the engine's job (``BeanEngine._bind_targeting``).

        Failure to open the SOCKET handle DEGRADES to the poller; it does not fail
        the session. A tester who cannot open a second handle still gets impairment
        via the (racier) polling path, not a dead session - and it is recorded, not
        swallowed: the failure is RETURNED, and ``BeanEngine.start`` records it once the
        NETWORK handle has opened and the capture thread drains it (see there for
        why not before). None otherwise.
        """
        factory = None
        if socket_source is not None:
            factory = socket_source if callable(socket_source) else (lambda: socket_source)
        elif real_windivert:
            # None when the platform's driver has no event source this map can
            # rest on - then the session polls the table, as it does on any path
            # without one (see capture_backend).
            factory = capture_backend.current().socket_source_factory()
        if factory is None:
            self.watcher = None
            return None
        watcher = SocketWatcher(names=self.table, source_factory=factory)
        # SUBSCRIBE FIRST, THEN SNAPSHOT. The other order looks equally sensible and
        # has a hole in it: a socket created between the snapshot being collected and
        # the event source being opened is in NEITHER - the snapshot predates it and
        # no event announced it - so it stays unknown until a later reconcile, which
        # for a short-lived connection is for ever. REPRODUCED 2026-08-04 by opening
        # a connection inside that window: the flow was never in scope, while the
        # connection table still named an owner for it (from the poller), which is
        # exactly the reported symptom.
        #
        # This order has no hole: anything created before the snapshot is IN the
        # snapshot, anything created after it is announced by an event. The overlap
        # is already handled - reconcile applies a snapshot entry only when the
        # snapshot was collected after whatever an event last said about that port.
        #
        # ...and PUBLISHED BEFORE THE THREAD EXISTS, which is what makes that
        # reordering safe. STOP stops whatever `self.watcher` points at, so
        # a watcher running while the attribute is still None is a thread with an
        # open WinDivert handle that nothing will ever stop - precisely the leak
        # convention 20 exists to prevent. Assigning after the bootstrap widened
        # that window from one statement to a whole port-table walk, and
        # `test_concurrency_chaos.py::test_the_socket_watcher_survives_start_stop_cycles`
        # caught it. Same shape as `_LIVE_ENGINES.add(self)` in the engine's start.
        self.watcher = watcher
        try:
            open_with_retry(watcher.start)
        except Exception as exc:
            # Stopped, not only dropped: a start that failed past the open (its
            # thread would not start) holds an open handle nothing else will close.
            watcher.stop()
            self.watcher = None
            return exc
        # Bootstrap from the current socket table, so connections OPEN before this
        # session are known from the first packet (events only announce NEW sockets).
        with crashlog.quiet("engine.socketwatch.bootstrap"):
            self.table.refresh(force=True)
            # collected(), not snapshot(): the watcher weighs this data against what
            # its own events say, so it needs to know WHEN the data was gathered.
            ports, collected_at = self.table.collected()
            watcher.reconcile(ports, collected_at)
        return None

    def detach(self):
        """Hand the live map over to whoever stops it; from here the table answers alone."""
        watcher, self.watcher = self.watcher, None
        return watcher

    def keep_fresh(self):
        """The watchdog's tick. Returns the watcher when its reader has died, else None.

        Keeping the socket table fresh is maintenance, so it belongs to that thread: the
        capture thread must not pay for it. ``process_for`` reads the table without ever
        rebuilding it, so this tick is what makes the process column work at all.
        """
        self.table.refresh_if_stale()
        # ...and put the NAMES in the cache too, because the capture thread
        # is only allowed to read it, never to fill it. Without this the
        # connection log's process column is empty for every session that
        # has no target set - which is most of them, and which is the exact
        # bug the column was added to fix.
        self.table.warm_names()
        # Safety net for the socket map: fold the fresh snapshot in, so a
        # missed CLOSE ages out and a connection open before the watcher (or
        # dropped under load) is still picked up. The events are the live
        # signal; this is the belt to their braces.
        #
        # Half of these ticks hand over a snapshot the PREVIOUS tick already
        # applied (measured: 10 of 20, because refresh_if_stale rebuilds every
        # 0.30 s while this loop runs every 0.20 s), so the collection time
        # travels with the data, and both halves skip a collection they have
        # already been through: warm_names by the map, SocketWatcher.reconcile
        # by its time (performance review W-B4). collected() is a reference.
        #
        # Read ONCE into a local, like live_pid does: stop() clears this
        # attribute from another thread, and reading it twice lets the
        # second read be None. The AttributeError landed in the tick's
        # except and left a crash record for an ORDINARY stop.
        watcher = self.watcher
        if watcher is None:
            return None
        if watcher.died:
            return watcher
        ports, collected_at = self.table.collected()
        watcher.reconcile(ports, collected_at)
        return None
