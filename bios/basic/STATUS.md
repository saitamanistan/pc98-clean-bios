# Status — ROM BASIC

Summary sheet for the in-tree ROM BASIC interpreter (reflecting `merge/origin-main` `15dc453`, 2026-12-11). See `../spec/basic/README.md` and `../spec/basic/coverage.md` for current contracts, and `../docs/HANDOFF.md` / `../docs/basic-compatibility.md` for detailed handoff and compatibility notes.

## MBF bank-2 consolidation (2026-12-18)

The resident interpreter calls the shared MBF32/MBF64 library through the
bank-2 gate at `F800:0000`. It passes operands on its stack and receives
the result and overflow status in the same request. The numeric module calls
the library locally, and the kanji/DATA module calls the gate with bank 2
already mapped. Resident arithmetic now pays the bank-switch cost.

| Region | Used before | Used after | Free after |
| --- | ---: | ---: | ---: |
| Resident BASIC, before padding to 64 KiB | 65,319 B | 60,233 B | 5,303 B |
| CPU harness BASIC, before padding to 64 KiB | 64,573 B | 59,487 B | 6,049 B |
| Bank 2 numeric module, `0000h–2FFFh` | 11,649 B | 12,131 B | 157 B |
| Bank 2 kanji/DATA module, `3000h–3FFFh` | 2,943 B | 2,647 B | 1,449 B |
| Bank 7 BASIC cold code including the DOS entry, `4000h–65FFh` | 8,498 B | 8,498 B | 1,230 B |

## FFT verification (2026-12-13)

