# src/test-rom-display — display test-ROM measurement

**This is standalone test-ROM code for measurement, not part of the production BIOS image.**
It exists to answer the M0 gate question of
`spec/bios/minimal-boot.md` §8: how large is a faithful C
implementation of the INT 18h display subset when compiled
with gcc-ia16 under the project flags? The measured result is
recorded in `spec/bios/minimal-boot.md` §8. Nothing here is wired
into a bootable image, and the real implementation does not
inherit this code.

**Erratum (2026-12-04):** this module polls the GDC status
at port 62h. The status register is read at port **60h**
(bit 2 = FIFO empty); 62h reads return FIFO data
(`spec/io-map.md`, corrected the same day from NP21W and
fork evidence, after the fork leg hung on the poll). The
size measurement is unaffected; the port number is the
only error, and the real implementation (`../bios/display.c`)
polls 60h.

## What is implemented

The §4 display subset, against the contracts in the NEC
PC-9800 Technical Data Book (BIOS volume) ch. 3, census
phase 3 §2.1, `spec/io-map.md` and `spec/memory-map.md`:

- MUST: AH=0Ah (CRT mode set), 0Ch (display start),
  16h (text VRAM initialize), 11h (cursor display start),
  13h (cursor position set).
- SHOULD (also in the §8 module): AH=0Bh (mode sense),
  0Dh (display stop), 0Eh (display area set, single),
  10h (cursor type set), 12h (cursor display stop).

Plus the INT 18h entry stub (inline asm in `int18.c` — the
one place the ABI fixes the code shape, per the language
policy) and the AH dispatch.

## Build

`make` (gcc-ia16 in the project `.tools/ia16`, flags as in
`basic/Makefile`: `-march=i8086 -Os -ffreestanding -nostdlib
-fno-jump-tables`). `make sizes` prints the per-symbol sizes.

## Modelling choices (so the number stays honest)

- Handlers are separate `noinline` routines reached through
  the dispatch switch, as in a real BIOS; register arguments
  arrive through a saved-register frame built by the stub.
- All work-area, VRAM, table and state access goes through
  far pointers, so the handlers never depend on the ambient
  DS (the toolchain restores DS from SS around far accesses).
- Module state is image data (`.data`) and is counted in the
  total; in the real BIOS those bytes live in the work area.
- GDC command numbers and parameter formats follow the
  µPD7220 datasheet (CSRFORM = 4Bh is also the data book's
  value). The SYNC parameter bytes are datasheet-format
  constants for the standard modes; the genuine ROM's exact
  bytes are a measurement item (`spec/bios/minimal-boot.md` §10),
  and constants of the same size appear in any faithful
  implementation.
