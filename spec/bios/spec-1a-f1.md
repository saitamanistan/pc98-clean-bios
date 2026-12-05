# Spec: INT 1Ah AH=F1h — served by the nibble-1 bank handler

Census class (a) confirmed defect, phase-3 rank 15 (2 programs,
2 sites; shared rank with AH=F0h). No test pair yet.

## Identity

AH=F1h has bit 4 set, so the genuine INT 1Ah banked dispatch —
keyed on the low nibble of AH only — routes it to the nibble-1
handler of the banked module (see spec-1a-17.md for the
dispatch rule). Nibble 1 is in the real-handler set {0,1,2,5,
6,7,8,9,A,B,D}.

## Genuine provision — evidence

- Phase-3 (§2.3, §6 item 15): AH=F1h is served by aliasing —
  the nibble-1 handler — and is classed a confirmed defect
  because the free BIOS does not reproduce that routing.

## Inputs

- AH = F1h. Remaining registers follow the nibble-1 handler's
  contract, not isolated by phase 3 for this call form:
  UNVERIFIED.

## Outputs / return convention

- UNVERIFIED for this call form.

## Work-area side effects

- UNVERIFIED for this call form.

## Caller expectations (census)

- 2 programs, 2 confirmed call sites, using the Fxh form; the
  low-nibble dispatch is part of the contract.

## Free BIOS status at 1ef291a74a

Missing: AH=F1h falls through the free INT 1Ah dispatch.

## UNVERIFIED

- Same open points as spec-1a-f0.md, for the nibble-1 handler.


## Measured refinement (2026-12-05)

The nibble-1 handler's contract is now isolated in
spec-1a-11.md, and direct probes on the genuine set
(2026-12-05) measured AH = F1h as identical to AH = 11h
(status poll, data write, strobe pair, AX = 010Fh).
AH = B1h was measured identically, which settles the
B1h routing caveat of spec-1a-f0.md for the measured
state: B1h lands on the nibble-1 handler and behaves as
the printer write; no PCI-style distinction was observed
(whether some machine state distinguishes it remains
UNVERIFIED, spec-1a-11.md). Pair coverage: CORE-PRT-WRITE.
