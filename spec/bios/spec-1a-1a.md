# Spec: INT 1Ah AH=1Ah — banked device function, nibble A

Census class (a) confirmed defect, phase-3 rank 11 (4 programs,
7 sites; shared rank with AH=19h). No test pair yet: the
device semantics are UNVERIFIED (below).

## Identity

Member of the INT 1Ah banked device group: AH with bit 4 set
routes to a banked module dispatching on the low nibble of AH
only (see spec-1a-17.md). AH=1Ah reaches the nibble-A device
function. Not to be confused with INT 18h AH=1Ah (gaiji font
registration) — a different vector and function.

## Genuine provision — evidence

- Phase-3 (§2.3): nibble A is a real handler in the banked
  module, gated on the device-present flags at 00458h bit 1
  and 005B3h bit 7; device absent → return with AH=00h and no
  other effect.

## Inputs

- AH = 1Ah. Device-specific parameter registers: UNVERIFIED.

## Outputs / return convention

- Device absent: AH = 00h, no other effect.
- Device present: UNVERIFIED.

## Work-area side effects

- None with the device absent. Device present: UNVERIFIED.

## Caller expectations (census)

- 4 programs, 7 confirmed call sites.

## Free BIOS status at 1ef291a74a

Missing: AH=1Ah falls through the free INT 1Ah dispatch with
registers unchanged.

## UNVERIFIED

- The served device, its parameter registers, outputs and
  side effects when present (phase-3 §4).
