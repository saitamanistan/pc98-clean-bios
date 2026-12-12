# Unicorn Harnesses

All Unicorn-based emulators, CPU-level harnesses, and differential runners for PC-98 BIOS and ROM BASIC live here:

- `bios/` — Bare CPU+ROM BIOS harness (`bios_harness.py`) and PC-98 graphics hardware model (`pc98_gfx_hw.py`, `test_pc98_gfx_hw.py`).
- `basic/` — BASIC CPU-level harness (`harness.py`), batch runner (`run_basic.py`), and packaged-ROM serial runners (`rom_serial_test.py`, `rom_test_suite.py`).
- `diff/` — Fast C+Unicorn genuine-ROM vs. clean-room BASIC differential runner (`run_unicorn_diff.py`, `unicorn_pc98_c.c`, `Makefile`).
