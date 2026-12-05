# pc98-clean-bios

A clean-room implementation of the PC-98 BIOS, written in C
(gcc-ia16), with assembly used only as inline asm where the
hardware ABI fixes the code shape (entry points, bank switching,
interrupt prologues).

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
- `basic/` — the BASIC ROM (the clean-room N88-BASIC(86)-token-
  compatible interpreter for the 32 KiB BASIC bank), developed
  in-tree here. It was merged in from the former pc98-basic-rom
  repository on 2026-12-03, with its history preserved; see
  `basic/README.md` and `basic/STATUS.md`.
- `tools/` — build scripts, image assembly, size and checksum
  gates, and the interactive PC-98 BASIC runner at
  `tools/pc98-basic/pc98_basic.py`.
- `examples/` — sample projects for users to copy and modify;
  `examples/hello-rom/` is a minimal expansion ROM in C whose
  initialisation writes HELLO WORLD to the text RAM.

## Tools for users

To run what the build produces — a BASIC listing from the
command line, the interactive SDL window, or the GTK input
panel — see the user guide in
[`tools/README.md`](tools/README.md). The short version:

```sh
make
printf '100\n' | basic/tools/pc98-run basic/examples/sum_squares.bas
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

- **Using local genuine BIOS ROMs from Windows** (local verification only,
  never commit):
  - Set `PC98_GENUINE_DIR=/mnt/<drive>/...` in the environment or a gitignored
    `.env` file (or place `bios.rom` and `itf.rom` in
    `basic/tests/genuine-roms/`, see
    [`basic/tests/genuine-roms/README.md`](basic/tests/genuine-roms/README.md)).
    This works for `basic/tools/pc98-run --rom`, `make -C basic genuine-diff`,
    and QEMU oracle runs (`make test ARGS="--oracle"` with `PC98_QEMU` set).
- QEMU layers are skipped automatically unless `PC98_QEMU` is set. WSLg on
  Windows 11 supports the SDL and GTK4 tools in [`tools/README.md`](tools/README.md)
  directly.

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

## Status

M0: repository scaffolding. The specification/test pairs for
the confirmed defect set are imported under `spec/` and
`tests/`; the remaining coverage (functions already conforming,
functions the reference does not provide, and the boot
sequence) is being specified. The BASIC ROM lives under
`basic/` and is verified by its own harness (`make -C basic
test`, 75/75 at the time of the merge).
