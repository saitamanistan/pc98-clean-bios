# Spec: INT 18h AH=4Ah — LIO graphics function

Census class (a) confirmed defect, phase-3 rank 13 (3 programs,
3 sites). No test pair yet: the parameter contract is not
settled enough to assert more than provision (see UNVERIFIED).

## Identity

A function of the LIO graphics group (INT 18h AH=40h–4Dh), the
BIOS graphics library reached through the extension side of the
INT 18h dispatch.

## Genuine provision — evidence

- Phase-3 (§2.1, §3 item 7): in the genuine LIO dispatch table,
  AH=4Ah has a real entry to a substantive handler. The provided
  LIO set is {40h–4Ah, 4Dh}; 4Bh/4Ch/4Eh/4Fh point at a bare
  return and are not provided.

## Inputs

- AH = 4Ah. The register-level parameter contract is
  UNVERIFIED (below).

## Outputs / return convention

- UNVERIFIED beyond provision.

## Work-area side effects

- UNVERIFIED.

## Caller expectations (census)

- 3 programs, 3 confirmed call sites, in graphics code that
  otherwise uses the implemented LIO functions (AH=40h–43h,
  4Dh). A caller reaching AH=4Ah on the free BIOS falls through
  with registers unchanged, so whatever state change it expected
  does not happen.

## Free BIOS status at 1ef291a74a

Missing: the free LIO implements only AH=40h–43h and 4Dh of
the range; AH=4Ah falls through.

## UNVERIFIED

- The function's name, parameter registers, outputs and side
  effects (phase-3 §4 lists AH=4Ah/4Dh semantics beyond
  provision as unsettled; 4Dh is implemented in the free BIOS
  in any case). Settling this needs a caller-driven measurement
  on the genuine ROM before a test pair can be written.
