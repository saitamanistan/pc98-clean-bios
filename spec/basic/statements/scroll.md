# SCROLL

## Contract

- **Form:** `SCROLL [<expression>]`.
- **Effect:** sets the Y coordinate in graphics memory whose row appears at the
  top of the display; the hardware then scrolls vertically through the larger
  memory plane without moving the picture in memory. With `SCROLL 100`,
  memory (0, 100) appears at display (0, 0).
- **Availability:** a high-resolution mode command of later machines (the
  PC-98XL and its generation), not part of the original PC-9801 graphics. It
  is not usable in the normal modes (the PC-9801 standard modes); to scroll
  the graphics screen in a normal mode, `ROLL` is used instead.
- **Evidence:** excerpt from the graphics-screen section (5.2 グラフィック画面)
  of a PC-9800 BASIC manual supplied as project material; the command is
  missing from one independent command list, which is therefore incomplete.
  The reference in hand lists `SCROLL` only in appendix E.
- **ROM applicability:** ROM BASIC of the high-resolution generation;
  UNVERIFIED until measured, and not part of the original PC-9801 baseline.

## Tests

- After `SCROLL n`, the pixel at memory row n appears at display row 0.
- Pixels above row n are outside the visible area.
- UNVERIFIED: the accepted argument range, the default value, whether it works
  in the 640×200 and 640×400 modes, and the interaction with `SCREEN` and
  `VIEW`.
