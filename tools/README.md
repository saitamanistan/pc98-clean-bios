# Tools for users

This directory, and `basic/tools/`, hold the programs you use
to *run* the BIOS and BASIC built from this repository, plus
bench machinery used while developing them. This page is the
user guide for the runnable tools; the last section maps the
rest.

Everything below is run from the repository root unless a
command says otherwise.

## Getting started — setup

Two things have to happen before any of the tools run:
the Python environment, then the built pieces the tools
load. In the order you do them:

**1. The Python environment — `uv sync`.** The tools are
Python programs, and the project keeps their packages in
its own environment (`.venv/` in the repository) rather
than in your system Python. `uv` is the tool that
manages that environment:

```sh
uv sync
```

This creates `.venv/` and installs everything the tools
need (the Unicorn bindings, Pygame, NumPy, ...). Run it
once on a fresh clone, and again after pulling changes
that touch the dependency files (`pyproject.toml`,
`uv.lock`). You never activate the environment by hand —
`pc98-run` and the other tools pick `.venv` themselves.

**2. The builds.** Three build steps produce the files
the tools load. Run them once, and again after pulling
source changes:

```sh
make -C font                                        # the font image, build/font/pc98font.bin
make -C src banks                                   # the BIOS/BASIC bank set, build/banks/
make -C basic basic_harness.bin basic_gfx_ext.bin   # the binaries pc98-run loads
```

The font image is needed for screenshots and by the SDL
and GNOME tools; the bank set is what the SDL and GNOME
tools boot; the harness binaries are what `pc98-run`
runs the project's BASIC on.

The builds need the gcc-ia16 toolchain (`ia16-elf-gcc`
and friends) on `PATH`; see `basic/STATUS.md` for the
toolchain setup.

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

### Mexican hat benchmark

Use the original listing from the example branch (revision `f1ac339`).
After building the BASIC banks, run the benchmark with the project Python:

```sh
git show f1ac339:basic/examples/mexican_hat.bas > /tmp/mexican_hat.bas
.venv/bin/python basic/tools/bench_mexican_hat.py /tmp/mexican_hat.bas
.venv/bin/python basic/tools/bench_mexican_hat.py /tmp/mexican_hat.bas --genuine
.venv/bin/python basic/tools/bench_mexican_hat.py /tmp/mexican_hat.bas --profile
```

Each invocation executes the drawing once and requires the final title and
normal return. The genuine leg needs the local ROMs used by the differential
rig. Both timers exclude program entry and loading. For comparisons between
in-tree builds, save the harness BIN, MAP and ELF plus the graphics extension
BIN in one directory and pass it with `--rom-dir`. Check that the display
hash matches between builds. The separate profile reports guest instruction
counts grouped by the original BASIC line numbers. It needs the matching
ELF, `readelf` and the native helper used by the differential rig.

### How the samples were made

Most samples are plain hand-written listings. Two are
worth a note:

**japan_map.bas is generated, not written by hand.** The
generator is `gen_japan_map.py`, next to the sample
(Python 3, standard library only — it reads the
shapefile itself). Its data is Natural Earth, "Admin 1 —
States, Provinces", 1:10m, version 5.1.1: public-domain
data covering all 47 prefectures. (The 1:50m edition of
the same dataset has no Japanese prefectures, which is
why the 1:10m one is used.) The downloaded dataset is
not committed; only the generator and the generated
listing are.

The generator simplifies each prefecture's outline with
Douglas–Peucker (ε = 0.03°), projects it onto the
640×400 screen with a cos(latitude) correction so the
map is not stretched, and writes the BASIC program with
the outlines and the PAINT seed points as DATA
statements (1,506 outline points, 60 seeds). Each seed
is checked inside the generator on a rasterised copy of
the outlines: it must lie inside its prefecture with a
bounded flood area, so a PAINT fill cannot leak into a
neighbour. Colours are by the eight traditional regions;
white (palette 7) is the outline colour, which leaves
seven colours, so two distant regions share one. The
south-west island chain (Amami, Okinawa, Sakishima) is
drawn in the framed inset at the lower left, as on
printed Japanese maps. To regenerate the listing:

```sh
curl -LO https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces.zip
unzip ne_10m_admin_1_states_provinces.zip
python3 basic/examples/gen_japan_map.py \
    ne_10m_admin_1_states_provinces.shp \
    ne_10m_admin_1_states_provinces.dbf \
    basic/examples/japan_map.bas
```

Two limits come from the 640×400 canvas, not the data:
very thin islands whose inside has no fillable pixel
stay outline-only, and Okinawa's main island fills only
its widest part. `basic/examples/japan_map.md` has the
full colour table and the details.

**mandelbrot.bas** is hand-written; the only trick is
the geometry. One character cell is one point, and a
cell is 8×16 dots — twice as tall as wide — so the
imaginary step (0.1) is twice the real step (0.05) and
the set keeps its true shape; the middle row of the 25
sits exactly on the real axis. Points inside the
cardioid or the period-2 bulb are skipped without
iterating (they never escape), and the shading character
comes from the escape count.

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
