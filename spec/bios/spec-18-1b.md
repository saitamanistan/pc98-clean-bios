# Spec: INT 18h AH=1Bh — KCG access mode set

Census class (a) confirmed defect. Phase-3 rank 6 by frequency, but
the **first fix candidate**: the only defect executed inside a boot
window. Test pair: `test-18-1b.c` (expected red at 1ef291a74a).

## Identity

Selects the KCG (kanji character generator) access mode: whether
font patterns are reached by character code or by direct dot
addressing. A mode switch, not a data transfer.

## Genuine provision — evidence

- Phase-3 (§2.1): the genuine INT 18h main table target for AH=1Bh
  is a substantive handler; the NP21W map names the function
  (KCG access mode set).
- Register-level behaviour read from the genuine handler head
  during pair production (spec facts only): it compares AL against
  0 and 1, updates CRT_MODE bit 3, writes one byte to port 68h,
  and preserves AX (push/pop around the body).

## Inputs

- AH = 1Bh.
- AL = 0: select code access (dot-addressing off).
- AL = 1: select dot access.
- AL = any other value: no action.

## Outputs / return convention

- No register outputs. All registers are preserved, including AX.
- No carry convention is defined; the handler returns with a
  plain RET inside the BIOS's INT 18h frame.

## Work-area side effects

- AL=0: bit 3 of CRT_MODE (0053Ch) is cleared, and 0Ah is written
  to the KCG mode port (68h).
- AL=1: bit 3 of CRT_MODE (0053Ch) is set, and 0Bh is written to
  port 68h.
- Other AL: no work-area or port change.

## Caller expectations (census)

- 10 programs, 24 confirmed call sites; executed in a traced boot
  window (a boot loader switches the mode before DOS starts).
- Callers are on the console/FEP path: they expect the mode switch
  to take effect in both the work-area mirror (CRT_MODE bit 3,
  which other BIOS functions test) and the KCG hardware port.
- Phases 1–2 originally filed this as "gaiji pattern read-back,
  pair of AH=1Ah" — that reading was wrong; the function takes no
  buffer and returns no pattern.

## Free BIOS status at 1ef291a74a

Missing: the INT 18h dispatch falls through for AH=1Bh, leaving
registers and work area unchanged.

## UNVERIFIED

- Whether any caller depends on the port-68h value being readable
  back (the spec asserts only the CRT_MODE mirror and register
  preservation; the port write itself is not observable through
  the pair test).

## Implementation status (reverse audit, 2026-12-06)

Not implemented in-tree at main `d54ca4b`. There is no AH=1Bh case
in `display_dispatch` (`src/bios/display.c:357` default fall-through,
then graphics/keyboard reject), so CRT_MODE bit 3 is never updated
by this function and port 68h is written only as a side effect of
AH=0Ah (`src/bios/display.c:180`) and AH=14h
(`src/bios/display.c:296`), neither of which follows this sheet.
`spec/bios/INDEX.md` records the case CORE-KCG-MODE as expected-red.
The genuine contract above is unchanged.
