# BEEP

## Contract

- **Form:** `BEEP [<switch>]`.
- **Switch:** 1 turns the internal speaker on (continuous), 0 turns it off.
- **Omitted:** sounds the speaker for a fixed time, the same as `PRINT CHR$(7)`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `BEEP` entry, printed
  p. 32.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `BEEP 1` leaves the speaker sounding until `BEEP 0`.
- `BEEP` without an argument sounds for a bounded interval.
- UNVERIFIED: the exact duration of the single beep.
