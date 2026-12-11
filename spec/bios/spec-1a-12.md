# Spec: INT 1Ah nibble 2 — printer status

Banked low-nibble module (spec-1a-bank.md), nibble 2.
Call form: AH = 12h (and bit-4-set aliases with low
nibble 2). Measured on the genuine set 2026-12-05.

## Identity

Senses whether the parallel printer can accept data.

## Behaviour (measured)

- One read of port 42h (printer status). No other I/O,
  no work-area effect.

## Outputs / return convention

- AH = bit 2 of the status byte: 01h when the printer can
  accept data, 00h otherwise.
- AL and every other register are preserved.

## Evidence

- Genuine probe 2026-12-05: a single-bit sweep of the
  status byte (01h…80h) — only bit 2 (04h) moves AH;
  FFh → AH = 01h, 00h → AH = 00h.

## Pair test

CORE-PRT-STATUS (tests/cases.json): asserts AH against
the harness printer stub's ready flag in both states,
and AL preservation.
