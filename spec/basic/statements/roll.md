# ROLL

## Contract

- **Form:** `ROLL [<vertical dots>][, <horizontal dots>][, {N|Y}]`.
- **Effect:** scrolls the graphics screen. A positive vertical count scrolls
  up and a negative count down; values 0 to ±199 are allowed in 640×200 mode.
  A positive horizontal count scrolls left and a negative count right; the
  horizontal amount is the largest multiple of 8 not greater than the given
  magnitude, within ±639.
- **Relation to `SCROLL`:** `ROLL` is the scrolling statement of the normal
  modes (the PC-9801 standard modes); `SCROLL` (display start row in graphics
  memory) applies only to the high-resolution modes of later machines.
- **Clearing:** `Y` fills the newly exposed area with the background colour;
  `N` or omission fills it with palette number 0.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ROLL` entry, printed
  p. 208.
- **ROM applicability:** manual contract; ROM measurement pending; the ROM
  baseline is 8 colours at 640×200/640×400.

## Tests

- A vertical scroll moves the drawn pattern by the requested dot count.
- A horizontal scroll moves by a multiple of 8 not exceeding the request.
- `Y` clears with the background colour and `N` with palette 0.
- UNVERIFIED: the exact vertical limit in 640×400 mode.
