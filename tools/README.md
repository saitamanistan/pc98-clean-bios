# Tools for users

This directory, and `basic/tools/`, hold the programs you use
to *run* the BIOS and BASIC built from this repository, plus
bench machinery used while developing them. This page is the
user guide for the runnable tools; the last section maps the
rest.

Everything below is run from the repository root unless a
command says otherwise.

## One-time setup

The Python tools run in the project's own environment:

```sh
uv sync
```

Two builds are needed once (and again whenever the sources
change):

```sh
make -C basic basic_harness.bin basic_gfx_ext.bin   # for pc98-run
make -C src banks                                   # for the SDL / GNOME tools
make -C font                                        # the font image
```

`make -C basic ...` needs the gcc-ia16 toolchain
(`ia16-elf-gcc` and friends) on `PATH`; see
`basic/STATUS.md` for the toolchain setup.

## pc98-run — run a BASIC program from the command line

`basic/tools/pc98-run` runs a numbered BASIC listing and
prints its output. It selects the project `.venv` itself, so
no interpreter path has to be spelled out:

```sh
basic/tools/pc98-run PROGRAM.bas
```

This runs the program on this project's own BASIC in the
Unicorn harness — the same runner the test suites use, so
what you see is what the tests see.

Programs that run longer than the default instruction budget
(4,000,000) need it raised with `--instructions`:

```sh
basic/tools/pc98-run --instructions 40000000 basic/examples/primes.bas
```

A program that reads keyboard input takes it from standard
input; a program that reads COM1 takes it from
`--serial-input`:

```sh
printf '100\n' | basic/tools/pc98-run basic/examples/sum_squares.bas
printf 'HELLO\n' > /tmp/in.txt
basic/tools/pc98-run --serial-input /tmp/in.txt basic/examples/serial_echo.bas
```

Graphics programs can save the composited screen with
`--screenshot` (the font image comes from `make -C font`):

```sh
basic/tools/pc98-run --font build/font/pc98font.bin \
    --screenshot screen.png basic/examples/graphics_demo.bas
```

### Running on the genuine ROM

With `--rom`, the same listing runs on the genuine
N88-BASIC(86) ROM instead of this project's BASIC:

```sh
basic/tools/pc98-run --rom PROGRAM.bas
basic/tools/pc98-run --rom --boot-check
```

The genuine ROM images are local-only and are never
committed: place `bios.rom` and `itf.rom` as described in
`basic/tests/genuine-roms/README.md`. Without them, the run
reports that no genuine ROM is placed and skips. The boot
check cold-starts the genuine interpreter and evaluates
`PRINT 6*7`; it prints `BOOT OK` on success.

## run_basic.py — the runner underneath

`basic/tools/run_basic.py` is the batch runner that
`pc98-run` wraps for the in-tree leg: it tokenizes the
listing and runs it in the Unicorn harness. Call it directly
when you want its full option list (`--rom-dir`,
`--serial-output`, `--screenshot-view`, ...):

```sh
.venv/bin/python basic/tools/run_basic.py --help
```

For everyday use, `pc98-run` is the friendly entry point.

## Sample programs — basic/examples/

`basic/examples/` holds small listings written to be tried:
run one, look at the output, change a number, run it again.
Its own README (`basic/examples/README.md`) catalogues them
all. The ones that need a raised instruction budget:

```sh
basic/tools/pc98-run --instructions 40000000 basic/examples/primes.bas
basic/tools/pc98-run --instructions 40000000 basic/examples/collatz.bas
basic/tools/pc98-run --instructions 1500000000 basic/examples/mandelbrot.bas
```

`mandelbrot.bas` draws the Mandelbrot set as text graphics
over the whole 80x25 screen and takes about 25 seconds in
the harness. The graphics sample `japan_map.bas` — the 47
prefectures of Japan, colour-coded by region — needs the
font image for its screenshot:

```sh
basic/tools/pc98-run --instructions 100000000 \
    --font build/font/pc98font.bin \
    --screenshot japan_map.png basic/examples/japan_map.bas
```

See `basic/examples/japan_map.md` for where its outline
data comes from.

## pc98-basic — the interactive SDL window

`tools/pc98-basic/pc98_basic.py` boots the built bank set
on the Unicorn Engine and shows the guest display in an SDL
window — text and the original model's graphics modes —
and accepts guest keyboard input, so you can type BASIC
lines at the real prompt and watch the screen:

```sh
uv run tools/pc98-basic/pc98_basic.py
```

It needs the built bank set (`make -C src banks`) and the
font image (`make -C font`). F1–F5 switch between the text
screen and the graphics views, F6/F7 change the graphics
screen. Its README (`tools/pc98-basic/README.md`) has the
full key table, the options (`--banks`, `--font`, `--view`,
`--scale`), and the `--script` mode for scripted,
screenshot-producing runs. It is not part of the build or
the automated test suite.

## GNOME BASIC console — a GTK input panel

`tools/gnome-basic/` is an optional GTK4 front end for
`pc98-basic`: a small input box whose submitted lines are
sent to the running guest as keyboard input, while the
guest output stays in the SDL window rendered from VRAM.
Type a line such as `PRINT 7/2`, press Enter or **Submit**,
and read the result in the SDL window.

It needs GTK 4 system libraries and the PyGObject binding
(installed by `uv sync`), plus the same built bank set and
font image as `pc98-basic`. Start it with:

```sh
uv run tools/gnome-basic/gnome_basic.py
```

Its README (`tools/gnome-basic/README.md`) lists the
Ubuntu/Debian system packages and the launcher options
(`--font`, `--banks`, `--emulator-python`).

## Bench and test tooling

The rest is development machinery, listed here so the map
is complete; none of it is needed to run the tools above.

- `tools/font-chart/` — a bench utility: it renders a
  character chart through the PC-98 BASIC tool with a
  chosen font image and verifies every rendered cell
  against the font data (the rendering check of
  spec/font/font.md); see its own README.
- `tools/cmt_wav.py` — bench-side cassette WAV codec (not
  part of the ROM): it turns a framed cassette byte stream
  into FSK audio and back, standing in for a tape drive
  while debugging the CMT load path. The mark/space
  frequencies are required parameters with no defaults —
  they are unverified bench calibration, and the spec
  (spec/basic/statements/cassette-load.md) records them as
  such.
- `tools/hooks/` — the repository's pre-commit hook.
- `basic/tools/` — apart from `pc98-run` and
  `run_basic.py`: the harness library (`harness.py`), the
  tokenizer, and the scripts the BASIC test suites drive
  (`rom_test_suite.py`, `qemu_check.sh`, and friends).
- `basic/tests/` — the BASIC regression suites and their
  cases; the genuine-ROM differential rig
  (`genuine_diff/differ.py`, a separate Makefile target
  that `make test` never runs) and the libgcc differential
  tests (`libgcc_diff/`) also live here.
- `tests/` (repository root) — the BIOS probe suites
  paired with the sheets in `spec/`.
