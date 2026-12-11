# tools/qmp — QMP driver for the qemu-pc98 fork

Bench-side tooling only: **not part of the ROM.** These scripts speak
QMP (QEMU Machine Protocol) to the qemu-pc98 fork so that agents
verifying BIOS/boot behaviour do not each have to re-invent ad-hoc
socket code. Everything is Python 3 standard library only.

| File         | Role                                                        |
| ------------ | ----------------------------------------------------------- |
| `qmp.py`     | Minimal QMP client library (connect, handshake, execute, HMP passthrough). |
| `qmp_cli.py` | Session-based CLI: `start`, `status`, `cmd`, `hmp`, `screendump`, `quit`. |

Verified against the fork build of **QEMU 11.0.93** on 2026-12-09:
greeting/`qmp_capabilities` handshake, `query-version`,
`query-status`, `query-machines`, `query-block`,
`human-monitor-command`, `screendump` and `quit` all work over a
unix socket. There are no PC-98-specific QMP commands — the fork
answers stock QEMU 11 QMP; PC-98 device state is visible through
HMP (`info qtree` shows e.g. `pc98-pcihost`, `pc98-coregraph`).
Note: `query-devices` does not exist in this build; use
`hmp "info qtree"` instead.

## Safety rule (read this first)

- `start` records the PID, QMP socket path and launch arguments of
  the instance **it started** in a session state file. Every other
  subcommand talks only to that recorded socket.
- `quit` stops an instance **only** via the QMP `quit` command,
  and only after checking that the recorded PID is still alive and
  its `/proc/<pid>/cmdline` names both the QEMU binary and this
  session's QMP socket (PID-reuse guard). It never sends signals
  and never scans for, patterns, or kills other processes.
- Interactive sessions (e.g. `~/run-pc98.sh`, whose monitor socket
  is `~/pc98-mon.sock`) are **never** touched: these tools only use
  sockets inside their own session directories. Do not point them
  at anyone else's QEMU.

## Prerequisites

- The fork build: `~/qemu-pc98/build/qemu-system-i386`
  (override with `start --qemu PATH`).
- Its private libraries: `start` prepends
  `~/qemu-deps/usr/lib/x86_64-linux-gnu` to `LD_LIBRARY_PATH`,
  following `~/run-pc98.sh` (override with `--ldpath`, disable
  with `--no-ldpath`).
- ROM images: by default QEMU's built-in firmware search path is
  used (the fork's bundle, `~/qemu-pc98/build/qemu-bundle/...`,
  which contains `pc98*.bin`). To boot the clean-room ROMs built
  from this repository, pass `--rom-dir build/roms` (the repo root
  `make` collects the ROM set there: `pc98bios.bin`,
  `pc98basic.bin`, `pc98font.bin`, …), which becomes QEMU's `-L`.
- Machines: `pc9821` (default) and `pc9801`.
- Instances run headless (`-display none`). For a window on the
  desktop, use `~/run-pc98.sh` as usual — that is a separate,
  interactive flow.

## Sessions

`--session NAME` (given **before** the subcommand) selects the
session; default is `default`. State lives in
`$PC98_QMP_HOME`, else `$XDG_RUNTIME_DIR/pc98-qmp/<name>/`, else
`/tmp/pc98-qmp-$USER/<name>/`, as:

```
<name>/session.json   PID, socket, QEMU path, machine, argv, start time
<name>/qmp.sock       QMP unix socket (QEMU creates it)
<name>/qemu.pid       QEMU pidfile
<name>/qemu.log       QEMU stdout/stderr (kept as <name>.log after quit)
```

Starting a session whose recorded instance is still running is an
error — `quit` it first. A session whose process has died is
detected as stale and can be re-`start`ed or cleared by `quit`.

## Boot-verification workflow (copy-paste)

Boot MS-DOS from floppy with a hard disk attached, watch the
screen, press a key, and shut down:

```sh
cd ~/pc98-clean-bios            # or a worktree of it
make                            # builds the ROM set into build/roms/
Q="python3 tools/qmp/qmp_cli.py --session dos"

$Q start --machine pc9821 \
    --rom-dir build/roms \
    --floppy "/mnt/hgfs/share/NEC 日本語MS-DOS 3.3D 基本機能セット/DOS33D_1.D88" \
    --hdd /tmp/pc98-hdd.img

$Q status                       # query-status + query-version
$Q screendump /tmp/screen.ppm   # what is on the guest screen now
$Q hmp "info status"            # any human-monitor command works
$Q hmp "sendkey ret"            # press Enter in the guest
$Q cmd query-block              # arbitrary QMP, JSON result
$Q quit                         # QMP quit; the only way this tool stops it
```

Other useful bits:

```sh
# Empty floppy drives (both units), no HDD:
$Q start --floppy empty --floppy empty

# Send a key via raw QMP instead of HMP:
$Q cmd send-key --args '{"keys":[{"type":"qcode","data":"ret"}]}'

# Swap the floppy image in a running guest (HMP change):
$Q hmp "change floppy0 /path/to/DOS33D_2.D88 d88"

# Guest speed limiting / BIOS call logging, as in run-pc98.sh:
$Q start --extra "-icount shift=7,align=on,sleep=on" ...
```

## Subcommand summary

| Command | Purpose |
| ------- | ------- |
| `start` | Launch one headless fork instance with a QMP socket; record PID/socket/argv in the session. Options: `--qemu`, `--machine`, `--rom-dir` (-L), `--floppy SPEC` (×2; image path with format inferred or `PATH:d88\|fdi\|nfd\|raw`, or `empty`; read-only unless `--floppy-rw`), `--hdd IMAGE` (IDE 0, raw; `--hdd-ro` for read-only), `--extra ARGS` (repeatable, shell-split), `--ldpath` / `--no-ldpath`, `--wait SECONDS`. |
| `status` | `query-status` + `query-version` of the session instance. |
| `cmd NAME [--args JSON]` | One arbitrary QMP command; prints the JSON result. |
| `hmp "COMMAND"` | One human-monitor command via `human-monitor-command`; prints its text output. |
| `screendump PATH [--format ppm\|png]` | Capture the guest screen to a file. |
| `quit` | Stop the session instance via QMP `quit` (see the safety rule above). Keeps the QEMU log as `<session>.log` next to the session root. |

## Assumptions (correct these if the fork moves)

- Fork binary at `~/qemu-pc98/build/qemu-system-i386` and its
  private libs in `~/qemu-deps/usr/lib/x86_64-linux-gnu` — both
  taken from `~/run-pc98.sh` practice on VM1.
- The fork's bundled firmware directory is a valid fallback ROM
  source; the repo's own ROMs are preferred for verification and
  are selected explicitly with `--rom-dir build/roms`.
- Floppy formats are inferred from the file extension exactly as
  `~/run-pc98.sh` does (`.d88` → `d88`, `.fdi` → `fdi`,
  `.nfd` → `nfd`, anything else → `raw`).
