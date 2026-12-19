# Unicorn Harnesses

All Unicorn-based emulators, CPU-level harnesses, and differential runners for PC-98 BIOS and ROM BASIC live here:

- `core/` — Unified C+Unicorn PC-98 machine core (`pc98_core.c`, `pc98_gfx.c`, built as `libunicorn_pc98.so`) and standalone C CLI launcher (`pc98_cli.c` -> `unicorn-pc98`). Both `bios_harness.py` and `pc98_gfx_hw.py` delegate emulation hooks, memory/A20/extended RAM, PIT/PIC/IRQ0, DMAC, FDC, CMT, GDC/GRCG, and IVT dispatch to `libunicorn_pc98.so` (built on demand, or `make -C unicorn-harness/core`).

  ```sh
  make -C unicorn-harness/core
  unicorn-harness/core/unicorn-pc98 --banks dist/banks --fd tests/freedos-boot/freedos98-min.img --gdc-vsync --wait-text "FreeCom" --dump-tvram
  ```
- `bios/` — Bare CPU+ROM BIOS harness (`bios_harness.py`) and PC-98 graphics hardware model (`pc98_gfx_hw.py`), backed by `core/libunicorn_pc98.so` by default (`PC98_BIOS_BACKEND=python` / `PC98_GFX_BACKEND=python` force the pure-Python reference models), with unit tests in `test_bios_harness.py` and `test_pc98_gfx_hw.py`. The harness can also load raw FD images (`load_raw_fd`), model GDC VSYNC (`Machine(..., gdc_vsync=True)`), model extended RAM with the A20 mask/wrap alias (`Machine(..., ext_mib=N)`), and deliver the periodic IRQ0 timer (`Machine(..., timer_irq=True)`; instruction-based virtual clock, see `spec/bios/harness-timer.md`); `tests/freedos-boot/run_freedos_boot_unicorn.py` uses these to boot a real FreeDOS(98) image (with `--ext-mib 15` the full distribution image installs its XMS driver).

  ```sh
  make -C unicorn-harness/core
  .venv/bin/python -m unittest unicorn-harness/bios/test_bios_harness.py \
      unicorn-harness/bios/test_pc98_gfx_hw.py
  ```
- `basic/` — BASIC CPU-level harness (`harness.py`), batch runner (`run_basic.py`), and packaged-ROM serial runners (`rom_serial_test.py`, `rom_test_suite.py`). The packaged-ROM regression suite runs its cases in parallel on the C machine from `diff/` by default (built on demand); `PC98_BASIC_MACHINE=python` forces the pure-Python model.
- `diff/` — Fast C+Unicorn genuine-ROM vs. clean-room BASIC differential runner (`run_unicorn_diff.py`, `unicorn_pc98_c.c`, `Makefile`).
- `gui/` — Qt back-console (`gui/back_console.py`, entry point `pc98-gui`): live screen, debugger, FM/OPNA panel and a local MCP server, all backed by the C core.

  ```sh
  uv run pc98-gui
  ```

  A Windows executable is built by the `windows-gui` GitHub Actions workflow: the core is compiled as a DLL with MinGW (`core/Makefile.mingw`) and the GUI is packaged with PyInstaller (`gui/pc98-gui.spec`). The same two steps run locally in an MSYS2 MINGW64 shell, and the makefile also cross-builds from Linux with `CROSS=x86_64-w64-mingw32-`.
