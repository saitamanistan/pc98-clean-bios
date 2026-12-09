#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
#
# This file is part of the pc98-clean-bios project and is released
# under the terms of the GNU General Public License, version 2 or
# (at your option) any later version.  See the LICENSE file in the
# repository root.

"""Command-line driver for QMP sessions against the qemu-pc98 fork.

Bench-side only: this is NOT part of the ROM.  It exists so agents
verifying BIOS/boot behaviour do not each have to re-invent ad-hoc
QMP socket code.

``start`` launches one headless QEMU instance and records its PID,
QMP socket path and launch arguments in a per-session state
directory.  The other subcommands read that record and talk to the
recorded socket only.  ``quit`` stops the instance through the QMP
``quit`` command -- never by signalling processes -- and only
after verifying that the recorded PID is still the QEMU process
this tool started.

See tools/qmp/README.md for prerequisites, the full workflow and
the safety rule.  Verified against QEMU 11.0.93 (2026-12-09).
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qmp import QMPClient, QMPError  # noqa: E402

DEFAULT_QEMU = os.path.expanduser("~/qemu-pc98/build/qemu-system-i386")
DEFAULT_LDPATH = os.path.expanduser(
    "~/qemu-deps/usr/lib/x86_64-linux-gnu"
)
DEFAULT_MACHINE = "pc9821"
FLOPPY_FORMATS = {"d88", "fdi", "nfd", "raw"}


def die(message):
    print("qmp_cli: error: %s" % message, file=sys.stderr)
    sys.exit(1)


# ----------------------------------------------------------------
# Session records
#
# A session lives in <root>/<name>/ and holds:
#   session.json  PID, socket, QEMU path, machine, argv, start time
#   qmp.sock      the QMP unix socket (created by QEMU)
#   qemu.pid      QEMU's own pidfile
#   qemu.log      QEMU stdout/stderr for this instance
# ----------------------------------------------------------------


def session_root():
    override = os.environ.get("PC98_QMP_HOME")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg:
        return Path(xdg) / "pc98-qmp"
    return Path("/tmp/pc98-qmp-%s" % os.environ.get("USER", "user"))


def session_dir(name):
    return session_root() / name


def state_path(name):
    return session_dir(name) / "session.json"


def load_session(name):
    path = state_path(name)
    if not path.is_file():
        die(
            "no session %r (no state file at %s); run `start` first"
            % (name, path)
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        die("cannot read session state %s: %s" % (path, exc))


def save_session(name, state):
    path = state_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def connect(name, timeout=10.0):
    state = load_session(name)
    try:
        return QMPClient(state["socket"], timeout=timeout)
    except QMPError as exc:
        die(str(exc))


# ----------------------------------------------------------------
# start
# ----------------------------------------------------------------


def parse_floppy(spec):
    """Return None for an empty drive, else (path, format)."""
    if spec in ("empty", "none", "-"):
        return None
    path, fmt = spec, None
    if ":" in spec:
        head, _, tail = spec.rpartition(":")
        if head and tail in FLOPPY_FORMATS:
            path, fmt = head, tail
    if fmt is None:
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        fmt = ext if ext in FLOPPY_FORMATS else "raw"
    return path, fmt


def build_argv(args, sock, pidfile):
    argv = [
        args.qemu,
        "-machine",
        args.machine,
        "-display",
        "none",
        "-qmp",
        "unix:%s,server,nowait" % sock,
        "-pidfile",
        str(pidfile),
    ]
    if args.rom_dir:
        argv += ["-L", args.rom_dir]
    if len(args.floppy) > 2:
        die("at most two --floppy drives (units 0 and 1)")
    for unit, spec in enumerate(args.floppy):
        parsed = parse_floppy(spec)
        if parsed is None:
            argv += ["-drive", "if=floppy,unit=%d,readonly=on" % unit]
        else:
            path, fmt = parsed
            drive = "file=%s,if=floppy,unit=%d,format=%s" % (path, unit, fmt)
            if not args.floppy_rw:
                drive += ",readonly=on"
            argv += ["-drive", drive]
    if args.hdd:
        drive = "file=%s,if=ide,index=0,format=raw" % args.hdd
        if args.hdd_ro:
            drive += ",readonly=on"
        argv += ["-drive", drive]
    for extra in args.extra:
        argv += shlex.split(extra)
    return argv


def cmd_start(args):
    sdir = session_dir(args.session)
    if state_path(args.session).is_file():
        old = load_session(args.session)
        if pid_alive(old["pid"]):
            die(
                "session %r is already running (pid %d); "
                "quit it before starting another" % (args.session, old["pid"])
            )
        # Stale record of a process that is gone: clear it.
        for stale in sdir.iterdir():
            stale.unlink()
    sdir.mkdir(parents=True, exist_ok=True)
    sock = sdir / "qmp.sock"
    pidfile = sdir / "qemu.pid"
    log_path = sdir / "qemu.log"
    for stale in (sock, pidfile):
        if stale.exists():
            stale.unlink()

    argv = build_argv(args, sock, pidfile)

    env = dict(os.environ)
    if not args.no_ldpath:
        ldpath = args.ldpath or DEFAULT_LDPATH
        if os.path.isdir(ldpath):
            existing = env.get("LD_LIBRARY_PATH")
            env["LD_LIBRARY_PATH"] = ldpath + (":" + existing if existing else "")
        else:
            print(
                "qmp_cli: warning: LD_LIBRARY_PATH dir %s not found; "
                "continuing without it" % ldpath,
                file=sys.stderr,
            )

    log_file = open(log_path, "ab")
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env,
        )
    except OSError as exc:
        die("cannot launch %s: %s" % (args.qemu, exc))
    finally:
        log_file.close()

    # QEMU writes the pidfile once it is up; prefer it over the
    # Popen pid (they should be identical, but the pidfile is what
    # QEMU itself guarantees).
    pid = proc.pid
    deadline = time.time() + args.wait
    while time.time() < deadline:
        if proc.poll() is not None:
            tail = ""
            try:
                tail = log_path.read_text(
                    encoding="utf-8", errors="replace"
                )[-2000:]
            except OSError:
                pass
            die(
                "QEMU exited during startup (status %s); log tail:\n%s"
                % (proc.returncode, tail)
            )
        if pidfile.is_file():
            try:
                pid = int(pidfile.read_text(encoding="ascii").strip())
                break
            except (OSError, ValueError):
                pass
        time.sleep(0.1)

    state = {
        "pid": pid,
        "socket": str(sock),
        "qemu": args.qemu,
        "machine": args.machine,
        "argv": argv,
        "log": str(log_path),
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    save_session(args.session, state)

    # Confirm the instance answers QMP before declaring success.
    client = None
    last_error = None
    while time.time() < deadline:
        try:
            client = QMPClient(str(sock), timeout=5.0)
            break
        except QMPError as exc:
            last_error = exc
            time.sleep(0.2)
    if client is None:
        die(
            "QEMU (pid %d) started but QMP did not answer: %s\n"
            "The instance was left running and recorded in %s; "
            "inspect %s, or stop it with the `quit` subcommand once "
            "it answers." % (pid, last_error, state_path(args.session), log_path)
        )
    with client:
        status = client.execute("query-status")
    print(
        "session %r started: pid %d, machine %s, status %s"
        % (args.session, pid, args.machine, status.get("status"))
    )
    print("  QMP socket: %s" % sock)
    print("  log:        %s" % log_path)


# ----------------------------------------------------------------
# Subcommands that talk to a running instance
# ----------------------------------------------------------------


def cmd_status(args):
    state = load_session(args.session)
    with connect(args.session) as client:
        version = client.execute("query-version")
        status = client.execute("query-status")
    pkg = version.get("package", "")
    print(
        "session %r: %s (QEMU %d.%d.%d%s, pid %d, machine %s)"
        % (
            args.session,
            status.get("status"),
            version.get("qemu", {}).get("major", -1),
            version.get("qemu", {}).get("minor", -1),
            version.get("qemu", {}).get("micro", -1),
            (" " + pkg) if pkg else "",
            state["pid"],
            state["machine"],
        )
    )
    print(json.dumps({"query-version": version, "query-status": status}, indent=2))


def cmd_cmd(args):
    try:
        arguments = json.loads(args.args) if args.args else {}
    except ValueError as exc:
        die("--args is not valid JSON: %s" % exc)
    if not isinstance(arguments, dict):
        die("--args must be a JSON object")
    with connect(args.session) as client:
        try:
            result = client.execute(args.command, arguments)
        except QMPError as exc:
            die(str(exc))
    print(json.dumps(result, indent=2))


def cmd_hmp(args):
    with connect(args.session) as client:
        try:
            result = client.hmp(args.command_line)
        except QMPError as exc:
            die(str(exc))
    if result:
        sys.stdout.write(result if result.endswith("\n") else result + "\n")


def cmd_screendump(args):
    path = os.path.abspath(args.path)
    arguments = {"filename": path}
    if args.format:
        arguments["format"] = args.format
    with connect(args.session) as client:
        try:
            client.execute("screendump", arguments)
        except QMPError as exc:
            die(str(exc))
    if not os.path.isfile(path):
        die("screendump reported success but %s was not created" % path)
    print("screendump written: %s (%d bytes)" % (path, os.path.getsize(path)))


# ----------------------------------------------------------------
# quit -- the only subcommand that stops anything, and only ever
# the instance this tool started (see README.md, "Safety rule").
# ----------------------------------------------------------------


def cmd_quit(args):
    state = load_session(args.session)
    pid = state["pid"]
    sdir = session_dir(args.session)
    if not pid_alive(pid):
        _forget_session(args.session, keep_log=True)
        print(
            "session %r: pid %d is already gone; stale record removed"
            % (args.session, pid)
        )
        return
    # Guard against PID reuse: the live process must be the QEMU
    # this session started, i.e. its command line must name both
    # the QEMU binary and this session's QMP socket.
    try:
        cmdline = (
            Path("/proc/%d/cmdline" % pid)
            .read_bytes()
            .replace(b"\0", b" ")
            .decode("utf-8", "replace")
        )
    except OSError as exc:
        die("cannot inspect /proc/%d/cmdline: %s; refusing to act" % (pid, exc))
    if state["socket"] not in cmdline or os.path.basename(state["qemu"]) not in cmdline:
        die(
            "pid %d is alive but is not the QEMU instance recorded "
            "for session %r (its command line does not name the "
            "recorded QMP socket); refusing to touch it" % (pid, args.session)
        )
    try:
        with QMPClient(state["socket"], timeout=5.0) as client:
            client.execute("quit")
    except QMPError as exc:
        die(
            "QMP quit failed for session %r: %s (instance left running)"
            % (args.session, exc)
        )
    deadline = time.time() + 10.0
    while time.time() < deadline and pid_alive(pid):
        time.sleep(0.1)
    if pid_alive(pid):
        die(
            "sent QMP quit but pid %d is still alive after 10s; "
            "not signalling it -- inspect it manually" % pid
        )
    _forget_session(args.session, keep_log=True)
    print("session %r stopped (pid %d, via QMP quit)" % (args.session, pid))


def _forget_session(name, keep_log=False):
    sdir = session_dir(name)
    log_path = sdir / "qemu.log"
    kept = None
    if keep_log and log_path.is_file():
        kept = session_root() / ("%s.log" % name)
        try:
            log_path.replace(kept)
        except OSError:
            kept = None
    for child in list(sdir.iterdir()):
        try:
            child.unlink()
        except OSError:
            pass
    try:
        sdir.rmdir()
    except OSError:
        pass
    if kept is not None:
        print("  (QEMU log kept at %s)" % kept)


# ----------------------------------------------------------------
# Argument parsing
# ----------------------------------------------------------------


def make_parser():
    parser = argparse.ArgumentParser(
        prog="qmp_cli.py",
        description="Drive the qemu-pc98 fork via QMP for BIOS/boot "
        "verification. See tools/qmp/README.md.",
    )
    parser.add_argument(
        "--session",
        default="default",
        help="session name (default: %(default)s); each session is "
        "one QEMU instance started by this tool",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_start = sub.add_parser(
        "start",
        help="launch a headless fork instance and record its "
        "PID/QMP socket in the session (the only way instances "
        "managed by this tool come to exist)",
    )
    p_start.add_argument(
        "--qemu",
        default=DEFAULT_QEMU,
        help="qemu-system-i386 binary (default: %(default)s)",
    )
    p_start.add_argument(
        "--machine",
        default=DEFAULT_MACHINE,
        help="machine type (default: %(default)s; also pc9801)",
    )
    p_start.add_argument(
        "--rom-dir",
        default=None,
        help="directory passed as -L (pc98*.bin ROM images), e.g. "
        "the repo's build/roms; default: QEMU's built-in search path",
    )
    p_start.add_argument(
        "--floppy",
        action="append",
        default=[],
        metavar="SPEC",
        help="floppy drive, repeatable for units 0 and 1: an image "
        "path (format inferred from the extension, or appended as "
        "PATH:d88|fdi|nfd|raw), or 'empty' for an empty drive. "
        "Attached read-only unless --floppy-rw.",
    )
    p_start.add_argument(
        "--floppy-rw",
        action="store_true",
        help="attach floppy images writable (default: read-only, "
        "like ~/run-pc98.sh)",
    )
    p_start.add_argument(
        "--hdd",
        default=None,
        metavar="IMAGE",
        help="raw hard-disk image attached as IDE index 0 (writable "
        "unless --hdd-ro)",
    )
    p_start.add_argument(
        "--hdd-ro", action="store_true", help="attach the HDD image read-only"
    )
    p_start.add_argument(
        "--extra",
        action="append",
        default=[],
        metavar="ARGS",
        help="extra QEMU arguments, shell-split; repeat for each "
        "group, e.g. --extra '-icount shift=7,align=on,sleep=on'",
    )
    p_start.add_argument(
        "--ldpath",
        default=None,
        help="LD_LIBRARY_PATH entry for the fork's private libs "
        "(default: %s)" % DEFAULT_LDPATH,
    )
    p_start.add_argument(
        "--no-ldpath",
        action="store_true",
        help="do not touch LD_LIBRARY_PATH",
    )
    p_start.add_argument(
        "--wait",
        type=float,
        default=15.0,
        help="seconds to wait for QEMU/QMP startup (default: %(default)s)",
    )
    p_start.set_defaults(func=cmd_start)

    p_status = sub.add_parser(
        "status", help="query-status and query-version of the session instance"
    )
    p_status.set_defaults(func=cmd_status)

    p_cmd = sub.add_parser(
        "cmd", help="send one arbitrary QMP command and print its JSON result"
    )
    p_cmd.add_argument("command", help="QMP command name, e.g. query-block")
    p_cmd.add_argument(
        "--args",
        default=None,
        help='command arguments as a JSON object, e.g. '
        '\'{"keys":[{"type":"qcode","data":"ret"}]}\'',
    )
    p_cmd.set_defaults(func=cmd_cmd)

    p_hmp = sub.add_parser(
        "hmp",
        help="run one human-monitor command (info status, info "
        "qtree, sendkey ..., change floppy0 ...) and print its output",
    )
    p_hmp.add_argument("command_line", help="the HMP command line, quoted")
    p_hmp.set_defaults(func=cmd_hmp)

    p_dump = sub.add_parser(
        "screendump", help="capture the guest screen to a PPM/PNG file"
    )
    p_dump.add_argument("path", help="output file path")
    p_dump.add_argument(
        "--format",
        choices=["ppm", "png"],
        default=None,
        help="image format passed to QMP (default: QEMU's default)",
    )
    p_dump.set_defaults(func=cmd_screendump)

    p_quit = sub.add_parser(
        "quit",
        help="stop the session instance with the QMP quit command "
        "(only ever the instance this tool started and recorded; "
        "never signals or pattern-kills any process)",
    )
    p_quit.set_defaults(func=cmd_quit)

    return parser


def main(argv=None):
    args = make_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
