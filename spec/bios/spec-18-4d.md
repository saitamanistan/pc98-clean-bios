# Spec: INT 18h AH=4Dh — 256-colour (PEGC) mode control

Graphics (LIO) group sheet. Provision class P (census
phase 3). This function is a PC-9821-generation addition: it
does not appear in the 1992 TDB's normal-mode function list.
No test pair yet.

Project status (2026-12-04): NOT implemented in this
project. AH=4Dh is a PC-9821-generation function and the
current target is the original model; implementation is
deferred to the PC-9821 generation delta.

## Identity

Engages or releases the analogue 256-colour (PEGC
packed-pixel) mode on PC-9821-class machines.

## Genuine provision — evidence

- Phase-3 (§2.1): the AH=4Dh table entry in the graphics
  module of the genuine VX/9821-generation ROM lands on a
  substantive handler.

## Inputs

- AH = 4Dh.
- CH = 1: engage the 256-colour extension. CH = 0: release
  it. (The free implementation's reading of the genuine
  handler; for any other CH value it sets only the mode bit
  in the work byte.)

## Outputs / return convention

- No register is changed and no return value is produced
  (free implementation). CF behaviour UNVERIFIED.

## Work-area side effects

- The free implementation maintains the second graphics
  state byte at 054Dh: bit 7 set while the extension is
  engaged, cleared on release; bit 2 is set on every path,
  and on release the byte is first reduced to its bit 7
  plus bit 2 — stated in the free source to mirror the
  genuine handler. Genuine-side measurement UNVERIFIED.

## Caller expectations (census)

- 2 programs, 5 confirmed call sites. Census classification:
  ok (both BIOSes provide).

## Free BIOS status at 1ef291a74a

Implemented (`int18_pegc_mode`): gated on the extension
regime bits of [0597h] and on a PEGC presence readback
(port 9A0h selector 0Ah — an implementation-side presence
test), then performs the mode flip-flop sequence shared
with AH=30h's analogue path.

## UNVERIFIED

- The genuine handler's exact gating conditions and whether
  CH values other than 0/1 are contractual; the genuine
  work-area byte semantics beyond the free implementation's
  account; CF behaviour.
