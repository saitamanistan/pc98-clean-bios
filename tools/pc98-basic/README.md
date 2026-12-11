# PC-98 BASIC interactive tool

Run the in-tree PC-98 BIOS and BASIC interactively. The tool
boots the built bank set in the Unicorn Engine, shows the
guest display in an SDL window, and sends keyboard input to
the guest. It is separate from the automated test suite.

## Views

The window shows one view at a time; the window title names
the current view and screen. Text is the primary view; the
graphics views render the original model's 96 KB graphics
VRAM (planes at A8000h/B0000h/B8000h) from emulated memory.

| Key | View |
| --- | --- |
| F1 | Text 80×25 (codes at A0000h, attributes at A2000h) |
| F2 | Graphics 640×200 monochrome — 6 screens |
| F3 | Graphics 640×200 8-colour — 2 screens |
| F4 | Graphics 640×400 monochrome — 3 screens |
| F5 | Graphics 640×400 8-colour — 1 screen |
| F6 / F7, PageUp / PageDown | Previous / next screen |

Monochrome 640×200 screens are enumerated plane-major: each
plane (B, R, G) holds two 16000-byte screens. 200-line modes
are line-doubled to the 640×400 window. Colour is composed
as B + 2·R + 4·G from the three planes.

Text attributes honoured: the colour bits, reverse video
(RV), underline (UL), and the display-enable bit (ST).
Blink (BL) is shown steady and the vertical-line bit (VL)
is not drawn. Kanji cells are rendered from the font's
JIS X 0208 table across their two cells. The hardware
(GDC) cursor is not shown — it is port-side state, not text
RAM; the BASIC's own cursor is part of its text output.

## Running it

Requirements: project Python dependencies (`uv sync`), a
built bank set (`build/banks`, from `make -C src`), and the
font image (from `make -C font`). The font defaults to
`build/font/pc98font.bin`; `--font` or `$PC98FONT` can select
another image.

```sh
uv run tools/pc98-basic/pc98_basic.py
```

Options: `--banks DIR`, `--font PATH`, `--view NAME` (initial
view), `--page N`, `--scale N` (window scale, default 2).

Keyboard: printable ASCII, Enter, Backspace, Tab, Escape
and Ctrl+letter are delivered to the guest as PC-98
make/break codes (SHIFT is synthesised per character). The
function keys belong to the tool (view switching) and are
not forwarded; keys outside the minimal BIOS keymap
(arrows, function keys) reach the guest as nothing. Close
the window, or Ctrl+C in the terminal, to quit.

## Scripted runs

`--script` takes semicolon-separated steps (`\;` is a
literal semicolon), useful for demonstrations and for
checking the tool itself:

```
wait:TEXT     run until TEXT appears on the text screen
keys:TEXT     type TEXT (\r = Enter, \t = Tab)
view:NAME     switch view (text, gfx200m, gfx200c, gfx400m, gfx400c)
page:N        select the graphics screen
pattern       write a test card into the graphics planes,
              in the current view's organisation
shot:PATH     save the current window content as a PNG
sleep:SEC     let the guest run for SEC seconds
```

Example — boot to the BASIC prompt, evaluate an expression,
then capture the text screen and a graphics test card:

```sh
uv run tools/pc98-basic/pc98_basic.py \
    --script 'wait:How many files;keys:\r;wait:Ok;keys:print 8/2\r;shot:text.png;view:gfx400c;pattern;shot:gfx.png'
```

`--screenshot PATH` additionally saves one PNG after the
script completes. A scripted run exits non-zero when a
`wait:` step times out (30 s by default, `--wait-timeout`)
or the guest faults.

## Limits

- The machine model is the harness-class one: stubbed port
  I/O, no timer interrupts, no DMA. Software interrupts are
  dispatched through the IVT by a hook, and keyboard IRQ1
  is delivered between slices — close enough to watch and
  drive the BIOS and BASIC, not a timing model.
- Graphics coverage is the original model's four
  organisations only; later generations' modes (16-colour
  E plane, PEGC) are out of scope for this tool.
