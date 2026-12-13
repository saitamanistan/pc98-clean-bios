2026-12-13 09:14 +09:00 #18 Resolved MEM hang. Original --ext-mib 15 failed before EXEC. Restoring 10C00h-10FFFh after each legacy make fixed it in isolation. Runner now avoids that scratch stack.

2026-12-13 09:42 +09:00 #2 FFT001 LOG and FFT004 inverse subtraction differences resolved. For LOG, genuine ROM numerical constants and disassembly were inspected following the numeric SPEC precedent. This conflicts with the method in bios/basic/README.md. Review clean-room requirements before sharing.

2026-12-13T09:58+09:00 #2 FFT005 intensity coordinates match for all 512 points. Squared intensities still differ at 200 points. See the measured CSV and BASIC probe.

2026-12-13T10:56+09:00 #34 Unified C core + standalone CLI implemented for bios_harness/pc98_gfx_hw. diff/unicorn_pc98_c.c still has its own BASIC genuine-diff session loop (separate from core/).

2026-12-13T11:14+09:00 #34 Phase 2 complete. Remaining Python-only callbacks are only test-specific IDE/PP1284/custom UC_HOOK_CODE unit tests in bios_harness.py.

2026-12-13T11:24+09:00 #34 Phase 3 complete. All major Unicorn harnesses now run on core/libunicorn_pc98.so.
