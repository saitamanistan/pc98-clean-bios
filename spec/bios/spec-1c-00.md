# Spec: INT 1Ch AH=00h — calendar read

Census class P (substantive provision), INT 1Ch unit.
Measured on the genuine set 2026-12-05 (direct-entry probe of
the genuine handler with a bit-level feed on the clock data
port); this sheet records the measured contract, not a
reconstruction.

## Identity

INT 1Ch is the calendar / interval-timer BIOS. AH=00h reads
the calendar clock (a µPD4990A serial clock chip) into a
6-byte block at ES:BX.

## Hardware facts (measured at the port)

- Command/control byte: port 20h. Bit fields, from the
  genuine write stream: bits 2–0 carry a standing 111b field
  in every clocking write; bit 3 (08h) is STB; bit 4 (10h) is
  CLK; bit 5 (20h) is DATA.
- Serial data in: port 33h, bit 0 only.
- A command phase clocks 4 DATA bits (the command value,
  LSB first) with CLK 0→1 write pairs (20h ← 07h|DATA·20h,
  then 20h ← 17h|DATA·20h), then pulses STB (20h ← 0Fh,
  then 20h ← 07h).
- Commands used by this vector: 1 = SHIFT (open the serial
  transfer), 2 = TIMESET (commit the shifted-in time),
  3 = TIMEREAD (latch the time for shifting out).

## Inputs

- AH = 00h.
- ES:BX — address of a 6-byte receive block.

## Behaviour (measured sequence)

1. Command phase, command 3 (TIMEREAD).
2. Command phase, command 1 (SHIFT).
3. A settling wait (36 writes to the 5Fh wait port).
4. 48 data bits: each bit is sampled from port 33h bit 0,
   then one clock pulse is issued (20h ← 17h, 20h ← 07h).
   Bits assemble LSB-first into bytes. The first byte off
   the wire is stored at ES:[BX+5], the last at ES:[BX+0]
   (the chip sends the second first and the year last;
   exactly 48 bits are consumed, with no prefix bits).

## Outputs / return convention

- The 6-byte block at ES:BX:
  [0] year (BCD), [1] (month << 4) | weekday,
  [2] day (BCD), [3] hour (BCD), [4] minute (BCD),
  [5] second (BCD).
- Every register is preserved (the entry pushes and restores
  all registers around the handler); the only writes are the
  6 block bytes and the clock ports above.

## Evidence

- Genuine probe 2026-12-05: feeding the chip-order stream
  58 59 23 28 C5 91 (second … year) produced the buffer
  91 C5 28 23 59 58 — the exact reversal, 48 bits consumed.

## Pair test

CORE-CAL-READ (tests/cases.json): the harness clock stub
presents a programmed time; the case asserts the buffer
layout, the reversal and register preservation.

## UNVERIFIED

- The weekday nibble's numbering base (the block layout is
  measured; no caller in the census interprets the weekday).
- Behaviour when the clock chip does not answer (the genuine
  handler has no timeout path in the measured flow; the
  block would read back as the port's idle bits).
