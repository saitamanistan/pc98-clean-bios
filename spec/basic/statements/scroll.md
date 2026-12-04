# SCROLL

## Contract

- **Form:** `SCROLL [<expression>]`.
- **Effect:** sets the Y coordinate in graphics memory that appears at the top
  of the display. With `SCROLL 100`, memory row 100 is shown as the first
  visible row, so the screen is a window into a taller graphics memory.
- **Example from the source:** `SCROLL 100` maps memory (0, 100) to display
  (0, 0).
- **Evidence:** excerpt from the graphics-screen section (5.2 グラフィック画面)
  of the PC-9800 BASIC manual supplied as project material. The command is
  missing from one independent command list, which is therefore incomplete.
- **ROM applicability:** manual contract; ROM measurement pending. Whether the
  command is present on a specific ROM revision is UNVERIFIED.

## Tests

- After `SCROLL n`, the pixel drawn at memory row n appears at display row 0.
- A pixel drawn above row n does not appear on the display.
- UNVERIFIED: the accepted range of the argument, its default value, and the
  interaction with `SCREEN` mode changes and with `VIEW`.
