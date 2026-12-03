# Spec: INT 18h AH=4Ah — LIO graphics function

Census class (a) confirmed defect, phase-3 rank 13 (3 programs,
3 sites). No test pair yet: the parameter contract is not
settled enough to assert more than provision (see UNVERIFIED).

## Identity

A function of the LIO graphics group (INT 18h AH=40h–4Dh), the
BIOS graphics library reached through the extension side of the
INT 18h dispatch.

Documented identity (TDB BIOS 1992, ch. 4 — auxiliary source):
描画モードの設定, the drawing mode set. It selects the GDC
drawing timing mode: flash drawing (VRAM writes allowed during
the display period, about 5x faster, at the cost of visible
flash on the CRT) versus flashless drawing (writes only
outside the display and refresh periods). The TDB figure gives
the input value as 06h for flash and 16h for flashless — bit 4
is the timing-mode bit — and states that all registers are
preserved. The register carrying the value did not survive the
book's OCR; it is settled by NP21W's dispatch (Inputs).

## Genuine provision — evidence

- Phase-3 (§2.1, §3 item 7): in the genuine LIO dispatch table,
  AH=4Ah has a real entry to a substantive handler. The provided
  LIO set is {40h–4Ah, 4Dh}; 4Bh/4Ch/4Eh/4Fh point at a bare
  return and are not provided.

## Inputs

- AH = 4Ah.
- CH = the mode value: 06h flash, 16h flashless (bit 4 is
  the timing-mode bit). Established 2026-12-04: NP21W's
  LIO dispatch passes CH to this handler.

## Outputs / return convention

- All registers preserved (TDB).

## Work-area side effects

- If [054Ch] (PRXCRT) bit 0 is set, the call does nothing
  (NP21W-measured gate).
- [054Dh] (PRXDUPD) bit 3 is set when CH bit 4 is 0 (flash)
  and cleared when CH bit 4 is 1 (flashless)
  (NP21W-measured).
- NP21W also stores CH into the slave GDC's SYNC parameter
  byte 0 (its GDC state shadow). The genuine handler's port
  sequence for that update is UNVERIFIED; this project
  records the state change only and issues no SYNC
  reprogramming (implementation note in
  spec/bios/minimal-boot.md section 11).

## Caller expectations (census)

- 3 programs, 3 confirmed call sites, in graphics code that
  otherwise uses the implemented LIO functions (AH=40h–43h,
  4Dh). A caller reaching AH=4Ah on the free BIOS falls through
  with registers unchanged, so whatever state change it expected
  does not happen.

## Free BIOS status at 1ef291a74a

Missing: the free LIO implements only AH=40h–43h and 4Dh of
the range; AH=4Ah falls through. In this project the
function is implemented in src/graphics.c (post-M0 growth,
2026-12-04).

## UNVERIFIED

- The genuine handler's port sequence for the SYNC
  parameter update (above); CF behaviour. The register,
  purpose and work-area contract are settled by NP21W's
  handler and the TDB, so a test pair can be written
  against the state contract.
