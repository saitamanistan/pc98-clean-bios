# Unicorn Harnesses

All Unicorn-based emulators, CPU-level harnesses, and differential runners for PC-98 BIOS and ROM BASIC live here:

- `bios/` — Bare CPU+ROM BIOS harness (`bios_harness.py`) and PC-98 graphics hardware model (`pc98_gfx_hw.py`), with unit tests in `test_bios_harness.py` and `test_pc98_gfx_hw.py`. The harness can also load raw FD images (`load_raw_fd`) and optionally model GDC VSYNC (`Machine(..., gdc_vsync=True)`); `tests/freedos-boot/run_freedos_boot_unicorn.py` uses both to boot a real FreeDOS(98) image.

  ```sh
  .venv/bin/python -m unittest unicorn-harness/bios/test_bios_harness.py \
      unicorn-harness/bios/test_pc98_gfx_hw.py
  ```
- `basic/` — BASIC CPU-level harness (`harness.py`), batch runner (`run_basic.py`), and packaged-ROM serial runners (`rom_serial_test.py`, `rom_test_suite.py`).
- `diff/` — Fast C+Unicorn genuine-ROM vs. clean-room BASIC differential runner (`run_unicorn_diff.py`, `unicorn_pc98_c.c`, `Makefile`).
