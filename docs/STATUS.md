# Project Status & Technical Notes

Updated: 2026-12-11

## Current State

- **IDE BIOS (`spec/bios/spec-1b-ide.md`, `src/bios/ide.c`):** POST primary-master `IDENTIFY` detection (geometry cached at `0000:05F0..05F5h`), `INT 1Bh` services (`INITIALIZE`, `SENSE`, extended `SENSE`, 512-byte LBA/CHS PIO `READ`/`WRITE` for classes `00h`/`80h` unit 0), and primary-master fixed-disk IPL boot (`1FC0:0000`, `0584h=80h`, `"IPL1"` signature check). `FORMAT` is not implemented.
- **FDD / Display / Keyboard / RTC (`src/bios/fd.c`, `keyboard.c`, `int1b.c`):**
  - FDD: DMAC ch.2 DMA transfer with TC wait (`11h` bit 2) and 64 KiB bounce buffer (`9E00:0000`), MFM `READ ID (4Ah)` with `0Ah` fallback, `0x5F`-paced `fdc_sense_int` polling, cylinder-boundary seek in `fd_walk`, `N > 3` validation restricted to transfer/format commands.
  - Display/Keyboard/RTC: 24 kHz 400-line cell heights in `disp_mode_set`; non-ASCII scan codes (`36h–6Fh`, arrows/function keys) enqueued as `(AL=00h, AH=make)`; `INT 1Ch AH=00h` reads uPD4990A RTC.
  - `INT 1Bh` stack moved from `0030:FFFE` to `0030:00FE` (reserved BIOS stack area).
- **ROM BASIC (`bios/basic/`):** 44/44 live genuine-ROM corpus match ([basic-compatibility.md](basic-compatibility.md)); 409/409 CPU harness cases pass (including 18/18 `[Boot Repl]`); 20/20 recorded serial transcripts match. `DRAW` and `AKCNV$` are out-of-scope DISK BASIC features (`Feature not available` on genuine ROM).
- **Tools & Runners (`tools/`, `unicorn-harness/`):** `make -C tools test` (`tests/test_tools.py`), `setup-dot-tools.sh` (supports system `ia16-elf-gcc` and `~/.local/bin/uv`), and `n86basic` (`--instructions` `K`/`M`/`G` suffixes, `--headless`/`--no-headless` live SDL rendering, `SIGINT` stop).

## Emulator Verification

- **Unicorn:** Core BIOS + IDE cases (66/66 expectations, 8 IDE cases) and BASIC CPU/diff harnesses run in WSL `.venv`.
- **NP21W (real-ROM / HLE-disabled):** MS-DOS 3.30D boots from FDD, displays the menu with date/time and arrow keys, and completes `DIR C: /P` on IDE#0 (including free-space calculation and return to `A>`). Note: when HLE is enabled, NP21W rewrites reset (`FD80:0000`), `INT 1Bh` (`FD80:A800`), and `D8000h` stubs — always verify vectors before claiming project-ROM execution.
- **QEMU-pc98 TCG:** Executed project reset/POST and `INT 1Bh` against a raw payload clone (`MB-IDE-READ` `probe-ide.S` passed: `AH=84h` geometry `203/16/63`, `AH=06h` LBA 0 matched byte-for-byte, image hash unchanged). DOS boot under QEMU TCG and `FORMAT` target enumeration remain open.

## Open Issues & TODO

- **P0 — POST extended memory check:** Specify, test, and implement A20 enable + protected-mode extended memory probe above 1 MiB (`0000:0401h` / `0000:0594h`, `MEMORY 640KB + xxxxKB OK`) in `src/bios/post.c` (+ `.S` helper) and verify in NP21W real-ROM mode.
- **P1 — IDE / DOS / FORMAT:** Diagnose DOS startup under QEMU TCG to a verified prompt; measure `FORMAT` `INT 1Bh` calls and verify target listing on cloned media (no formatting writes).
- **P2 — BASIC harness & FFT demos:**
  - `FFT001.BAS`–`FFT009.BAS` emit `?SN` at `CONSOLE ,,,1` (`FFT001` without that clause prints `REAL SIGNAL` before a later unverified `?SN`). Measure `CONSOLE ,,,1` on genuine ROM.
  - Update 3 `test_run_basic.py` tests referencing removed `basic_gfx_ext.bin` and debug `f800:7ff0` ITF boot fault in `rom_test_suite.py`.

## Technical Notes & Conventions

- **Workflow:** `spec/` is the source of truth (**SPEC → tests → implementation → verification**). Skipped tests are not passes.
- **WSL toolchain:** `ia16-elf-gcc` and Python 3.12 `.venv` run in WSL. Never run `uv sync` against `.venv` from Windows (breaks Linux symlinks).
- **Disk safety:** Always test against cloned media; never run `FORMAT` writes on source images.
- **BASIC cold start:** `basic_cold_continue` emits `Disk version`; only the no-resident/no-program path asks `How many files(0-15)?` and stores the count at `0060:0504h` (bare Return default `UNVERIFIED`).
- **BASIC Bank 7 cold-code gates** (`F800:4000`+, physical `FC000h` in CPU harness):

| Gate | Purpose | Notes |
| --- | --- | --- |
| `F800:4000` | Numeric `PRINT USING` formatter | Near request in `AX` |
| `F800:4004`, `F800:4008` | MBF double encode / decode | Near request in `AX` |
| `F800:400C` | Single-precision print formatter | Stack request; uses `SS` as `DS`, restores `DS` |
| `F800:4014` | Error-handler statement scanner | Uses `SS` as `DS`, restores `DS` |
| `F800:401C` | Error-text lookup | Uses `CS` as `DS`, returns ROM offset, restores `DS` |
