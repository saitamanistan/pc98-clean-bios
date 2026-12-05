# Spec: INT 1Ch AH=01h — calendar write

Census class P (substantive provision), INT 1Ch unit.
Measured on the genuine set 2026-12-05 by decoding the
port-20h write stream of the genuine handler; see
spec-1c-00.md for the clock protocol facts both sheets
share.

## Identity

AH=01h writes the 6-byte calendar block at ES:BX into the
µPD4990A clock chip.

## Inputs

- AH = 01h.
- ES:BX — address of the 6-byte block, in the read layout
  of spec-1c-00.md ([0] year … [5] second).

## Behaviour (measured sequence)

1. Command phase, command 1 (SHIFT).
2. 48 data bits clocked out: buffer[5] first (the second),
   buffer[0] last (the year); each byte LSB-first. A bit is
   one write pair on port 20h — 07h|DATA·20h then
   17h|DATA·20h (DATA in bit 5).
3. Command phase, command 2 (TIMESET), which commits the
   shifted-in time.

## Outputs / return convention

- Every register is preserved; the buffer is not modified;
  no work-area cell changes. The only effects are the clock
  port writes above.

## Evidence

- Genuine probe 2026-12-05: writing the block
  91 C5 28 23 59 58 produced the data-bit stream
  58 59 23 28 C5 91 (second … year), bracketed by the
  command-1 and command-2 phases.

## Pair test

CORE-CAL-WRITE (tests/cases.json): the harness clock stub
captures the shifted-in bits; the case asserts the chip
commits exactly the block's bytes, and that a following
AH=00h read returns the same block.
