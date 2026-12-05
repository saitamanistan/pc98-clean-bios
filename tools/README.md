# tools/

Build scripts, firmware image assembly, and the gates
(bank sizes, layout, checksums) that every build must pass.

The pc98-basic directory contains the official interactive BASIC tool. It
boots the built bank set on the Unicorn Engine, shows text and graphics in an
SDL window, and accepts guest keyboard input. Start it with
`uv run tools/pc98-basic/pc98_basic.py`; see its README for controls and
scripted runs. It is not part of the build or automated test suite.

The gnome-basic directory contains an optional GTK4 input panel for
`pc98-basic`. Submitted BASIC lines go to the running guest as keyboard input;
output remains in the SDL window rendered from guest VRAM. See its README for
dependencies and launch options.

## cmt_wav.py

Bench-side cassette WAV codec (not part of the ROM): it
turns a framed cassette byte stream into FSK audio and
back, standing in for a tape drive while debugging the
CMT load path.  The mark/space frequencies are required
parameters with no defaults - they are unverified bench
calibration, and the spec (spec/basic/statements/cassette-load.md)
records them as such.

The font-chart directory is a bench utility in the same spirit: it
renders a character chart through the PC-98 BASIC tool with a chosen
font image and verifies every rendered cell against the font data
(the rendering check of spec/font/font.md); see its own README.
