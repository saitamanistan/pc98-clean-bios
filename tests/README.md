# tests/

The test half of the specification/test pairs (see `spec/`).

Each `test-*.c` is written in the qtest style of the qemu-pc98
fork's pc98-machine-test harness and boots a raw floppy whose
first sector is the matching hand-assembled probe from
`probes/`. The probe issues the unit's BIOS calls, records the
results at a fixed physical address, and the test asserts the
recorded values against the specification sheet.

Notes:

- Probes must run under TCG, not the qtest accelerator: under
  the virtual clock the BIOS boot's floppy timing waits do
  not complete.
- Assertions encode the spec only. Values a sheet marks
  UNVERIFIED are recorded by the probes but never asserted.

## The matrix runner

`make test` at the repository root runs `tests/run_tests.py`,
the single entry point for the layered test suite. Cases are
declared once, as data, in `tests/cases.json`; each entry
names its spec sheet and, per layer, an expectation:

- `pass` — the case must pass;
- `red` — the case is expected to fail, with the reason
  recorded in the registry (the test-first flow: a case is
  written from the spec first, stays expected-red while the
  implementation is missing, and the registry entry is
  flipped in the same commit that turns it green);
- `record` — the case records values and never asserts
  (the spec's record-only cases).
- `deferred` — the case is out of the current milestone's
  scope: never executed, never a failure; the reason names
  the stage it belongs to.

A result that differs from the declared expectation — an
unexpected red, or an expected-red case that starts
passing — fails the run. A layer whose environment is not
available is SKIPPED, never failed.

### Layers

| Layer | What runs | Where |
|---|---|---|
| `basic` | the in-tree BASIC harness suite, running on Unicorn | `unicorn-harness/basic/harness.py`, via basic's own make target |
| `core` | BIOS function-contract cases on a bare CPU core | `unicorn-harness/bios/bios_harness.py` |

The `basic` and `core` layers use the **Unicorn Engine** (the
Python binding, 16-bit mode), with the bank container and
the devices the BIOS touches modelled as stubbed port I/O.
It is the same approach and style as the BASIC harness
(`unicorn-harness/basic/harness.py`), so the two harnesses read as
one family.

The qemu-pc98 comparison layers (`fork-free`, `fork-new`, `oracle`)
are not part of the matrix. The standalone MB scripts under `tests/mb`
and the boot tests under `tests/freedos-boot` remain available for
manual integration runs.

### FreeDOS boot tests

`tests/freedos-boot/` holds the standalone FreeDOS(98) boot tests: the
qemu-pc98 end-to-end test (`run_freedos_boot.py`) and its CPU-only
Unicorn counterpart (`run_freedos_boot_unicorn.py`). They are not part
of the matrix (the floppy fixture is built locally from the public
FreeDOS(98) distribution, not kept in git), but both boot the real
kernel to FreeCom and exercise the keyboard with `DIR`.

Set up the shared Python environment from the repository root with `uv sync`.
Run the matrix with `.venv/bin/python tests/run_tests.py`; the BASIC Makefile
uses the same `.venv` for its harness commands by default. `requirements.txt`
is an exported pip-compatible dependency list from `uv.lock`.

### Environment variables

Nothing in the suite names a machine-specific path (repo
AGENTS.md); the environment provides what it has:

- `MB_PYTHON` — a Python interpreter with the Unicorn
  binding, for the core layer (default: the runner's own
  interpreter, then `python3`; if none imports `unicorn`,
  the core layer is skipped). The BASIC layer uses the
  interpreter its own Makefile documents.
- `IA16_BIN`, `IA16_LIB` — the gcc-ia16 toolchain bin/lib
  directories, for building the probe IPLs (not needed when
  the toolchain is on `PATH` / needs no library path).
- `PC98_QEMU` — the fork's `qemu-system-i386` binary (standalone
  `tests/mb` runs; not used by the matrix).
- `PC98_FORK_BUNDLE` — the fork build bundle directory holding
  the bundled `pc98*.bin` files (standalone `tests/mb` runs).
- `PC98_GENUINE_DIR` — a directory holding a genuine split
  ROM set (genuine-diff and local verification material only,
  never committed).
- `MB_SCRATCH` — scratch directory for images and dumps
  (default: a fresh temporary directory; a tmpfs path keeps
  standalone runs fast).

Run a subset with e.g. `make test ARGS="--layers core,basic"`
or a single layer's script directly.

The default target configuration is the FDD-less original
model (kaz, 2026-12-03): the fork legs attach no floppy
drive for the in-scope cases (MB-1/MB-2/MB-6 run in that
configuration), and the FD-boot cases (MB-3/MB-4 and
CORE-IPL-HANDOFF) are `deferred` to the FDD generation
delta.

## Pre-push checks

Before pushing changes or opening a pull request, build the ROM banks
and run the repository-wide test matrix (covering both the `core`
BIOS/integration layer and the `basic` harness layer):

```sh
make version-check
make build
make test
```

`make version-check` verifies that `VERSION` and its derived copies
(`pyproject.toml`, `uv.lock`, `bios/src/bios/bios.h`, `bios/src/itf/itf.c`,
`spec/itf/spec-itf.md`, the BASIC banner in `bios/basic/src/entry.c`, and
the matching `bios/basic/tests/cases/*.toml` expectations) agree; bump
them all at once with `make bump VERSION=x.y.z`.

To run only the Unicorn-backed layers explicitly:

```sh
.venv/bin/python tests/run_tests.py --layers core,basic
```
