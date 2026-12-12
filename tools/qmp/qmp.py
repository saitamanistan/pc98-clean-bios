#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
#
# This file is part of the pc98-clean-bios project and is released
# under the terms of the GNU General Public License, version 2 or
# (at your option) any later version.  See the LICENSE file in the
# repository root.

"""Minimal QMP (QEMU Machine Protocol) client, stdlib only.

Bench-side only: this is NOT part of the ROM.  It speaks just
enough QMP to drive the qemu-pc98 fork during BIOS/boot
verification: connect to a unix socket, perform the greeting and
qmp_capabilities handshake, run commands, and pass human-monitor
commands through.

Most agents should use the CLI wrapper (qmp_cli.py, same
directory) rather than this library; see tools/qmp/README.md.

Verified against the fork build of QEMU 11.0.93 (2026-12-09):
greeting/capabilities handshake, query-version, query-status,
query-machines, query-block, human-monitor-command, screendump
and quit all behave as this client expects.
"""

from __future__ import annotations

import json
import socket


class QMPError(Exception):
    """A QMP transport failure or an error response from QEMU."""


class QMPClient:
    """One synchronous QMP connection to a running QEMU instance.

    Asynchronous QMP events that arrive while waiting for a
    command response are collected in ``self.events`` and
    otherwise ignored; the verification tooling here only needs
    request/response.
    """

    def __init__(self, sock_path, timeout=10.0):
        self.sock_path = str(sock_path)
        self.timeout = timeout
        self.events = []
        self.greeting = None
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.settimeout(timeout)
        try:
            self._sock.connect(self.sock_path)
        except OSError as exc:
            self._sock.close()
            raise QMPError(
                "cannot connect to QMP socket %s: %s" % (self.sock_path, exc)
            ) from exc
        self._reader = self._sock.makefile("rb")
        greeting = self._read_message()
        if not isinstance(greeting, dict) or "QMP" not in greeting:
            self.close()
            raise QMPError("unexpected QMP greeting: %r" % (greeting,))
        self.greeting = greeting["QMP"]
        # Leave capabilities-negotiation mode; QEMU rejects almost
        # every other command until this succeeds.
        self.execute("qmp_capabilities")

    def _read_message(self):
        try:
            line = self._reader.readline()
        except OSError as exc:
            raise QMPError(
                "reading from QMP socket %s failed: %s" % (self.sock_path, exc)
            ) from exc
        if not line:
            raise QMPError("QMP connection closed by QEMU")
        try:
            return json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise QMPError("invalid JSON from QMP: %r" % (line,)) from exc

    def execute(self, command, arguments=None):
        """Run one QMP command and return its ``return`` value.

        Raises QMPError if QEMU answers with an ``error`` object
        or the connection breaks.
        """
        request = {"execute": command}
        if arguments:
            request["arguments"] = arguments
        payload = (json.dumps(request) + "\r\n").encode("utf-8")
        try:
            self._sock.sendall(payload)
        except OSError as exc:
            raise QMPError(
                "sending QMP command %r failed: %s" % (command, exc)
            ) from exc
        while True:
            message = self._read_message()
            if "return" in message:
                return message["return"]
            if "error" in message:
                raise QMPError(
                    "QMP command %r failed: %s" % (command, message["error"])
                )
            if "event" in message:
                self.events.append(message)
                continue
            # Anything else is not a response to this command; keep
            # waiting for one.

    def hmp(self, command_line):
        """Run one human-monitor command; returns its text output."""
        return self.execute(
            "human-monitor-command", {"command-line": command_line}
        )

    def close(self):
        try:
            self._reader.close()
        except Exception:
            pass
        try:
            self._sock.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False
