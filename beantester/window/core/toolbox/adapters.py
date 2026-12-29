"""Adapters: which way does the traffic of this computer go, and with which address?

The proxy is the first row whatever the order: "which way" is the same question, and a program that uses a proxy
connects to IT. The chosen one is remembered by the name the system keeps for it, not by its number, which can
change when an adapter is turned off and on.
"""
from typing import NamedTuple

from .... import capabilities
from ....i18n import T
from ....nettools import adapters, proxy
from ..rows import address_lines
from ..specs import Table
from .base import JobState, column, like, on_linux
from .details import details_table, limit_lines, say

LIST, DETAILS = "adapters", "adapter_details"
PROXY_KIND = adapters.Words("tools.adapters.kind.proxy")


class Read(NamedTuple):
    """The adapters and the proxy, read together."""
    adapters: adapters.Snapshot
    proxy: object                   # ``proxy.Reading``, None where a system has none to read


class ProxyRow(NamedTuple):
    """The proxy as a row of the list."""
    reading: object
    key: str = "proxy"
    up: bool = True
    internet: tuple = ()


def _read(_progress):
    return Read(adapters.read(), proxy.read() if capabilities.available("proxy") else None)


def _of(for_adapter, for_proxy):
    """What a column says: of an adapter, or of the proxy."""
    return lambda item: say(for_proxy(item.reading) if isinstance(item, ProxyRow) else for_adapter(item))


def _keys(words):
    return tuple(one.key for one in words if one.code is None)


class State(JobState):
    GO, STOP, READS, VIEW = "tools.adapters.refresh", "", True, "chosen"
    COPY, COPY_TIP = "tools.adapters.copy_report", "tips.tools_adapters_copy"

    def __init__(self, program, tool):
        super().__init__(program, tool)
        status = (*adapters.vocabulary(adapters.STATUS, adapters.STATUS_PREFIX), *proxy.STATES)
        kinds = (*adapters.vocabulary(adapters.KINDS, adapters.KIND_PREFIX), PROXY_KIND)
        self.tables = (
            Table(LIST, tool.title, (
                column(tool.id, "name", _of(lambda one: one.row.name, lambda _: T("tools.adapters.proxy.row")), 130,
                       tip="tips.tools_adapters_col_name_linux" if on_linux() else ""),
                column(tool.id, "status", _of(lambda one: adapters.status_words(one.row.status), proxy.state_words), 90,
                       says=_keys(status)),
                column(tool.id, "kind", _of(lambda one: adapters.kind_words(one.row.kind), lambda _: PROXY_KIND), 100,
                       says=_keys(kinds)),
                column(tool.id, "ipv4", _of(lambda one: one.first_ipv4(), proxy.first_server), 140,
                       says=like("255.255.255.255/32")),
                column(tool.id, "internet", lambda one: ", ".join(f"IPv{version}" for version in one.internet), 90)),
                row_key=lambda one: one.key, sort=adapters.RANKED, descending=False, fills="name",
                ink=lambda one: "" if one.up else "text_muted",
                empty_title="win.tool.empty", empty_text="tools.adapters.empty"),
            details_table(tool.id, DETAILS, "win.adapters.choose", lambda one: "bad" if one.tag else ""))

    def work(self):
        return _read

    def landed(self, result):
        """The one a person looked at, while it is there. Else the one the internet goes through."""
        if self.chosen.get(LIST) not in {one.key for one in self._all(result)}:
            self.chosen[LIST] = next((one.key for one in result.adapters.adapters), None)

    @staticmethod
    def _all(result):
        return (*([ProxyRow(result.proxy)] if result.proxy is not None else []), *result.adapters.adapters)

    def rows(self, table_id):
        if self.result is None:
            return ()
        if table_id == LIST:
            rows = adapters.sort(self.result.adapters.adapters, *self.order_of(LIST))
            return [ProxyRow(self.result.proxy), *rows] if self.result.proxy is not None else rows
        chosen = next((one for one in self._all(self.result) if one.key == self.chosen.get(LIST)), None)
        if chosen is None:
            return ()
        return proxy.details(chosen.reading) if isinstance(chosen, ProxyRow) else adapters.details(chosen)

    def outcome(self):
        """What a person mostly came for."""
        if not self.done:
            return None
        way = next((one for one in self.result.adapters.adapters if one.internet), None)
        return ("info", T("win.adapters.through", name=way.row.name)) if way else ("warn", T("win.adapters.no_way"))

    def actions(self, table_id, item):
        if table_id == DETAILS:
            return [*limit_lines(self.program, item.address, "tools.adapters.log_limited"), None,
                    *address_lines(self.program, item.address)]
        if isinstance(item, ProxyRow):
            text, name = proxy.report(item.reading), T("tools.adapters.proxy.row")
        else:
            text, name = adapters.adapter_report(item, self.result.adapters.read_at), item.row.name
        return [(T("tools.adapters.copy_adapter"),
                 lambda: self.program.copy(text, T("tools.adapters.adapter_logged", name=name)))]

    def report(self):
        parts = [adapters.report(self.result.adapters)]
        if self.result.proxy is not None:
            parts.append(proxy.report(self.result.proxy))
        return "\n\n".join(parts)

    def help(self):
        return ("tools.adapters.help_linux" if on_linux() else "tools.adapters.help_body",)
