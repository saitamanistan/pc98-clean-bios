# pc98-clean-bios

A clean-room implementation of the PC-98 BIOS in C and assembly,
built with Open Watcom V2.

**Supported platforms: macOS (Mac), Windows, and Linux.**

- [macOS](#building-roms-on-macos) — Build and test the ROMs locally with Clang and Open Watcom.
- [Windows](#building-from-windows-powershell) — Run the native Windows GUI from the release ZIP. Use WSL to build the ROMs.
- [Linux](#building-and-running-on-linux--wsl-ubuntu--debian) — Build and test the ROMs on Ubuntu or Debian.

Copyright (C) 2026 Kazuhiko Hotta (@saitamanistan)
SPDX-License-Identifier: GPL-2.0-or-later

## Principle

The specification sheets and their paired tests are the asset;
the implementation is a replaceable part whose job is to pass
the tests. Anyone can verify conformance by running the tests.

Clean-room discipline: reference behaviour (a production BIOS
and established emulators) is consulted only to establish the
specification — which functions exist, their register contracts,
return conventions, and work-area side effects. No reference
implementation is transcribed or paraphrased into this tree.

## Features

- **Clean-Room PC-98 BIOS & ITF (Open Watcom C)**:
  - Spec-driven BIOS services (`INT 18h` keyboard/CRT/GDC, `INT 1Ah` RTC/timer, `INT 1Bh` FDD & IDE HDD with DMA and V86/Protected-Mode PIO fallback, `INT 1Ch` timer, `INT 1Fh` memory/kanji/XMS, `INT D2h` IDE BIOS).
  - 386+ / Protected Mode / V86 / Paging awareness (boots MS-DOS 3.30D / 6.x, FreeDOS(98), `EMM386`, `HIMEM`, VZ Editor, and Japanese FEP drivers such as NECAI and WX3).
  - 16-bit Kanji ROM font synthesis, gaiji RAM, and PC-98 memory/DIP switch handling.
- **Standalone N88-BASIC(86) Compatible Interpreter (32 KiB + Banked Extensions)**:
  - Boots directly without external ROMs (`n86basic` CLI, SDL, and Back Console).
  - Graphics (`SCREEN`, `LINE`, `CIRCLE`, `PAINT`, `PSET`, etc.), banked numeric/math and kanji/`DATA` modules.
  - REPL line editor with `INS`/`DEL` editing, `STOP`/`Ctrl+C` program and serial-wait break, and `COM1` RS-232C support (`OPEN "COM:"`, `PRINT #1`, `SAVE "COM:"`, `LOAD "COM:"`).
- **Unicorn C Core (`libunicorn_pc98.so`)**:
  - Fast C emulation of PC-98 hardware: 8259 PIC, 8253 PIT, uPD765A FDC, IDE HDD + BMDMA, uPD7220 Text/Graphic GDC (Digital 8 / Analog 16, 200L/400L, GDC PRAM split display), uPD4990A RTC, 8251 COM1, and PC-98 Bus Mouse (uPD8255 / IRQ13 / `INT 15h` @ 120 Hz).
  - Protected Mode & V86 IDT interrupt delivery, paging translation, and automatic QEMU TB cache invalidation on DMA writes.
- **PySide6 Back Console, Debugger & Embedded MCP Server**:
  - Live 640×400 Composite / TVRAM / GVRAM view, CRT mode & LED indicators (`CAPS` host-synced, `KANA`, `INS`, MCP activity lamp), and virtual keyboard with host key mapping (Left/Right `Alt` -> `NFER`/`XFER`, including Wayland).
  - Memory -> HEXDUMP -> DISASM panels (`capstone`), Pause/Resume, Step Into/Over, 1 MiB Memory Write & `00h–FFh` I/O R/W heatmaps, and execution/memory/I/O breakpoints & watchpoints.
  - FDD1/FDD2 mount with default Write Protect (`[WP]`) and deferred save prompt, FAT12 Disk Explorer, `Create HDD Image...` (Anex86 `.hdi`), `Create FDD Image...` (`.d88` FAT12), and Serial COM1 console with EOF/BASIC end-code buttons.
  - UTF-8 TVRAM clipboard copy/paste (`Ctrl+Shift+C` / `V`), PNG screenshots, and embedded MCP server (`http://127.0.0.1:9898/mcp`).

## Quick Start

### Quick Run

Launch the PySide6 Back Console directly with `uv`:

```sh
uv run pc98-gui
uv run pc98-gui --freedos
```

### CLI Mode (`pc98-cli`)

Build the standalone C CLI (`unicorn-harness/core/pc98-cli`) for headless, SSH, or lightweight interactive runs:

```sh
make -C unicorn-harness/core pc98-cli

# 80x25 text console (TVRAM diff rendering + PC-98 cursor)
./unicorn-harness/core/pc98-cli --banks build/banks --display text

# Terminal graphics (640x400 Sixel output, e.g. Windows Terminal / WezTerm)
./unicorn-harness/core/pc98-cli --banks build/banks --display term-gfx

# Lightweight SDL2 window (auto-detected when libsdl2-dev is installed; otherwise launches pc98-gui)
./unicorn-harness/core/pc98-cli --banks build/banks --display window
```

`build/font/pc98font.bin` is loaded automatically when present (override with `--font`).
Interactive controls: `Ctrl+R` reboots the CPU; `Ctrl+]` quits (`text` / `term-gfx`).

![pc98-cli Sixel output in Windows Terminal](docs/images/pc98-cli-sixel.png)

| Mode | Characteristics | Best for |
| --- | --- | --- |
| **CLI (`pc98-cli`)** | Lightweight standalone C binary; supports `none`, `text` (80×25), `term-gfx` (640×400 Sixel), and minimal `window` (SDL2) | Headless/CI tests, SSH sessions, quick BIOS/BASIC checks |
| **GUI (`pc98-gui`)** | Full PySide6 Back Console with debugger, memory/I/O heatmaps, OPNA sound, media manager, display filters, and MCP server | Interactive debugging, software testing, desktop use |

### Quick Image (FreeDOS(98))

Create a bootable FreeDOS(98) 2HD floppy image (`.img`) or Anex86 hard disk image (`.hdi`), optionally bundling PC-98 tools into `A:\BIN\`:

```sh
# 2HD bootable floppy image
uv run create bootdisk freedos -o build/freedos98-boot.img

# Bootable 20 MiB HDD (.hdi) with memory managers and PC-98 tools
uv run create boothd freedos --himem --emm --install vz --install sumire --install tsubaki --install tsukushi -o build/freedos98-hd.hdi

# List supported packages and free-software sources
uv run create boothd freedos --show-packages
```

## Layout

- `spec/` — the specification tree, organised by ROM
  component; `spec/README.md` is the map. The machine-wide
  references (`models.md`, `io-map.md`, `memory-map.md`) sit at
  the top; the main-BIOS sheets live in `spec/bios/`, one per
  BIOS function or tight function group, in the priority order
  of `spec/bios/INDEX.md`. Each sheet states the contract and
  marks the parts that are not yet verified against reference
  behaviour.
- `tests/` — the paired tests. Each test boots a small probe
  (sources in `tests/probes/`) that issues the function calls
  and records the results; the assertions encode the spec only.
- `src/` — the implementation, organised by bank/module.
- `bios/` — BIOS/BASIC ROM assembly and harness sources (`bios/basic/`
  holds the clean-room N88-BASIC(86)-token-compatible interpreter for
  the 32 KiB BASIC bank).
- `docs/` — project handoff, memory, issue, and design notes.
- `tools/` — build scripts (`tools/dev.py`, `tools/setup-dot-tools.sh`),
  image assembly, size and checksum gates, and the interactive PC-98
  BASIC runner at `tools/pc98-basic/pc98_basic.py` (see
  [`tools/README.md`](tools/README.md)).
- `unicorn-harness/` — Unicorn-based CPU-only test and genuine-ROM
  differential verification harness.
- `examples/` — sample projects for users to copy and modify;
  `examples/hello-rom/` is a minimal expansion ROM in C whose
  initialisation writes HELLO WORLD to the text RAM.
- `patches/` — patches for external verification tools/emulators.

## Tools for users

This project can run N88-BASIC(86) programs **standalone** using the
included Unicorn-based `n86basic` runner — no external emulator or
genuine ROMs are required.

To run what the build produces — a BASIC listing from the
command line, the interactive SDL window, or the GTK input
panel — see the user guide in
[`tools/README.md`](tools/README.md), [`tools/pc98-basic/README.md`](tools/pc98-basic/README.md),
[`bios/basic/README.md`](bios/basic/README.md), and
[`bios/basic/STATUS.md`](bios/basic/STATUS.md). The short version:

```sh
make
printf '100\n' | bios/basic/tools/n86basic bios/basic/examples/sum_squares.bas
bios/basic/tools/n86basic --instructions 200M --screenshot-view graphics --screenshot bios/basic/examples/mexican_hat.png bios/basic/examples/mexican_hat.bas
```

![Mexican Hat 3D plot](bios/basic/examples/mexican_hat.png)

### GUI Back Console & Debugger

See the [Debug menu and MCP investigation guide](spec/debugger.md) for rolling history, conditional stops, transfer tracing, checkpoints and reverse stepping.

An interactive PySide6 debugger and emulator front-end (`unicorn-harness/gui/back_console.py`) built on top of `libunicorn_pc98.so`:

- **Display**: Live 640×400 **Composite / TVRAM / GVRAM** views with 1:1 pixel toggle and CRT mode indicator (`Digital8`/`Analog16`, `200L`/`400L`, `68h`, `053Ch`/`054Ch`, keyboard LEDs/`CAPS` host sync/`INS` lamp/repeat). The toolbar's far-right **MCP** lamp pulses on every embedded MCP request.
- **FM audio**: The Back Console enables the ymfm YM2608 by default and plays 48 kHz stereo through Qt Multimedia. Open **FM / OPNA** to choose the default or an explicit output device, mute audio, and monitor timer/IRQ state and all six channel keyboards. Pass `--no-opna` to disable the device. The core build requires a C++17 compiler for ymfm.
  - **Free rhythm ROM (`ym2608_adpcm_rom.bin`)**: Generate a copyright-free 8 KiB YM2608 ADPCM-A rhythm ROM into `dist/roms/ym2608_adpcm_rom.bin` with `python3 tools/build_rhythm_rom.py --verify` (auto-loaded by Back Console). Built from **CC0-1.0** drum samples with no proprietary Yamaha ROM data — default kit: **TR-808** (`tidalcycles/sounds-tr808-fischer`, Michael Fischer sample set), alternate kit: **Virtuosity Drums** (acoustic, via `--src tools/rhythm_rom/acoustic`). See [`docs/rhythm-rom.md`](docs/rhythm-rom.md) for provenance, license texts, and ROM layout.
- **CPU Debugger**: Pause/Resume, Step Into/Over, live register, Memory -> HEXDUMP -> DISASM panels (`capstone`), execution, memory watchpoint, and I/O breakpoints.
- **Mem / I/O Map**: Real-time 1 MiB (4 KiB/cell) memory write heatmap and `00h–FFh` I/O R/W heatmap with decaying hotspots, PC-98 port descriptions on hover, 4 KiB live HEX dump with per-byte heat colors, and optional CSV I/O history export (`File -> I/O R/W History`).
- **Disk & File Tools**: FDD1/FDD2 mount/eject (Write Protect ON by default with `[WP]` badge and save-on-close/eject prompt), FAT12 Disk Explorer & File View (CP932 / Hex), Serial COM1 console (with EOF / BASIC end-code buttons), and an embedded MCP server (`http://127.0.0.1:9898/mcp`). `File -> Create HDD Image...` makes a blank Anex86-style HDI (20-200 MB), and `File -> Create FDD Image...` makes a blank FAT12-formatted `.d88` (2HD 1.25 MB / 1.44 MB, 2DD 640 KB); HDD images are always writable and no `[WP]` badge is shown.
- **Clipboard**: `Ctrl+Shift+C` copies the 80×25 TVRAM text to the host clipboard as UTF-8 (ASCII, half-width kana, and JIS X 0208 kanji; gaiji become spaces); `Ctrl+Shift+V` types host clipboard text into the guest (ASCII, with the BIOS key buffer paced). Also available under `Clipboard` in the menu.
- **Screenshots**: `File -> Save Screenshot (PNG)...` saves the current view as a 640×400 PNG.

```sh
make -C unicorn-harness/core
.venv/bin/python unicorn-harness/gui/back_console.py
```

![pc98-clean-bios Back Console with BASIC ROM and Disasm debugger](docs/images/back-console-basic-disasm.png)

![pc98-clean-bios Back Console booting FreeDOS(98) with live Mem/IO heatmap](docs/images/back-console-freedos-boot.gif)

#### Embedded MCP Server

While the Back Console is running, it exposes a streamable HTTP MCP endpoint at `http://127.0.0.1:9898/mcp` so an AI agent can inspect live emulator state side by side:

```json
{
  "mcpServers": {
    "pc98-back-console": {
      "url": "http://127.0.0.1:9898/mcp"
    }
  }
}
```

Available MCP tools: `pc98_get_state`, `pc98_get_crt_info`, `pc98_read_tvram`, `pc98_read_memory`, `pc98_disassemble`, `pc98_screenshot`, `pc98_control`, `pc98_bp`, `pc98_send_key`, and `pc98_swap_media`.

### FFT / Spectrum Demo Comparison (Clean-ROM vs Genuine ROM)

Side-by-side output comparison of `FFT001.BAS`–`FFT009.BAS` (by SimK, from
<https://simk98.github.io/np21w/download.html>) rendered by
[`bios/basic/examples/compare_fft_demos.py`](bios/basic/examples/compare_fft_demos.py).

On 2026-12-13 all nine demos returned to the BASIC prompt on both ROMs.
**All nine graphics layers match pixel for pixel.** The gallery includes
text, so the full-screen scores also reflect font differences. Graph Diff
compares the 640×400 graphics layers alone. See the [reproduction steps](README_BASIC.md#fft-spectrum-comparison).

The fix covers single-precision LOG rounding during FFT normalization,
opposite-sign arithmetic during the inverse FFT, and SCREEN 3 row addressing
in the Unicorn comparison harness.

| Demo | Clean-ROM | Genuine ROM | Graph Diff / Full-Screen (`full_exact` / `fg_IoU`) |
| --- | --- | --- | --- |
| `FFT001` | ![FFT001 Clean](bios/basic/examples/fft_compare/FFT001_clean.png) | ![FFT001 Genuine](bios/basic/examples/fft_compare/FFT001_genuine.png) | **0 px** / 98.94% / 87.39% |
| `FFT002` | ![FFT002 Clean](bios/basic/examples/fft_compare/FFT002_clean.png) | ![FFT002 Genuine](bios/basic/examples/fft_compare/FFT002_genuine.png) | **0 px** / 98.94% / 87.31% |
| `FFT003` | ![FFT003 Clean](bios/basic/examples/fft_compare/FFT003_clean.png) | ![FFT003 Genuine](bios/basic/examples/fft_compare/FFT003_genuine.png) | **0 px** / 98.88% / 87.05% |
| `FFT004` | ![FFT004 Clean](bios/basic/examples/fft_compare/FFT004_clean.png) | ![FFT004 Genuine](bios/basic/examples/fft_compare/FFT004_genuine.png) | **0 px** / 98.74% / 87.19% |
| `FFT005` | ![FFT005 Clean](bios/basic/examples/fft_compare/FFT005_clean.png) | ![FFT005 Genuine](bios/basic/examples/fft_compare/FFT005_genuine.png) | **0 px** / 98.65% / 89.81% |
| `FFT006` | ![FFT006 Clean](bios/basic/examples/fft_compare/FFT006_clean.png) | ![FFT006 Genuine](bios/basic/examples/fft_compare/FFT006_genuine.png) | **0 px** / 98.70% / 84.53% |
| `FFT007` | ![FFT007 Clean](bios/basic/examples/fft_compare/FFT007_clean.png) | ![FFT007 Genuine](bios/basic/examples/fft_compare/FFT007_genuine.png) | **0 px** / 98.70% / 85.22% |
| `FFT008` | ![FFT008 Clean](bios/basic/examples/fft_compare/FFT008_clean.png) | ![FFT008 Genuine](bios/basic/examples/fft_compare/FFT008_genuine.png) | **0 px** / 98.70% / 83.01% |
| `FFT009` | ![FFT009 Clean](bios/basic/examples/fft_compare/FFT009_clean.png) | ![FFT009 Genuine](bios/basic/examples/fft_compare/FFT009_genuine.png) | **0 px** / 98.70% / 86.11% |

### Building ROMs on macOS

Install Xcode Command Line Tools and uv. Use a checkout without spaces.
The first setup builds the pinned Open Watcom bootstrap tools and DOS
headers with Clang. Subsequent setups reuse them in `.tools/watcom-mac`.

```sh
make setup
make build
make doctor
make -C unicorn-harness/core libunicorn_pc98.so
make -C unicorn-harness/diff
PC98_BASIC_MACHINE=c .venv/bin/python unicorn-harness/basic/rom_serial_test.py bios/basic/tests/fixtures/serial-com1.bas --banks dist/roms --expect bios/basic/tests/fixtures/serial-com1.expected.json --output dist/serial.txt
make test
```

The serial test boots the generated ROMs and checks that BASIC prints
`SUM= 5` on COM1. It runs headlessly.

If a restricted Apple Silicon environment denies `sysctl hw.cachelinesize`
and Unicorn 2.1.4 crashes in `init_cache_info`, install CMake and pkg-config,
then run the following before building the two harness libraries. Repeat
the export in new shells. This builds a local x86-only Unicorn with its
portable cache fallback. Rebuild both libraries after switching Unicorn.

```sh
sh tools/macos-unicorn.sh
export LIBUNICORN_PATH="$PWD/.tools/unicorn-mac"
make -C unicorn-harness/core clean
make -C unicorn-harness/diff clean
```

### Building and running on Linux / WSL (Ubuntu / Debian)

A unified runner (`tools/dev.py`, wrapped by the root `Makefile`) automates
dependency installation, `.venv` setup (including `UV_LINK_MODE=copy` on
Windows `/mnt/<drive>` mounts), font download/build, BIOS/BASIC builds, and
testing:

```sh
make setup      # first time only: installs OS packages, gcc-ia16-elf, uv, and .venv
make            # builds font, BIOS, BASIC, and bank images (auto-syncs .venv)
make test       # builds if needed and runs the test matrix in parallel
make doctor     # checks tools, Python env, and build artifacts
make clean      # removes build artifacts (`make distclean` also clears .venv and font vendor)
```

Options for `make test` can be passed with `JOBS` and `ARGS` (for example,
`make test JOBS=8 ARGS="--layers core"`). From Windows PowerShell, the same
targets can be invoked directly via WSL (e.g. `wsl make` / `wsl make test`).

Project-local tooling lives inside the repository, in the git-ignored
`.tools/` area at the repository root: the user-level gcc-ia16
extraction (`.tools/ia16/`, used when no system `ia16-elf-gcc` is
installed) and the standalone `venv-basic` Python environment
(`.tools/venv-basic/`, used by the genuine-diff tooling). `make setup`
runs `tools/setup-dot-tools.sh`, which (re)creates whatever of that
area is missing; nothing for this project needs to live in `$HOME`.

- **Using local genuine BIOS ROMs from Windows** (local verification only,
  never commit):
  - Set `PC98_GENUINE_DIR=/mnt/<drive>/...` in the environment or a gitignored
    `.env` file (or place `bios.rom` and `itf.rom` in
    `basic/tests/genuine-roms/`, see
    [`basic/tests/genuine-roms/README.md`](basic/tests/genuine-roms/README.md)).
    This works for `basic/tools/n86basic --rom` and
    `make -C basic genuine-diff`.
- WSLg on Windows 11 supports the SDL and GTK4 tools in
  [`tools/README.md`](tools/README.md) directly.

### Building from Windows PowerShell

Run the build in Ubuntu on WSL. PowerShell launches the Linux versions of
`make`, `ia16-elf-gcc`, and Python. Run `wsl --list --verbose` to see your
installed distributions. If you need to install Ubuntu, run
`wsl --install -d Ubuntu` in an administrator PowerShell window, then launch
Ubuntu and create your Linux user when prompted.

In PowerShell, change to the repository root (the folder containing the
top-level `Makefile`). Replace `Ubuntu` below if your distribution is listed
under a different name. Check that the Linux working directory points to
your checkout and that WSL can see the Makefile.

```powershell
wsl -d Ubuntu -e pwd
wsl -d Ubuntu -e ls Makefile
```

For a first-time setup, install GNU make and Python 3 in Ubuntu, then run
the project's setup target. Setup installs missing tools and prepares the
Linux Python environment. Package downloads require an internet connection,
and `sudo` may prompt for your Linux user's password.

```powershell
wsl -d Ubuntu -e sudo apt-get update
wsl -d Ubuntu -e sudo apt-get install -y make python3
wsl -d Ubuntu -e make setup
```

After setup, run the command that matches what you want to do.

```powershell
wsl -d Ubuntu -e make                # Build all ROM images
wsl -d Ubuntu -e make doctor         # Check tools, Python, and build outputs
wsl -d Ubuntu -e make test           # Run the repository test matrix
wsl -d Ubuntu -e make -C basic test  # Run the BASIC CPU and packaged-ROM tests
wsl -d Ubuntu -e make -C tools test  # Run the repository tools tests
```

Build outputs are under `build/`. After the font and BIOS banks have
been built, the loader-ready ROM images are collected in `build/roms/`;
the source outputs remain in `build/font/` and `build/banks/`. The
collected directory includes both emulator naming conventions and the
individual bank images. In PowerShell, check `$LASTEXITCODE` immediately after a
command to see its exit status.

For test arguments containing spaces, pass the command through Bash to
preserve the quotes around the `ARGS` value.

```powershell
wsl -d Ubuntu -e bash -c 'make test JOBS=8 ARGS="--layers core"'
```

If `make` or `ia16-elf-gcc` is missing, check that you ran setup in the
same WSL distribution. For Python or Unicorn errors, run `make doctor` in
that distribution. The checkout's `.venv` is a Linux virtual environment.
Run dependency syncs from WSL as well.

To remove build outputs, run `wsl -d Ubuntu -e make clean`.
The `distclean` target also removes `.venv` and downloaded font archives.

### Environment variables

Optional environment variables recognized by `Makefile` and `tools/dev.py`
(can also be placed in a gitignored `.env` file):

| Variable | Purpose | Default / Notes |
| --- | --- | --- |
| `IA16_BIN` | Directory containing `ia16-elf-gcc` and `ia16-elf-objcopy` | `.tools/ia16/root/usr/bin` if present, otherwise `PATH` |
| `IA16_LIB` | Directory containing `ia16-elf` target libraries | `.tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib` if present |
| `UV_LINK_MODE` | Link mode for `uv` package installs | Set to `copy` automatically on WSL `/mnt/<drive>` mounts |
| `PC98_GENUINE_DIR` | Path to local genuine `bios.rom` / `itf.rom` | Used by `genuine-diff` verification |

## Goal and output

The goal is a complete, licence-clean PC-98 firmware set that
can be distributed as ROMs: everything needed lives in this
repository — the BIOS banks, the BASIC bank (`basic/`), the
character font, and, as they are implemented, the ITF and
option ROMs — so that no production ROM has to be sourced to
run it.

Both emulators load the same ROM images as split files: the
qemu-pc98 fork takes pc98bios.bin / pc98itf.bin / pc98basic.bin
/ pc98ide.bin / pc98font.bin via `-L <dir>` (its pc98bank*.bin
bank set is only an alternative packaging of the same bytes),
and NP21W takes the same images as bios.rom / itf.rom /
font.rom. The build therefore produces one image set, shipped
under both naming conventions, and the implementation is
verified on both emulators.

## ROM development and debugging

When debugging and verifying ROM behaviour against live emulators:

- **`qemu-pc98` (QMP):** Launch `qemu-pc98` under TCG with QMP enabled
  to inspect live CPU registers, physical/guest memory, and device state,
  send keyboard input, and capture screenshots while running BIOS/BASIC
  probes.
- **`NP21W` (MCP patch):** Use an MCP-patched `NP21W` build to inspect
  live guest memory, interrupt vectors (to confirm whether project ROM
  handlers or NP21W HLE stubs are active), BIOS work areas, and screen
  state interactively during verification.

## Compatibility notes

- **NEC MS-DOS and the "EPSON check".** NEC MS-DOS 3.1-3.3
  and 5.0/5.0A carry a boot-time check (historically known as
  the EPSON check) that verifies the machine's ROM is a
  genuine NEC ROM. An unmodified copy - MS-DOS 3.3C is one -
  therefore cannot boot on this BIOS: its IO.SYS deliberately
  loops through the reset entry when the check fails. This is
  a property of that DOS, not a defect in this BIOS, and a
  clean-room BIOS cannot pass it. Copies whose check has been
  disabled on the DOS side (as was commonly done with Epson's
  SIP tool or utilities such as DISPELL) boot normally; many
  surviving 3.3D images are already patched in this way.
  MS-DOS 6.2 dropped the check entirely and boots unmodified.
- **FreeDOS(98).** The public FreeDOS(98) 20220123 2HD image boots to
  FreeCom under both qemu-pc98 and the CPU-only Unicorn harness; the
  Unicorn leg is exercised by
  [`tests/freedos-boot/run_freedos_boot_unicorn.py`](tests/freedos-boot/run_freedos_boot_unicorn.py)
  and covers the INT 1Bh/FDC/DMA and keyboard paths, not A20/extended
  memory, IDE/HDD, or the periodic timer IRQ.

## Status

M0: repository scaffolding. The specification/test pairs for
the confirmed defect set are imported under `spec/` and
`tests/`; the remaining coverage (functions already conforming,
functions the reference does not provide, and the boot
sequence) is being specified. The BASIC ROM lives under
`basic/` and is verified by its own harness (`make -C basic
test`, 75/75 at the time of the merge).
