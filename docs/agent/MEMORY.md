2026-12-13 09:14 +09:00 #18 Inject INT 09h on the guest stack. Do not use invoke scratch memory for live DOS. Direct XMS test is optional via --probe-xms.

2026-12-13 09:42 +09:00 #2 Use MBF32 rational LOG, eight guard bits in opposite-sign alignment and ignore exponent gaps above 24. SCREEN 3 uses 40 words per row. Compare GVRAM separately from TVRAM. See spec/basic/numeric-accuracy.md.

2026-12-13T09:58+09:00 #2 Use the independently selected series centers documented in the numeric SPEC. The earlier rational prototype was replaced.

2026-12-13T10:56+09:00 #34 unicorn-harness/core/libunicorn_pc98.so is the single C backend for bios_harness.py and pc98_gfx_hw.py; bank 7 must not overwrite 0xF8000 at init when window==4; range-bound UC_HOOK_CODE (0xE8000 / 0xF8000) avoids per-instruction Python callbacks.
