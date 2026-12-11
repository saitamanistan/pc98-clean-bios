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
