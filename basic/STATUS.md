# Status — ROM BASIC

Summary sheet for the in-tree ROM BASIC interpreter (reflecting `main` / `HEAD` `a6d3556`, 2026-12-11). See `../spec/basic/README.md` and `../spec/basic/coverage.md` for current contracts, and `../docs/HANDOFF.md` for detailed handoff notes.

## Snapshot (`HEAD` `a6d3556`)

| Metric | Value | Source / Notes |
| --- | --- | --- |
| BASIC image (banks 5–6) | 64 KiB flat (`basic.bin`) | Unified 64 KiB image; replaced earlier 32 KiB + `basic_gfx_ext.bin` split |
| BIOS / Cold code (bank 7) | BIOS 32,749 B · Cold 13,840 B | 2,528 B free in bank 7 before reset vector (`make -C src banks`) |
| ITF image | 2,717 B | `make -C src banks` |
| CPU harness (`tools/harness.py`) | **377 / 377 pass** | 0 failed (verified live on `HEAD`) |
| Packaged ROM (`rom_test_suite.py`) | 0 / 314 pass (branch issue) | Faults at `f800:7ff0` during ITF boot on `HEAD`; `test_run_basic.py` (2/11) still references removed `basic_gfx_ext.bin` |
| Genuine-diff (44 programs) | **39 match / 5 diff / 0 err** | Latest local checkpoint (`docs/HANDOFF.md`, 2026-12-07) |

## Feature Matrix

| Area | Status | Implemented | Open / Out of Scope |
| --- | --- | --- | --- |
| **Boot & Handover** | Done (boot) | Head stubs, RAM-copy to `9000h`, BIOS page-back (`043Dh=02h`), seg `0060` parity, `INT C6h`/`B4h` scan & 4-step handover, `Disk version` + `How many files` prompt, DOS fixed entries (`611Eh`/`7FECh`), `n86basic` CLI | Runtime `INT C6h` services; `INT 1Eh` (bare `iret`); bare-Return default file count unverified |
| **Tokens & LIST** | Done | Genuine token stream (`01h–08h` spaces, counted names, int/`&H`/line-ref/MBF floats, `\` `0xFE`, `MAP` `32h`, `FFh` fns, `ESC K..H`, DISK `1Ah`), in-ROM tokenizer, packed `kwtab.c` | 71/72 corpus files match (1 damaged tail line) |
| **REPL & Store** | Done | 128-char line editor, sorted line store, `LIST`, `RUN [line]` (clears vars/stacks, closes COM1), direct mode, genuine error messages (replacing generic `?SN`) | Auto-loaded programs still halt on finish |
| **Control & Errors** | Done | `GOTO`, `FOR`/`NEXT` (10 frames, `STEP 0`/neg, zero-trip skip), `IF`/`THEN`/`ELSE` (nested, string cmp), `GOSUB`/`RETURN` (10 frames), `ON...GOTO`/`GOSUB`, `ON ERROR GOTO`, `ERROR`, `ERR`/`ERL`, `RESUME [0\|NEXT\|line]` | `NEXT I,J` lists; `*label` execution |
| **Numeric & MBF Runtime** | Done (core) | Native MBF32/MBF64 runtime (`mbf32.c`/`mbf64.c`); single & double `+ - * / ^`; `DEFINT`/`DEFDBL`/`DEFSTR` + suffixes; `DEF FN` (multi-arg, shadowing); `ABS`..`TAN`, `RND`, `CSNG`/`CDBL`/`CINT`, `CVD`/`MKD$`, `HEX$`/`OCT$`; `SWAP` (all types); `CLEAR`; `RANDOMIZE <seed>`; `PRINT USING` | 5 remaining genuine-diff corpus mismatches; `RANDOMIZE` prompt; `CLEAR` size args; double trig/log (DISK only) |
| **Arrays, Strings & DATA** | Partial | `DIM` (multi-type 2D/3D), `OPTION BASE 1`, `ERASE`; string comparisons, `+` concat, `DATA`/`READ`/`RESTORE` | String `INPUT`; remaining array/name identity edge cases (`ed01`, `st18`) |
| **Display, Serial & Kanji** | Partial | `PRINT` (`;`, `,`, `TAB`), `POS`, `SCREEN`/`COLOR`/`CLS`/`LINE`/`CIRCLE`/`PAINT`/`POINT`; `OPEN`/`LOAD COM1:` (direct 8251A); `ESC K..H` JIS kanji (text+gfx), `KLEN`/`KMID$`/`KTYPE`/`KEXT$`/`KINSTR`, BIOS `AH=14h`/`1Ah` | 40-col `POS`; `CONSOLE ,,,1` (`FFT` demos hit `?SN`); `DRAW` **removed** (`?SN`, out of ROM scope); `KNJ$`/`JIS$`/`KACNV$` (DISK only); `AKCNV$` unmeasured |

## Recent Milestones (Post-Kanji Stage → `HEAD`)

| Date | Milestone | Key Changes | Result |
| --- | --- | --- | --- |
| 2026-12-05 | Kanji stage | `ESC K..H` JIS, BIOS `AH=14h`/`1Ah`, text+gfx kanji, 5 K-fns, string `DATA`/`READ` | 231/231 CPU · 172/172 ROM |
| 2026-12-06 | 64 KiB & Bank 7 layout | Unified 64 KiB BASIC in banks 5–6 (dropped `basic_gfx_ext.bin`); `basic_cold.bin` at `F800:4000` (bank 7); native MBF32/MBF64 runtime | Replaced C float/libgcc double |
| 2026-12-07 | `DRAW` & Compatibility | Removed `DRAW`; added `PRINT USING`, double ops, `DEF*`, `SWAP`, `DEF FN`, compound `CVD`, `ON ERROR GOTO`/`RESUME`, cold-start prompt | 327 CPU · 268 ROM; **39/44 genuine-diff** |
| 2026-12-08–10 | Parity & Tooling | `EXP`/`SQR`/trig/LIST parity, `ERASE`/arrays, `LOAD COM1:` 8251A, DOS fixed entries (`611Eh`/`7FECh`), genuine error msgs, `n86basic` CLI | **377/377 CPU harness** (`HEAD`) |

## Build, Gates & Toolchain

| Item | Location / Command | Details |
| --- | --- | --- |
| **Bank 7 cold gates** | `F800:4000`–`401C` | `4000`: `PRINT USING`; `4004`/`4008`: MBF64 encode/decode; `400C`: single formatter; `4014`/`401C`: error scanner & text lookup |
| **Build targets** | `make -C basic all` / `make -C src banks` | Produces `basic.bin`, `basic_harness.bin`, `basic_cold.bin`, and `build/banks/*` (`runtime.a` + `runtime_mbf.a`) |
| **Test runners** | `tools/harness.py`, `tools/rom_test_suite.py`, `./tools/qemu_check.sh` | Unicorn CPU harness, packaged-ROM suite, and headless QEMU QMP check |
| **Toolchain** | `.tools/ia16/` + `.venv` | `ia16-elf-gcc` 6.3.0 (LTO size flags), `binutils-ia16-elf` 2.39, Python 3.11+ (`uv`), Unicorn 2.1.4 |
