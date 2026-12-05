# Spec: INT 1Ah AH=97h — alias of the nibble-7 device function

Census class (a) confirmed defect, phase-3 rank 14 (1 program,
1 site; the AH=17h form has 2 programs, 2 sites — see
spec-1a-17.md). No test pair yet: the device semantics are
UNVERIFIED.

## Identity

AH=97h has bit 4 set, so the genuine INT 1Ah banked dispatch —
which keys on the low nibble of AH only — routes it to the
same nibble-7 device function as AH=17h. This is not a
separate function; it is the same contract reached through an
alias, and it is listed separately only because callers use
this exact AH value.

## Contract

Identical to spec-1a-17.md, including the device-present
gating (00458h bit 1 / 005B3h bit 7) and the device-absent
contract (return with AH=00h, no other effect).

## Caller expectations (census)

- 1 program, 1 confirmed call site. The caller deliberately
  uses the 9xh form, so an implementation that dispatches on
  the full AH byte would miss it: the low-nibble dispatch is
  part of the contract.

## Free BIOS status at 1ef291a74a

Missing, with AH=17h.

## UNVERIFIED

- Same as spec-1a-17.md (the served device and its semantics
  when present).


## Measured refinement (2026-12-05)

Direct probes on the genuine set (2026-12-05) confirm the
alias by measurement: AH = 97h in the device-absent state
returns AH = 00h with no I/O and all other registers
preserved, exactly as AH = 17h; the gate refinement of
spec-1a-17.md applies unchanged.
