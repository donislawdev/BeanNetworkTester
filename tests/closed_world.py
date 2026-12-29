"""A computer without a network, for the tests that press the buttons of the tools.

Nothing of a test may reach the network, the driver or a connection of the computer it runs on, also when a
random hand finds the button of a tool. So every way out is answered here, at the lowest place there is: the
tools above it run as they are shipped, and one that comes later is closed in without a line here.
"""
import ipaddress
import os
import socket
import threading
import traceback

import tool_answers

from beantester import icmp, netlink, tcpreset
from beantester.nettools import diagnostics, sockets, tcphealth
from beantester.window.core.toolbox import base

SENDS = ("connect", "connect_ex", "send", "sendall", "sendto", "sendmsg")
TIMED_OUT = 0, icmp.IP_REQ_TIMED_OUT
WORKER = "tool-"                # how the thread of a tool is called, before the id of the tool


class ClosedWorld:
    """``found``: what tried to get out although nobody had pressed the button of the tool that sends it."""

    def __init__(self, patch):
        self.found, self.pressed = [], set()        # the ids of the tools whose button was pressed
        self._watch_the_buttons(patch)
        self._watch_the_threads(patch)
        # the tools are the same on every computer, also on one whose system lets this user send no ping
        patch.setattr(icmp, "supported", lambda: True)
        for way_out in SENDS:
            really = getattr(socket.socket, way_out, None)
            if really is not None:
                patch.setattr(socket.socket, way_out, self._locked(really, way_out), raising=False)
        patch.setattr(socket, "getaddrinfo", self._only_addresses(socket.getaddrinfo))
        patch.setattr(socket, "getnameinfo", self._refuse(socket.gaierror("no names in a test")))
        patch.setattr(icmp._System, "echo4", lambda *_a, **_k: (self._out(), (*TIMED_OUT, b"", 0))[1])
        patch.setattr(icmp._System, "echo6", lambda *_a, **_k: (self._out(), (*TIMED_OUT, b""))[1])
        # nor may it touch the driver and the connections of this computer
        patch.setattr(tcpreset, "reset", lambda *_a: tcpreset.Outcome(tcpreset.GONE))
        patch.setattr(diagnostics, "clean_up", lambda _opened: ["the driver of a test is not touched"])
        patch.setattr(sockets, "read", lambda *_a, **_k: tool_answers.made_up("sockets", "changed").snapshot)
        patch.setattr(tcphealth, "cycle", lambda requests, _watched: tcphealth.Result(
            tuple((request, None, tcphealth.GONE, None) for request in requests), {}))

    def _watch_the_buttons(self, patch):
        really = base.ToolState.go

        def go(state):
            if state.tool.sends:
                self.pressed.add(state.tool.id)
            really(state)
        patch.setattr(base.ToolState, "go", go)

    def _watch_the_threads(self, patch):
        """The thread of a tool belongs to it, and so does every thread that one starts."""
        really = threading.Thread.start

        def start(thread):
            above = getattr(threading.current_thread(), "of_tool", "")
            thread.of_tool = thread.name.removeprefix(WORKER) if thread.name.startswith(WORKER) else above
            really(thread)
        patch.setattr(threading.Thread, "start", start)

    def _out(self):
        """Something is about to be sent. By the tool a person asked, or it is a finding."""
        stack = [f for f in traceback.extract_stack() if f"beantester{os.sep}" in f.filename]
        by_a_tool = any(f"{os.sep}nettools{os.sep}" in f.filename for f in stack)
        if not (by_a_tool and getattr(threading.current_thread(), "of_tool", "") in self.pressed):
            where = " > ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in stack)
            self.found.append(f"something in the window tried to send to the network ({where})")

    def _locked(self, really, way_out):
        """What Linux is asked about itself goes through a socket too, to its kernel and no further. And
        connecting a UDP socket sends nothing: that is how the program learns its own address."""
        def send(sock, *args, **kwargs):
            if sock.family == netlink.AF_NETLINK or (way_out == "connect" and sock.type == socket.SOCK_DGRAM):
                return really(sock, *args, **kwargs)
            self._out()
            raise OSError("a test window sends nothing")
        return send

    def _only_addresses(self, really):
        """An address is not looked up anywhere. A name is asked of the network, so here nobody knows it."""
        def look_up(host, *args, **kwargs):
            try:
                ipaddress.ip_address(str(host).split("%")[0])
            except ValueError:
                self._out()
                raise socket.gaierror(socket.EAI_NONAME, "no names in a test") from None
            return really(host, *args, **kwargs)
        return look_up

    def _refuse(self, fault):
        def refuse(*_args, **_kwargs):
            self._out()
            raise fault
        return refuse
