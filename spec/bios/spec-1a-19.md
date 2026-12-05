# Spec: INT 1Ah AH=19h — banked device function, nibble 9

Census class (a) confirmed defect, phase-3 rank 11 (4 programs,
7 sites; shared rank with AH=1Ah). No test pair yet: the
device semantics are UNVERIFIED (below).

## Identity

Member of the INT 1Ah banked device group: AH with bit 4 set
routes to a banked module dispatching on the low nibble of AH
only (see spec-1a-17.md). AH=19h reaches the nibble-9 device
function.

## Genuine provision — evidence

- Phase-3 (§2.3): nibble 9 is a real handler in the banked
  module, gated on the device-present flags at 00458h bit 1
  and 005B3h bit 7; device absent → return with AH=00h and no
  other effect.

## Inputs

- AH = 19h. Device-specific parameter registers: UNVERIFIED.

## Outputs / return convention

- Device absent: AH = 00h, no other effect.
- Device present: UNVERIFIED.

## Work-area side effects

- None with the device absent. Device present: UNVERIFIED.

## Caller expectations (census)

- 4 programs, 7 confirmed call sites.

## Free BIOS status at 1ef291a74a

Missing: AH=19h falls through the free INT 1Ah dispatch with
registers unchanged (the device-absent AH=00h contract is not
honoured either).

## UNVERIFIED

- The served device, its parameter registers, outputs and
  side effects when present (phase-3 §4).


## Measured refinement (2026-12-05)

Direct probes on the genuine set (2026-12-05) show nibble
9 is not a device operation at all but a flag sense over
the two gate cells, with no I/O in any state:

- [0458h] bit 1 clear -> AH = 00h (either state of
  [05B3h] bit 7).
- [0458h] bit 1 set -> AH = 01h, plus 80h when [05B3h]
  bit 7 is also set (AH = 81h).

AL and every other register are preserved. The "device
present: UNVERIFIED" gap above is thereby closed for this
nibble: the table above is the whole contract. Fully
implemented in this tree; pair coverage CORE-1A-GATES.


## Readout completed (measured 2026-12-06)

The two-cell sweeps are complete (every bit of both
cells, alone and in combination; no I/O in any state,
the mode register's value irrelevant):

- [0458h] bit 1 clear -> AH = 00h.
- [0458h] bit 1 set -> AH = 01h, plus 02h when [0458h]
  bit 2 (the recorded current mode) is set, plus
  [05B3h] bits 7:5 verbatim at AH bits 7:5 (80h/40h/
  20h — bit 7 is the 1284-equipped flag, bits 6:5 the
  published IEEE 1284 mode field; bit 5 is also the
  I/O-mode state nibble Bh sets).

AL and every other register are preserved. Implemented
in this tree (the bit-2 and bits 6:5 terms are new);
pair coverage CORE-1A-GATES, CORE-1A-PRESENT.
