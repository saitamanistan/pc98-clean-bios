# Unicorn Harnesses

All Unicorn-based emulators, CPU-level harnesses, and differential runners for PC-98 BIOS and ROM BASIC live here:

- `bios/` — Bare CPU+ROM BIOS harness (`bios_harness.py`) and PC-98 graphics hardware model (`pc98_gfx_hw.py`), with unit tests in `test_bios_harness.py` and `test_pc98_gfx_hw.py`. The harness can also load raw FD images (`load_raw_fd`), optionally model GDC VSYNC (`Machine(..., gdc_vsync=True)`), model extended RAM with the A20 mask/wrap alias (`Machine(..., ext_mib=N)`), and deliver the periodic IRQ0 timer (`Machine(..., timer_irq=True)`; instruction-based virtual clock, see `spec/bios/harness-timer.md`); `tests/freedos-boot/run_freedos_boot_unicorn.py` uses these to boot a real FreeDOS(98) image (with `--ext-mib 15` the full distribution image installs its XMS driver).

  `pc98_gfx_hw.py` runs its IN/OUT and VRAM hooks in C (`pc98_gfx_c.c`, built as `libpc98_gfx_hw.so`) so graphics-heavy and BASIC runs do not pay a Python callback per port access or VRAM byte; the pure-Python model remains the reference and the fallback. The module builds the library on demand, or build it explicitly with `make -C unicorn-harness/bios`. Set `PC98_GFX_BACKEND=python` to force the Python model.

  ```sh
  make -C unicorn-harness/bios
  .venv/bin/python -m unittest unicorn-harness/bios/test_bios_harness.py \
      unicorn-harness/bios/test_pc98_gfx_hw.py
  ```
- `basic/` — BASIC CPU-level harness (`harness.py`), batch runner (`run_basic.py`), and packaged-ROM serial runners (`rom_serial_test.py`, `rom_test_suite.py`). The packaged-ROM regression suite runs its cases in parallel on the C machine from `diff/` by default (built on demand); `PC98_BASIC_MACHINE=python` forces the pure-Python model.
- `diff/` — Fast C+Unicorn genuine-ROM vs. clean-room BASIC differential runner (`run_unicorn_diff.py`, `unicorn_pc98_c.c`, `Makefile`).
