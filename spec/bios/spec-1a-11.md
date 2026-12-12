# Spec: INT 1Ah nibble 1 — printer write character

Banked low-nibble module (spec-1a-bank.md), nibble 1.
Call forms: AH = 11h and every bit-4-set alias with low
nibble 1 (measured: 91h, F1h and B1h behave identically).
Measured on the genuine set 2026-12-05.

## Identity

Writes one character to the parallel printer, waiting for
the printer to be able to accept it.

## Inputs

- AH = 11h (or an alias form), AL = the character.

## Behaviour (measured)

1. Poll port 42h until bit 2 reads 1 ("can accept data";
   each poll iteration also writes the 5Fh wait port).
   There is no timeout: with bit 2 held at 0 the handler
   polls indefinitely and writes nothing.
2. Port 40h ← AL (data).
3. Port 46h ← 0Eh (BSR: clear port-C bit 7 — PSTB active).
4. Port 46h ← 0Fh (BSR: set port-C bit 7 — PSTB inactive).

## Outputs / return convention

- AH = 01h.
- AL = 0Fh (the last control value written to port 46h).
- Every other register is preserved.

## Notes

- AH = B1h arrives at this same entry (census); in the
  measured state it is indistinguishable from AH = 11h —
  no PCI-style ports are touched. Whether some machine
  state makes the entry distinguish B1h remains
  UNVERIFIED.
- This is the single-character path that AH = 30h
  (spec-1a-30.md) loops over.

## Evidence

- Genuine probes 2026-12-05: status 04h/FFh → one poll,
  then data + strobe pair, AX = 010Fh; status 00h →
  9088 polls within the probe budget, no data write.

## Pair test

CORE-PRT-WRITE (tests/cases.json): asserts the captured
data byte, the strobe pair and the return registers
against the harness printer stub.
