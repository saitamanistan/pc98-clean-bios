# Spec: INT 1Ah AH=30h — print string

Census class P (substantive provision), the INT 1Ah
legacy family (bit 4 clear). Measured on the genuine set
2026-12-05.

## Identity

Prints a counted byte string to the parallel printer,
through the nibble-1 single-character path
(spec-1a-11.md).

## Inputs

- AH = 30h.
- ES:BX — address of the bytes; CX = the byte count.

## Behaviour (measured)

- For each of the CX bytes, in order: the nibble-1 write
  (poll port 42h bit 2, port 40h ← byte, strobe pair on
  port 46h). The count alone bounds the loop — a 00h byte
  inside the count is printed like any other (no NUL
  termination).
- BX advances by CX; CX ends at 0.

## Outputs / return convention

- AH = 00h (the string function clears AH at the end,
  unlike the single-character path's AH = 01h).
- AL = 0Fh when at least one character was written (the
  character routine's residue); AL is preserved when
  CX = 0.
- DX and every other register are preserved.

## Evidence

- Genuine probes 2026-12-05: CX = 3 over "ABC\0Z" wrote
  data bytes 41 42 43 and returned AX = 000Fh, BX + 3,
  CX = 0; CX = 5 wrote 41 42 43 00 5A; CX = 0 wrote
  nothing and returned AX = 0000h (entry AL preserved).

## Caller expectations (census)

- The genuine BASIC bank calls AH = 30h
  (../basic/genuine-basic-bios-calls.md §1) — this is the
  printer path behind BASIC's LPRINT on this set.

## Pair test

CORE-PRT-STRING (tests/cases.json): asserts the captured
byte stream (including an embedded NUL), the BX/CX
advance and the return registers.
