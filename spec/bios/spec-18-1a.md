# Spec: INT 18h AH=1Ah — user-character (gaiji) definition

Font-access group sheet (with spec-18-14.md). Provision class
P (census, bios-functions.md main table). Outside the minimal
set (minimal-boot.md §5: "Kanji-adjacent; out with kanji").
Test pair: CORE-FONT-GAIJI (tests/cases.json, core layer,
deferred — see the case's reason).

## Identity

Registers a caller-supplied 16x16 glyph pattern as a
user-defined character (gaiji) in the character generator's
RAM-backed gaiji area, so the character can afterwards be
displayed (text screen) and read back (AH=14h) like a ROM
glyph. The write side of the gaiji pair; AH=14h
(spec-18-14.md) is the read side.

## Genuine provision — evidence

- Census (bios-functions.md): the genuine INT 18h main-table
  target for AH=1Ah is a substantive handler; the reference
  map names the function (user-character definition).
- The register contract and the gaiji-row gate below are
  read from NP21W's handler and dispatch (spec-level facts
  only). No genuine-ROM dynamic measurement exists yet.
- ../font/font.md §3: JIS rows 76h and 77h are the gaiji
  area; their image slots are blank, neither loader loads
  them, and the machine's CG window accepts pattern writes
  for exactly this area — it is RAM-backed at run time.

## Inputs

- AH = 1Ah.
- BX = segment of the caller buffer, CX = its offset
  (buffer address BX:CX, as for AH=14h).
- DX = the character code of the gaiji cell to define:
  DH = the JIS row, DL = the JIS cell. Only DH = 76h or
  77h takes effect (NP21W's handler gates on exactly
  these two rows); any other code is ignored — no pattern
  is stored and no error is reported.
- Buffer + 2: the 32-byte pattern to register, in the same
  row-interleaved order AH=14h returns (per row: left-half
  byte, right-half byte; MSB is the leftmost dot).
  The buffer's size word at +0 is not consulted (NP21W).

## Outputs / return convention

- None: no register carries a result and no work-area cell
  is defined as an output. The effect is in the CG store:
  the registered pattern is what AH=14h returns for the
  same code, and what the text screen renders for it.

## Work-area side effects

- None recorded in the sources consulted. UNVERIFIED
  against the genuine ROM.

## Caller expectations (census)

- No confirmed call sites in the census corpus. Callers are
  FEP/application software that need private glyphs; they
  rely on the registration persisting until power-off or
  re-registration (the store is battery-backed RAM on the
  machine class that has one — persistence across reset is
  UNVERIFIED here).

## Free BIOS status

Implemented 2026-12-05 (kanji growth stage): h_gaiji_define
in src/bios/display.c gates on DH = 76h/77h and stores the
buffer's row-interleaved pattern through the CG port
window (A9h writes, which the window accepts for exactly
the gaiji area). The core harness models the gaiji area
as a RAM store, blank at reset; CORE-FONT-GAIJI passes
(register/read-back round-trip, non-gaiji rows gated).
The KCG mode (AH=1Bh, spec-18-1b.md) remains separate.

## UNVERIFIED

- CF behaviour: no carry convention is recorded.
- Whether the genuine handler validates the pattern size
  or the cell range inside rows 76h/77h (DL outside
  21h–7Eh), and what it does with such a call.
- Whether a registration survives a warm reset on the
  genuine machine, and whether POST clears the gaiji area.
  Settles with: an NP2kai measurement (register, reset,
  read back through AH=14h).
- Interaction with the KCG access mode (AH=1Bh): as for
  AH=14h, no interaction is recorded and none is measured.
