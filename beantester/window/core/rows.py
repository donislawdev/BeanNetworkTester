"""What can be done with a row: the lines of its menu, for the connections and for the tools."""
from ...gui import field_actions
from ...i18n import T
from ...nettools import Refused
from ...views import term_for, with_term
from ..words import short
from .pages import tool_page
from .tables import NO_NAME, port_text, program_name


def _narrow(program, row, column, hide):
    """The search for the value in this cell, written where it can be read, changed and cleared."""
    listed = program.connections
    # a name has to be told apart from longer ones, anything else is asked for as it is
    everything = program.session.engine.connections_snapshot(limit=None) if column == "proc" else ()
    term = term_for(row, column, hide, everything, listed.names)
    if term:
        listed.search(with_term(listed.query, term))


def _searchable(program, row, column):
    """Can the search look for the value in this cell?"""
    if column == "proc" and row["proc"] == NO_NAME:
        return False
    return bool(term_for(row, column, False, (), program.connections.names))


def limit_to(program, row):
    """Only the server at the other end of this connection is affected from now on. A connection without a
    port (ICMP) means the whole server."""
    ip, port = str(row.get("remote_ip") or ""), port_text(row, "remote_port")
    program.form.put_all({"dst_ip": ip, "dst_port": port})
    program.log.say(f"{T('log.dest_set')}: {ip}{port and ':' + port}")
    program.say_not_applied()


def address_lines(program, address):
    """What the tools can find out about an address."""
    from ...nettools import ping        # with the first menu, not with the first window

    def can_be_pinged():
        try:
            return bool(address and ping.parse(address).address) and program.tools.missing("ping") is None
        except Refused:
            return False
    return [(T("menu.ping_address"),
             (lambda: program.tools.open_with("ping", start=True, address=address)) if can_be_pinged() else None),
            (T("tools.devices.menu.ports"),
             (lambda: program.tools.open_with("portscan", address=address)) if address else None)]


def server_lines(program, ip, port):
    """Affect only this server from now on, or cut it off. ``port`` = "" means all of it."""
    app, row = program.app, {"remote_ip": ip, "remote_port": port or None}
    return [(T("win.row.only_server"), (lambda: limit_to(program, row)) if ip and not program.form.locked("dst_ip") else None),
            (T("menu.block_ip"), (lambda: field_actions.block_ip_address(app, ip)) if ip else None)]


def health_line(program, proto, ip, state, request):
    """What the TCP stack measures for this connection. ``request()`` says which one it is."""
    from ...nettools import tcphealth       # like the ping below
    offered = tcphealth.watchable(proto, ip, state) and program.tools.missing("tcphealth") is None
    return (T("menu.show_tcp_health"), (lambda: _watch(program, request())) if offered else None)


def _watch(program, request):
    program.tools.state("tcphealth").ask(request)
    program.go(tool_page("tcphealth"))


def _logged(row):
    """A connection of the log. It names no address of this computer: the tool finds it by the rest."""
    from ...nettools.tcphealth import Request
    from ...tcpreset import Target
    return Request(str(row.get("proc") or ""), row.get("pid") or None,
                   target=Target(int(row["local_port"]), str(row["remote_ip"]), int(row["remote_port"])))


def program_lines(program, name):
    """Affect this program only, or everything but this one. ``name`` = "" when nobody knows it."""
    app = program.app
    return [(T("win.row.only_program", name=short(name)) if name else T("menu.target_process"),
             (lambda: field_actions.target_process(app, name)) if name else None),
            (T("win.row.not_program", name=short(name)) if name else T("menu.leave_process_alone"),
             (lambda: field_actions.leave_process_alone(app, name)) if name else None)]


def actions(program, row, column, title, said):
    """[(words, what it does)], ``None`` = a line between them, ``(words, None)`` = not possible here.

    ``title`` is the name of the column the menu was opened on and ``said`` what its cell says."""
    app, ip = program.app, str(row.get("remote_ip") or "")
    name = program_name(row, program.connections.names)
    if column == "proc":        # the name that stands in the menu, also when the port has another owner by then
        row = {**row, "proc": name}
    named, searchable = name != NO_NAME, _searchable(program, row, column)
    if column == "scoped":      # the cell shows a share, the search knows only yes and no
        said = T("conns.yes" if row.get("scoped") else "conns.no")

    def able(yes, call):
        return call if yes else None

    def words(this, any_value):
        return T(this, value=short(said), column=title) if searchable else T(any_value)

    return [
        (T("menu.copy_ip"), able(ip, lambda: program.copy(ip, T("win.col.remote_ip")))),
        None,
        (words("menu.show_only_this", "menu.show_only"),
         able(searchable, lambda: _narrow(program, row, column, False))),
        (words("menu.hide_this", "menu.hide_these"), able(searchable, lambda: _narrow(program, row, column, True))),
        None,
        *program_lines(program, name if named else ""),
        *server_lines(program, ip, port_text(row, "remote_port")),
        (T("menu.reset_connection"),
         able(field_actions.can_reset(row), lambda: field_actions.reset_connection(app, row))),
        None,
        health_line(program, row.get("proto"), ip, "", lambda: _logged(row)),
        *address_lines(program, ip),
    ]
