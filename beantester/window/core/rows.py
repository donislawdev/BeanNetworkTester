"""What can be done with one connection of the list."""
from ...gui import field_actions
from ...i18n import T
from ...views import term_for, with_term
from ..words import short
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
        (T("win.row.only_program", name=short(name)) if named else T("menu.target_process"),
         able(named, lambda: field_actions.target_process(app, name))),
        (T("win.row.not_program", name=short(name)) if named else T("menu.leave_process_alone"),
         able(named, lambda: field_actions.leave_process_alone(app, name))),
        (T("win.row.only_server"), able(ip and not program.form.locked("dst_ip"), lambda: limit_to(program, row))),
        (T("menu.block_ip"), able(ip, lambda: field_actions.block_ip_address(app, ip))),
        (T("menu.reset_connection"),
         able(field_actions.can_reset(row), lambda: field_actions.reset_connection(app, row))),
    ]
