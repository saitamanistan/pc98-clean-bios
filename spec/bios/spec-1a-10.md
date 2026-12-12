# Spec: INT 1Ah nibble 0 — printer initialize

Banked low-nibble module (spec-1a-bank.md), nibble 0.
Call forms: AH = 10h and every bit-4-set alias with low
nibble 0 (measured: 90h, F0h behave identically).
Measured on the genuine set 2026-12-05.

## Identity

Initializes the parallel printer interface (an 8255 PPI):
programs the PPI mode, pulses the printer's reset line
through the system PPI, and finishes with a status sense.

## Ports

- 40h — printer data (not written by this function).
- 42h — printer status (read once, at the end).
- 46h — printer PPI control / port C.
- 37h — system PPI control (BSR commands for port C).

## Behaviour (measured sequence, in order)

1. Port 37h ← 0Dh (BSR: set system port-C bit 6 — the
   printer reset line goes active).
2. Port 46h ← 82h (8255 mode set: group A mode 0, port A
   output, port C output, port B input).
3. Port 46h ← 00h (port C ← 00h).
4. A long settling delay (65536 writes to the 5Fh wait
   port).
5. Port 46h ← 01h (port C ← 01h).
6. Port 46h ← 0Fh (BSR: set port-C bit 7 — PSTB inactive).
7. Port 37h ← 0Ch (BSR: clear system port-C bit 6 — the
   reset line releases).
8. Read port 42h (status).

## Outputs / return convention

- AH = bit 2 of the final status read (01h when the
  printer can accept data, 00h otherwise).
- AL and every other register are preserved.

## Evidence

- Genuine probes 2026-12-05: the ordered port trace above
  (identical for AH = 10h, 90h, F0h); AH = 01h with status
  FFh, AH = 00h with status 00h — the return is the final
  status sense, not a constant.

## Pair test

CORE-PRT-INIT (tests/cases.json): asserts the ordered
port sequence (delay collapsed) and both return values
against the harness printer stub's ready flag.
