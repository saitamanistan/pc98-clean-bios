# CLS statement

## Reference contract

The N88-BASIC(86) Reference Manual describes `CLS [function]`. The optional
function defaults to 1: 1 clears the text screen, 2 clears the graphics
viewport, and 3 clears both. The manual gives `CLS` and `CLS 2` as examples
(printed p. 47).

## Current ROM subset

- `CLS` and `CLS 1` clear the 80-column by 25-row text screen.
- Clearing removes the previously visible text and homes the text cursor to
  the upper-left cell. Statements after CLS on the same line continue there.
- `CLS 2` clears the current graphics viewport; `CLS 3` clears that viewport
  and the text screen.
- If `VIEW` specified a border colour, `CLS` preserves the border and clears
  only its interior.
- The current implementation supports the default 640×400 canvas and explicit
  `VIEW` rectangles. Mode-dependent default bounds still await `SCREEN`.
- This contract applies in direct and stored-program execution.

Harness observation models the screen as a captured output buffer: CLS discards
captured output produced before it, so a later PRINT is the only remaining
visible text. The QEMU/Unicorn path clears the text VRAM and resets the output
cursor.

Cases: `cls_text_default`, `cls_text_mode1`, `gfx_cls_graphics_clear`,
`gfx_cls_both_clear`.

## Evidence

NEC *N88-BASIC(86) Reference Manual*, CLS entry, printed p. 47:
[manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).
