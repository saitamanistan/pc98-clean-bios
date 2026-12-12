# Spec: INT 1Ah AH=17h — banked device function, nibble 7

Census class (a) confirmed defect, phase-3 rank 14 (2 programs,
2 sites; AH=97h is the same function — see spec-1a-97.md).
No test pair yet: the device semantics are UNVERIFIED (below).

## Identity

INT 1Ah carries two families: the cassette group (AH with bit 4
clear) and a banked device group (AH with bit 4 set). The banked
group does not dispatch on the full AH: the genuine entry routes
every bit-4-set AH except B4h into a banked module that
dispatches on the **low nibble of AH only**. AH=17h therefore
reaches the nibble-7 device function, and AH=97h reaches the
same code.

## Genuine provision — evidence

- Phase-3 (§2.3): nibble 7 is one of the real handlers in the
  banked module (nibbles {0,1,2,5,6,7,8,9,A,B,D} real; {3,4,C}
  stubs). The nibble-7 handler is gated on device-present
  flags: work-area 00458h bit 1 and 005B3h bit 7 record whether
  the underlying device is installed; with the device absent
  the function reduces to a return with AH=00h and no other
  effect.

## Inputs

- AH = 17h (or 97h). Device-specific parameter registers:
  UNVERIFIED.

## Outputs / return convention

- Device absent: AH = 00h, no other effect (a defined no-op).
- Device present: UNVERIFIED.

## Work-area side effects

- None with the device absent. Device present: UNVERIFIED.

## Caller expectations (census)

- 2 programs, 2 confirmed call sites (plus 1 for the 97h
  alias). Callers probe/use the device through the BIOS; on
  the free BIOS the call falls through, so even the
  device-absent no-op contract is not honoured (AH keeps the
  caller's value instead of returning 00h).

## Free BIOS status at 1ef291a74a

Missing: the free INT 1Ah dispatch handles the printer
functions and the print-string function only; AH=17h falls
through with registers unchanged.

## UNVERIFIED

- Which device the nibble-7 function serves, its parameter
  registers, outputs and side effects when present (phase-3
  §4 lists the 1Ah nibble-7/8/9/A/B/D device semantics as
  unsettled). A future pair test can already assert the
  device-absent contract (AH=00h return) once an implementer
  confirms which installed-device state the test machine
  presents.
