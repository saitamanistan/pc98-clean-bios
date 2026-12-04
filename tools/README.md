# tools/

Build scripts, firmware image assembly, and the gates
(bank sizes, layout, checksums) that every build must pass.

The unicorn-demo directory is a standalone interactive viewer: it boots
the bank set on the Unicorn Engine and shows the text and
graphics screens in an SDL window. It is a debugging aid,
not part of the build or the test suite; see its own README.

The gnome-basic directory contains a GTK4 input panel for that
emulator. Submitted BASIC lines go to the running guest as keyboard
input; output remains in the SDL window rendered from guest VRAM.
See its README for dependencies and launch options.

## cmt_wav.py

Bench-side cassette WAV codec (not part of the ROM): it
turns a framed cassette byte stream into FSK audio and
back, standing in for a tape drive while debugging the
CMT load path.  The mark/space frequencies are required
parameters with no defaults - they are unverified bench
calibration, and the spec (spec/basic/statements/cassette-load.md)
records them as such.

The font-chart directory is a bench utility in the same spirit: it
renders a character chart through the unicorn demo with a chosen
font image and verifies every rendered cell against the font data
(the rendering check of spec/font/font.md); see its own README.
