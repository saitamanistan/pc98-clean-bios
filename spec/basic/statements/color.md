# COLOR

## Contract

- The genuine ROM accepts `COLOR=(palette,colour)` for digital palette
  entries. With the default palette, `(2,7)` produced port bytes A8=37h,
  AA=15h, AC=76h, AE=04h. `(3,2)` produced A8=27h, AA=15h,
  AC=26h, AE=04h. Bounds and other display modes remain UNVERIFIED.

- **Form:** `COLOR [<function code>][, <background>][, <border>][, <foreground>][, <palette mode>]`.
- **Text function code** (no palette number meaning; it does not change with the
  palette):
  - monochrome text (`CONSOLE ,,0`): 0 normal, 1 secret, 2 blink, 3 secret,
    4 reverse, 5 reverse secret, 6 reverse blink, 7 reverse secret;
  - colour text (`CONSOLE ,,1`): 0 black, 1 blue, 2 red, 3 purple, 4 green,
    5 cyan, 6 yellow, 7 white.
- **Background / border / foreground:** palette numbers for the graphics
  background, the graphics border and the text/graphics foreground.
- **Border encoding:** the 8-colour number uses bit 0 = blue, bit 1 = red
  and bit 2 = green. The BIOS border UCW encodes those planes as
  `0GRB0000b`, so BASIC palette number 5 (green + blue) is written as 50h.
  The BIOS register contract is specified in [`../../bios/spec-18-44.md`](../../bios/spec-18-44.md).
- **Palette mode:** selects 8- or 16-colour display; 16-colour display is a
  DISK-mode feature (chapter 1, §2).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `〔1〕COLOR` entry,
  printed pp. 79–83.
- **ROM applicability:** manual contract; ROM measurement pending; the ROM
  baseline is 8 colours.

## Tests

- Setting a function code changes the treatment of subsequently printed text
  (normal, reverse, hidden, blinking).
- In colour mode the function code selects the documented colour.
- The foreground set here is used by drawing statements that omit a palette.
- `COLOR ,,5` writes 50h to the BIOS border-colour port 6Ch.
- UNVERIFIED: behaviour of a function code outside 0–7 and palette mode values
  on the ROM bank.
