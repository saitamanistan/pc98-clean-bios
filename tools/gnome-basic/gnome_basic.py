#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""GTK console input for the Unicorn BASIC ROM and its SDL VRAM display."""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk


def repo_root():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class GnomeBasic(Gtk.Application):
    def __init__(self, banks, font, emulator_python):
        super().__init__(application_id="org.saitamanistan.PC98Basic")
        self.banks = banks
        self.font = font
        self.emulator_python = emulator_python
        self.window = None
        self.entry = None
        self.status = None
        self.server = None
        self.connection = None
        self.temp_dir = None
        self.child = None

    def do_activate(self):
        if self.window is not None:
            self.window.present()
            return

        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_title("PC-98 BASIC — Console Input")
        self.window.set_default_size(520, 150)
        self.window.connect("close-request", self._close_requested)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)
        self.window.set_child(box)

        help_text = Gtk.Label(label=(
            "Enter a BASIC line and submit it to the running console. "
            "The SDL window shows the emulated VRAM screen."))
        help_text.set_wrap(True)
        help_text.set_xalign(0)
        box.append(help_text)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.append(row)
        self.entry = Gtk.Entry()
        self.entry.set_hexpand(True)
        self.entry.set_placeholder_text("PRINT 7/2")
        self.entry.connect("activate", self._submit)
        row.append(self.entry)

        button = Gtk.Button(label="Submit")
        button.connect("clicked", self._submit)
        row.append(button)

        self.status = Gtk.Label(label="Starting BASIC ROM…")
        self.status.set_xalign(0)
        box.append(self.status)
        self.window.present()

        try:
            self._start_emulator()
        except (OSError, ValueError) as exc:
            self.status.set_text("Could not start SDL/Unicorn: %s" % exc)
        GLib.timeout_add(100, self._poll_child)
        self.entry.grab_focus()

    def _start_emulator(self):
        for path, label in ((self.banks, "bank set"), (self.font, "font")):
            if not os.path.exists(path):
                raise OSError("%s does not exist: %s" % (label, path))

        self.temp_dir = tempfile.TemporaryDirectory(prefix="pc98-gnome-")
        socket_path = os.path.join(self.temp_dir.name, "submit.sock")
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(socket_path)
        self.server.listen(1)
        self.server.setblocking(False)

        root = repo_root()
        emulator = os.path.join(root, "tools", "pc98-basic", "pc98_basic.py")
        command = [self.emulator_python, emulator,
                   "--banks", self.banks,
                   "--font", self.font,
                   "--control-socket", socket_path]
        env = os.environ.copy()
        env.setdefault("SDL_VIDEO_X11_NETWM_BYPASS_COMPOSITOR", "1")
        self.child = subprocess.Popen(command, cwd=root, env=env)
        self.status.set_text("Starting emulator; SDL VRAM window will open…")

    def _submit(self, _widget):
        line = self.entry.get_text()
        if not line:
            self.status.set_text("Type a BASIC line first.")
            return
        if len(line) > 128:
            self.status.set_text("Input is limited to 128 characters.")
            return
        if any(not (" " <= char <= "~") for char in line):
            self.status.set_text("Only printable ASCII is supported by this console.")
            return
        if self.connection is None:
            self.status.set_text("Emulator is still starting; try Submit again shortly.")
            return

        packet = json.dumps({"op": "submit", "text": line},
                            separators=(",", ":")).encode("utf-8") + b"\n"
        try:
            self.connection.sendall(packet)
        except OSError as exc:
            self.status.set_text("Could not send input: %s" % exc)
            return
        self.status.set_text("Sent: %s" % line)
        self.entry.set_text("")

    def _poll_child(self):
        if self.server is not None and self.connection is None:
            try:
                self.connection, _ = self.server.accept()
                self.connection.setblocking(True)
                self.status.set_text("Connected. SDL is rendering the guest VRAM.")
            except BlockingIOError:
                pass
            except OSError as exc:
                self.status.set_text("Control connection failed: %s" % exc)

        if self.child is not None:
            result = self.child.poll()
            if result is not None:
                self.status.set_text("SDL/Unicorn stopped (exit status %d)." % result)
                self.child = None
                return False
        return True

    def _close_requested(self, _window):
        self._stop_emulator()
        return False

    def do_shutdown(self):
        self._stop_emulator()
        Gtk.Application.do_shutdown(self)

    def _stop_emulator(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if self.server is not None:
            self.server.close()
            self.server = None
        if self.child is not None:
            self.child.terminate()
            try:
                self.child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
            self.child = None
        if self.temp_dir is not None:
            self.temp_dir.cleanup()
            self.temp_dir = None


def main(argv=None):
    root = repo_root()
    default_font = os.path.join(root, "build", "font", "pc98font.bin")
    venv_python = os.path.join(root, ".venv", "bin", "python")
    default_emulator_python = (venv_python if os.path.isfile(venv_python)
                               else sys.executable)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banks", default=os.path.join(root, "build", "banks"),
                        help="built PC-98 bank set (default: build/banks)")
    parser.add_argument("--font",
                        default=os.environ.get("PC98FONT", default_font),
                        help="compact PC-98 font image (default: build/font/pc98font.bin; or PC98FONT)")
    parser.add_argument("--emulator-python",
                        default=os.environ.get("PC98_UNICORN_PYTHON",
                                               default_emulator_python),
                        help="Python with unicorn, pygame, and numpy installed")
    args = parser.parse_args(argv)
    app = GnomeBasic(os.path.abspath(args.banks), os.path.abspath(args.font),
                     args.emulator_python)
    return app.run([])


if __name__ == "__main__":
    sys.exit(main())
