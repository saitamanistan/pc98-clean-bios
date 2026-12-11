# Sound BIOS — specification

Status: not yet specified; a later item.

The Sound BIOS is the 16 KiB ROM of the PC-9801-86 sound
board: driver code that programs the YM2608 (OPNA) on
behalf of calling software; it carries no audio data.
NP21W substitutes its own HLE implementation when the ROM
is absent, so a clean implementation is only needed for
full compatibility with software that calls the Sound BIOS.
