# Spec: INT 18h AH=0Fh — text display area set (multiple partitions)

Census class (a) confirmed defect, phase-3 rank 3 (20 programs,
36 sites). Test pair: `test-18-0f.c` (expected red at
1ef291a74a).

## Identity

Defines several text display areas (scroll partitions) at once
from a caller-supplied table, extending the single-area set of
AH=0Eh. This is the function split-screen editors and viewers
use to give each window its own scroll region.

## Genuine provision — evidence

- Phase-3 (§2.1, §3 item 3): the genuine INT 18h table target for
  AH=0Fh is a substantive handler.
- Register-level behaviour read from the genuine handler head
  during pair production (spec facts only): its first action is
  to store CX, BX, DH and DL into the four work-area cells listed
  below, then it processes the table through that published
  pointer. The NP21W BIOS model agrees on the register mapping
  and on the per-entry processing.

## Inputs

- AH = 0Fh.
- BX = segment of the partition table.
- CX = offset of the partition table.
- DH = partition number the entries start at.
- DL = number of table entries.
- Table entry (4 bytes each): a start word (text-VRAM address of
  the area's first line, in the same units AH=0Eh takes in DX)
  and a line-count word.

## Outputs / return convention

- No register outputs are defined.
- Carry convention: UNVERIFIED (no caller in the census corpus
  was observed testing CF after this call).

## Work-area side effects

- 0053Eh (word) ← CX (table offset).
- 00540h (word) ← BX (table segment).
- 00547h (byte) ← DH (partition number).
- 0053Dh (byte) ← DL (entry count).
- The text GDC's scroll-parameter block is loaded from the
  table: per entry, the start address (stored halved, in
  character units) and the line count scaled by the raster
  height of the current text mode, placed at the slot selected
  by the partition number.

## Caller expectations (census)

- 20 programs, 36 confirmed call sites (phase 1 found it in the
  FEP/console set; phase 2 showed it is mainstream application
  usage, not an FEP quirk).
- Callers expect the published work-area pointer/count cells to
  reflect the call afterwards — other BIOS consumers (and the
  callers themselves, on mode changes) read them back.

## Free BIOS status at 1ef291a74a

Missing: the INT 18h dispatch falls through for AH=0Fh, leaving
registers and work area unchanged. AH=0Eh (single area) is
implemented, so single-window programs work and multi-window
ones silently keep the POST display area.

## UNVERIFIED

- The carry convention (above).
- Behaviour for a partition number or count beyond the GDC
  scroll block's four slots (the genuine processing stops at the
  end of the block; exact clamping was not measured).

## Hardware encoding (uPD7220 GDC)

- **PRAM (`70h + slot * 4`, 4 bytes):**
  - Bytes 0–1: `start_chars` (SAD, little-endian).
  - Bytes 2–3: `LEN` (raster-line count) is encoded in bits 13..4 (`lines_raster << 4`), with bit 14 (`40h` in byte 3) set for wide display (`WD`).
- **Mode set (`RESET` / `SYNC`):**
  - `RESET` (`00h`) takes 0 parameters.
  - `SYNC` (`0Eh` display off / `0Fh` display on) takes 8 timing bytes; for 24 kHz text CRT: 80-column `{10h, 4Eh, 07h, 25h, 07h, 07h, 90h, 65h}`, 40-column `{10h, 26h, 07h, 25h, 07h, 07h, 90h, 65h}`.
## Implementation status (reverse audit, 2026-12-06)

Not implemented in-tree at main `d54ca4b`. `display_dispatch` has no
AH=0Fh case and falls through to `default: return 0`
(`src/bios/display.c:357`); INT 18h then tries the graphics and
keyboard dispatches, which also reject it, so the call returns with
all registers and the work area unchanged — none of the stores this
sheet specifies ([053Eh], [0540h], [0547h], [053Dh], GDC scroll
block) take place. `spec/bios/INDEX.md` records the case
CORE-DISP-AREA-MULT as expected-red. Implementation note for whoever
picks this up: the in-tree display code uses [053Eh]/[0540h] as its
private cursor-on/display-on flags (`src/bios/bios.h:81,83`), which
collide with this sheet's partition fields. The genuine contract
above is unchanged.
