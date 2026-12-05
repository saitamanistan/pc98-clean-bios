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


## Measured refinement (2026-12-05)

Direct handler probes on the genuine set (the INT 1Ah/1Ch
measurement round for the int1a-1c item) resolved the gate
and the return shape:

- The gate is [0458h] bit 1 ALONE: the function activates
  with [05B3h] bit 7 in either state, and stays a no-op
  while [0458h] bit 1 is clear (all four gate states
  probed). The two-flag description above is the census's
  summary; the per-nibble split is in spec-1a-bank.md.
- Device absent: AH = 00h, no I/O, all other registers
  preserved (as above).
- Device present (gate set; measured against a stub
  device answering FFh): activity at ports 140h–14Eh —
  an 8251-style data/status pair at 140h/141h plus control
  ports 142h, 149h, 14Eh — and the return AH = 04h,
  AL = 4Dh, other registers preserved.
- Still UNVERIFIED: the device's identity and its
  protocol semantics. This tree implements the gate and
  the measured returns; the 140h port protocol is a
  deferred sub-part (spec-1a-bank.md). Pair coverage:
  CORE-1A-GATES (core layer).


## Present-state protocol (measured 2026-12-06)

The "Still UNVERIFIED" item above is closed: with a
stateful model of the 140h block attached (the harness
PP1284Stub; the device is the printer interface's IEEE
STD 1284 block, spec-parallel-1284.md), the genuine
handler's full sequence was measured. Nibble 7 is the
full Centronics mode set:

- Gate clear ([0458h] bit 1): AH = 00h no-op, as before.
- Recorded mode simple ([0458h] bit 2 clear): the
  conversion-adapter test in its mode-switch wrapper —
  149h <- 10h, 14Eh <- 00h, 142h <- 04h; 140h <- 7Fh,
  read 141h; if status bit 1 (+5V) is clear,
  140h <- FFh and read again — if bit 1 is now set,
  the adapter signature: the wrapper restores
  142h <- 04h, 149h <- 00h and the call returns
  AH = 06h, AL preserved. On pass: 142h <- 04h,
  149h <- 00h, then the set: 149h <- 10h, 14Eh <- 00h,
  INIT pulse 142h <- 04h, 00h, 04h, final status read.
- Recorded mode already full: the same data test
  without the mode writes (142h <- 04h, then the test),
  then 14Eh <- 00h, the INIT pulse and the final read;
  the adapter error returns at once after the second
  read.
- The return is the transform of the final status byte
  (spec-1a-bank.md): a ready printer (status C8h) gives
  AX = 05FDh; the open bus (FFh) gives the 044Dh the
  2026-12-05 round measured. Verified at all 256
  status bytes.
- Side effects: [0458h] bit 2 set (the mode is now
  recorded full), [05B3h] bit 5 clear (I/O mode left),
  the mode register left at 10h. No legacy-port
  activity, no other register changes.

Fully implemented in this tree; pair coverage
CORE-1A-PRESENT (and CORE-1A-GATES for the absent /
open-bus contracts).
