# Kanji display: the text path and the graphics path

Written 2026-12-05 at the owner instruction. This sheet
specifies how character output reaches the screen in genuine
N88-BASIC(86) when the text contains kanji — the two display
paths, their geometry, and where the in-tree implementation
stands for each. The language-level side (what a kanji
string is, and the functions that operate on it) is
[kanji-strings.md](kanji-strings.md); the BIOS font read the
graphics path rests on is
[../bios/spec-18-14.md](../bios/spec-18-14.md).

## The two paths

The machine has two video planes (text RAM at `A0000h` and graphics VRAM at
`A8000h`/`B0000h`/`B8000h`/`E0000h`), which the display CRTC mixes on output:

- **Text screen (console output, all `SCREEN` modes): code out, hardware
  renders.** Console output (`PRINT`, `LOCATE`, error messages, `Ok` prompt)
  always writes character codes and attributes into text RAM (`A0000h`),
  regardless of `SCREEN` mode (`SCREEN 0`–`3`, measured on genuine ROM
  2026-12-07). The character generator (CG) hardware turns codes into glyphs
  from the font ROM. Software never plots `PRINT` text into graphics VRAM.
- **Graphics screen (drawing statements + program-driven CG reads):**
  Graphics statements (`LINE`, `CIRCLE`, `PSET`, `PAINT`) write pixels into
  graphics VRAM. A program that wants to render glyphs into graphics VRAM
  fetches each glyph pattern from the font ROM (through the BIOS font read,
  `INT 18h AH=14h`, or the CG port window) and plots the dots itself.

## Text path — contract

- The genuine interpreter writes text RAM directly
  (MEASURED: genuine-basic-bios-calls.md — the screen path
  is text-RAM writes plus text-GDC port programming; the
  interpreter issues no INT 18h calls at all). The BIOS
  text functions exist for other callers, not for the
  interpreter.
- An ANK character occupies one text cell. A kanji
  character occupies two consecutive cells: the code word
  in text RAM carries the CG code — low byte = JIS row
  (ku) − 20h, high byte = JIS cell (ten) — in the first
  cell, and the paired second cell selects the right half
  of the glyph (the form the machine CG renderer consumes;
  read from NP21W text renderer, spec-level).
- Gaiji (rows 76h/77h) display identically once registered
  (../bios/spec-18-1a.md); the text path does not
  distinguish ROM glyphs from registered ones.
- Colour and attributes come from the text attribute plane
  exactly as for ANK; a kanji pair carries one attribute
  for both cells (the attribute form is the machine text
  convention; the interpreter-side details are UNVERIFIED,
  below).

## Graphics path — contract

- **Correction (MEASURED 2026-12-07 on genuine ROM):** `SCREEN` (modes 0–3)
  does **not** redirect `PRINT` or console output into graphics VRAM.
  `PRINT` continues to write to text RAM (`A0000h`) on all `SCREEN` modes,
  and graphics VRAM remains untouched by `PRINT`.
- `INT 18h AH=14h` (`../bios/spec-18-14.md`) remains available for programs
  that explicitly fetch font glyphs (ANK through `DH = 80h`, kanji through
  JIS row/cell) to plot into graphics VRAM themselves.

## In-tree status (at fc6e212)

- Text path, ANK: implemented (the M0 display set). Kanji:
  the interpreter emits the exact ESC K + JIS X 0208 byte
  stream for a kanji PRINT — verified byte-identical to
  the stream the genuine machine renders as kanji by the
  2026-12-05 genuine-vs-in-tree comparison
  (~/qemu-pc98-notes/kanji-compare/COMPARISON.md), which
  also corrected the form itself: the canonical bracketed
  form is JIS, not Shift_JIS (ESC K + Shift_JIS prints
  blanks on the genuine ROM). The interpreter needs no
  change and no Shift_JIS handling anywhere. What does
  not exist yet is the display-side assembly: no in-tree
  layer turns the byte stream into text-RAM code pairs
  (the bench harness does not populate text RAM from
  console output, the packaged leg's MDL writes bytes as
  ANK cells), and the bench runner loses the text twice —
  it reads listings as ASCII (a non-ASCII listing is
  refused at load) and its text extraction replaces every
  byte outside 20h–7Eh with a space, without interpreting
  the ESC K … ESC H spans.