All nine [FFT demos](../../README.md#fft--spectrum-demo-comparison-clean-rom-vs-genuine-rom)
completed with zero differing graphics pixels. The CPU harness passed
423/423 cases and the packaged ROM passed 330/330, including an explicit
C backend run. These results supersede the older boot failure below.

## Snapshot (`merge/origin-main` `15dc453`)

| Metric | Value | Source / Notes |
| --- | --- | --- |
| BASIC image (banks 5–6) | 64 KiB flat (`basic.bin`) | Unified 64 KiB image; replaced earlier 32 KiB + `basic_gfx_ext.bin` split |
| Bank 2 extension modules | Numeric 11,051 B · Kanji/DATA 3,638 B | `basic_num_ext.bin` (`F800:0000`) and `basic_kanji_ext.bin` (`F800:3000`) (`make -C src banks`) |
| BIOS / Cold code (bank 7) | BIOS 32,749 B · Cold 12,170 B | 4,198 B free in bank 7 before reset vector (`make -C src banks`) |
| ITF / IDE images | ITF 2,717 B · IDE 3,659 B | `make -C src banks` |
| CPU harness (`unicorn-harness/basic/harness.py`) | **409 / 409 pass** | 0 failed (verified live on `merge/origin-main`) |
| Packaged ROM (`rom_test_suite.py`) | 0 / 314 pass (branch issue) | Faults at `f800:7ff0` during ITF boot; `test_run_basic.py` (8/11) has 3 errors referencing removed `basic_gfx_ext.bin` |
| Genuine-diff (44 programs) | **44 match / 0 diff / 0 err** | Verified live via `unicorn-harness/diff/run_unicorn_diff.py` (`24.22s`); see `../docs/basic-compatibility.md` |

## Feature Matrix

| Area | Status | Implemented | Open / Out of Scope |
| --- | --- | --- | --- |
| **Boot & Handover** | Done (boot) | Head stubs, RAM-copy to `9000h`, BIOS page-back (`043Dh=02h`), seg `0060` parity, `INT C6h`/`B4h` scan & 4-step handover, `Disk version` + `How many files` prompt (bare Return defaults to `2`), DOS fixed entries (`611Eh`/`7FECh`), `n86basic` CLI | Runtime `INT C6h` services; `INT 1Eh` (bare `iret`) |
| **Tokens & LIST** | Done | Genuine token stream (`01h–08h` spaces, counted names, int/`&H`/line-ref/MBF floats, `\` `0xFE`, `MAP` `32h`, `FFh` fns, `ESC K..H`, DISK `1Ah`), in-ROM tokenizer, packed `kwtab.c` | 71/72 corpus files match (1 damaged tail line) |
| **REPL & Store** | Done | Screen-model line editor (cursor roam, line readback, BS/DEL/Ctrl+U/E/K/X via bank 7 `F800:4028`), sorted line store, `AUTO`, `LIST`, `RUN [line]` (clears vars/stacks, closes COM1), direct mode, genuine error messages (replacing generic `?SN`) | Auto-loaded programs still halt on finish |
| **Control & Errors** | Done | `GOTO`, `FOR`/`NEXT` (10 frames, `STEP 0`/neg, zero-trip skip), `IF`/`THEN`/`ELSE` (nested, string cmp), `GOSUB`/`RETURN` (10 frames), `ON...GOTO`/`GOSUB`, `ON ERROR GOTO`, `ERROR`, `ERR`/`ERL`, `RESUME [0\|NEXT\|line]` | `NEXT I,J` lists; `*label` execution |
| **Numeric & MBF Runtime** | Done (core) | Native MBF32/MBF64 runtime (`mbf32.c`/`mbf64.c`, relocated to bank 2 `F800:0000`); single & double `+ - * / ^`; `DEFINT`/`DEFDBL`/`DEFSTR` + suffixes; `DEF FN` (multi-arg, shadowing); `ABS`..`TAN`, `RND`, `CSNG`/`CDBL`/`CINT`, `CVD`/`MKD$`, `HEX$`/`OCT$`; `SWAP` (all types); `CLEAR` (with size args); `RANDOMIZE` (with bare-prompt); `PRINT USING` | Double trig/log (DISK only) |
| **Arrays, Strings & DATA** | Partial | `DIM` (multi-type 2D/3D), `OPTION BASE 1`, `ERASE`; string comparisons, `+` concat, `DATA`/`READ`/`RESTORE` (including `E`/`D` exponents via bank 2 `F800:3000`) | String `INPUT` |
| **Display, Serial & Kanji** | Partial | `PRINT` (`;`, `,`, `TAB`), `WIDTH` (40/80-col) & `POS`, `SCREEN`/`COLOR`/`CLS`/`LINE`/`CIRCLE`/`PAINT`/`POINT`; `OPEN`/`LOAD COM1:` (direct 8251A); `ESC K..H` JIS kanji (text+gfx), `KLEN`/`KMID$`/`KTYPE`/`KEXT$`/`KINSTR`, BIOS `AH=14h`/`1Ah` | `DRAW` (`?SN`, DISK BASIC only); `KNJ$`/`JIS$`/`KACNV$` (DISK only); `AKCNV$` (DISK only) |

## Recent Milestones (Post-Kanji Stage → `merge/origin-main`)

| Date | Milestone | Key Changes | Result |
| --- | --- | --- | --- |
| 2026-12-05 | Kanji stage | `ESC K..H` JIS, BIOS `AH=14h`/`1Ah`, text+gfx kanji, 5 K-fns, string `DATA`/`READ` | 231/231 CPU · 172/172 ROM |
| 2026-12-06 | 64 KiB & Bank 7 layout | Unified 64 KiB BASIC in banks 5–6 (dropped `basic_gfx_ext.bin`); `basic_cold.bin` at `F800:4000` (bank 7); native MBF32/MBF64 runtime | Replaced C float/libgcc double |
| 2026-12-07 | `DRAW` & Compatibility | Removed `DRAW`; added `PRINT USING`, double ops, `DEF*`, `SWAP`, `DEF FN`, compound `CVD`, `ON ERROR GOTO`/`RESUME`, cold-start prompt | 327 CPU · 268 ROM; **39/44 genuine-diff** |
| 2026-12-08–10 | Parity & Tooling | `EXP`/`SQR`/trig/LIST parity, `ERASE`/arrays, `LOAD COM1:` 8251A, DOS fixed entries (`611Eh`/`7FECh`), genuine error msgs, `n86basic` CLI | **377/377 CPU harness** |
| 2026-12-11 | 44/44 Parity, Bank 2 & Editor | Bare-Return default `2`, `DATA` exponents, bare `RANDOMIZE` prompt, `CLEAR` size args, `WIDTH`/40-col `POS`; bank-2 relocation (`basic_num_ext.bin` + `basic_kanji_ext.bin`), `AUTO`, screen-model editor | **409/409 CPU harness · 44/44 genuine-diff** |
| 2026-12-13 | FFT parity | MBF32 LOG and subtraction rounding, SCREEN 3 word addressing in the C comparison harness | 9/9 graphics matches |

## Build, Gates & Toolchain

| Item | Location / Command | Details |
| --- | --- | --- |
| **Bank 7 cold gates** | `F800:4000`–`401C` | `4000`: `PRINT USING`; `4004`/`4008`: MBF64 encode/decode; `400C`: single formatter; `4014`/`401C`: error scanner & text lookup |
| **Build targets** | `make -C basic all` / `make -C src banks` | Produces `basic.bin`, `basic_harness.bin`, `basic_cold.bin`, and `build/banks/*` (`runtime.a` + `runtime_mbf.a`) |
| **Test runners** | `unicorn-harness/basic/harness.py`, `unicorn-harness/basic/rom_test_suite.py`, `./tools/qemu_check.sh` | Unicorn CPU harness, packaged-ROM suite, and headless QEMU QMP check |
| **Toolchain** | `.tools/ia16/` + `.venv` | `ia16-elf-gcc` 6.3.0 (LTO size flags), `binutils-ia16-elf` 2.39, Python 3.11+ (`uv`), Unicorn 2.1.4 |
