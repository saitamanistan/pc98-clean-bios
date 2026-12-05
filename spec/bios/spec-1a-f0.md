# Spec: INT 1Ah AH=F0h — served by the nibble-0 bank handler

Census class (a) confirmed defect, phase-3 rank 15 (2 programs,
2 sites; shared rank with AH=F1h). No test pair yet.

## Identity

AH=F0h has bit 4 set, so the genuine INT 1Ah banked dispatch —
keyed on the low nibble of AH only — routes it to the nibble-0
handler of the banked module (see spec-1a-17.md for the
dispatch rule). Nibble 0 is in the real-handler set {0,1,2,5,
6,7,8,9,A,B,D}.

## Genuine provision — evidence

- Phase-3 (§2.3, §6 item 15): AH=F0h is served by aliasing —
  the nibble-0 handler — and is classed a confirmed defect
  because the free BIOS does not reproduce that routing: its
  INT 1Ah dispatch matches only its own AH values and falls
  through for F0h.

## Inputs

- AH = F0h. Remaining registers follow the nibble-0 handler's
  contract, which phase 3 did not isolate for the F0h call
  form: UNVERIFIED.

## Outputs / return convention

- UNVERIFIED for this call form (the handler's own contract
  applies, whatever the caller passes).

## Work-area side effects

- UNVERIFIED for this call form.

## Caller expectations (census)

- 2 programs, 2 confirmed call sites. The callers use the Fxh
  form, so — as with AH=97h — the low-nibble dispatch is part
  of the contract: an implementation keyed on the full AH byte
  misses these callers.

## Free BIOS status at 1ef291a74a

Missing: AH=F0h falls through the free INT 1Ah dispatch.

## UNVERIFIED

- Whether AH=F0h's callers intend the nibble-0 function itself
  or rely on an F0h-specific meaning in another BIOS
  generation; on the genuine ROM measured in phase 3 the call
  lands on the nibble-0 handler either way.
- The AH=B1h routing caveat (phase-3 §4): B1h's path inside
  the bank is unsettled and may interact with how an
  implementer structures the dispatch; B1h itself is not in
  the defect list (never called in the corpus).


## Measured refinement (2026-12-05)

The nibble-0 handler's contract is now isolated in
spec-1a-10.md, and direct probes on the genuine set
(2026-12-05) measured AH = F0h as identical to AH = 10h:
the same ordered port sequence (37h/46h writes, the long
5Fh delay, the closing status read) and AH = 01h with a
ready printer. The "UNVERIFIED for this call form" gaps
above are closed. Pair coverage: CORE-PRT-INIT.