- Graphics path, ANK: implemented — PRINT on a graphics
  screen plots ANK text (basic/examples/graphics_demo.bas
  renders on SCREEN 3 through the MDL). Kanji: no
  double-byte plotting exists; the interpreter passes the
  bytes to the MDL one at a time and no glyph fetch
  (AH=14h is unimplemented, ../bios/spec-18-14.md) or
  two-byte assembly happens. The japan_map sample shipped
  with a romaji legend for exactly this reason.
- LOCATE is unimplemented (?SN), so even ANK label
  placement on a graphics screen is limited to PRINT
  order and SPC/TAB.

## Implementation (2026-12-05, kanji growth stage)

Both paths are implemented, closing gap-list items 1–4
(item 5, LOCATE, stays open and out of this stage):

- The assembly lives in the MDL legs (basic/src/
  mdl_qemu.c, mdl_harness.c): each tracks the KI/KO span
  state of the console byte stream and assembles JIS
  pairs. The interpreter is untouched — its stream was
  already the genuine stream.
- Text path: a pair becomes the text-RAM code word
  (ten << 8 | (ku − 20h)) in the first cell and the same
  word in the paired right-half cell, attribute E1h as
  for ANK; rows 29h–2Bh take one cell. The harness leg
  writes the same words into its VRAM shadow, so both
  legs assert through the cases' vram mechanism.
- Console output in `SCREEN 0–3`: stays on the text path
  (both MDL legs write to text RAM, matching genuine ROM).
  `INT 18h AH=14h` remains wired for explicit BIOS font reads.
- Bench runner: run_basic.py reads listings as latin-1
  bytes and its text extraction interprets ESC K … ESC H
  spans, placing JIS pairs as kanji code words (the
  renderer in tools/ then draws them from the region).

## Gap list (for japan_map-style kanji labels)

An implementation that closes kanji display must provide,
in dependency order:

1. BIOS AH=14h font read and AH=1Ah gaiji definition
   (../bios/spec-18-14.md, ../bios/spec-18-1a.md), with a
   font source the BIOS can read (the project font image,
   ../font/font.md).
2. Display-side assembly of a double-byte character from
   the console byte stream (KI/KO bracketing,
   kanji-strings.md) in the MDL legs — the interpreter's
   stream itself is already the genuine stream (above),
   so no interpreter change and no Shift_JIS handling.
3. On the graphics path: glyph plotting for the assembled
   character — 16x16 fetch and plot, 16-dot advance — in
   the MDL graphics leg, beside the existing ANK plotting.
4. On the text path: text-RAM code pairs for the
   assembled character in the packaged-ROM leg, a bench
   harness leg that populates text RAM from console
   output, and the bench runner fixes (read listings as
   latin-1 bytes; interpret ESC K … ESC H spans in the
   text extraction, placing JIS pairs as kanji code
   words). The renderer in tools/ is kanji-capable from
   a real text RAM region; the bench did not feed it one.
5. LOCATE (statements/locate.md) for label placement, or
   an accepted positioning substitute.

## UNVERIFIED

- Graphics-path colour/attribute semantics on the genuine
  ROM: which colour a kanji glyph takes (the COLOR
  foreground?), whether the interpreter plots opaquely
  (background written) or transparently, and how a
  graphics-screen PRINT interacts with the text-window
  scroll region. Settles with: NP2kai, genuine ROM —
  SCREEN 3, COLOR n, PRINT a kanji string, screenshot
  plus graphics-VRAM dump around the cells.
- The exact advance and line-wrap behaviour when a kanji
  character straddles the right edge of the graphics
  screen (wrap whole character, or plot split?). Settles
  with the same NP2kai session, printing 41 kanji on one
  line.
- Text-path attribute details for a kanji pair (one
  attribute word or two; secret/reverse bit behaviour).
  Settles with: NP2kai text-RAM dump after a coloured
  kanji PRINT.
- Whether the genuine interpreter uses AH=14h itself for
  the graphics path or reads the CG window directly; its
  console output is internal (the census shows no INT 18h
  use at all, so a direct CG-window read is the likelier
  internal route — the observable contract above is
  unaffected).

## Tests

BASIC cases in `basic/tests/cases/kanji.toml`:
`kanji_print_text_screen` (the text-RAM code-pair expectation) and
`kanji_print_graphics_screen` (verifies that `PRINT` after `SCREEN 3`
still writes the JIS code pairs to text RAM and leaves graphics VRAM
clear).
