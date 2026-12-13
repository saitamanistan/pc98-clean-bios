2026-12-13 09:14 +09:00 #18 Local WSL develop. Original 15 MiB image MEM 15199 KiB + DIR passed. --probe-xms --timer-irq also passed (15296 KiB before shell, zero ticks). Minimal DIR passed. No publishing. See tests/freedos-boot/README.md.

2026-12-13 09:42 +09:00 #2 Local WSL, fix/basic-fft-ulp-2 from origin/develop 5208c59 after #30. #2 changes and gallery in working tree only. All 9 demos completed on both ROMs. CPU 423/423, packaged ROM 330/330 including C backend. Review provenance before publication.

2026-12-13T09:58+09:00 #2 Final independent LOG series built. CPU 423/423 and packaged ROM 330/330 passed. User authorized commit and push to the feature branch.

2026-12-13T10:56+09:00 #34 Local WSL, refactor/unicorn-harness-c-core from develop. Unified C core (unicorn-harness/core/pc98_core.c, pc98_gfx.c -> libunicorn_pc98.so) + standalone C CLI (pc98_cli.c -> unicorn-pc98) wired into bios_harness.py and pc98_gfx_hw.py. make test: 1m21.74s -> 36.71s (core 75.0s -> 25.1s); FreeDOS boot: 3.743s -> 0.743s (Python+C) / 0.169s (C CLI). All unit, XMS, tools, and matrix suites passed.

2026-12-13T11:14+09:00 #34 Phase 2 on refactor/unicorn-harness-c-core-phase2: wired basic/harness.py (C UC_HOOK_INTR + INT A8h GCIRCLE + OUT_LEN stop + ranged break_at), deduplicated diff/unicorn_pc98_c.c to share core/pc98_gfx.c (-296 lines), added C .fdi/.d88/raw FD loaders and wired run_freedos_boot_unicorn.py. make test: 33.91s ([basic] 32.2s, [core] 25.2s); rom_test_suite 330/330 passed.

2026-12-13T11:24+09:00 #34 Phase 3 on refactor/unicorn-harness-c-core-phase3: added reusable C BASIC context (pc98_basic_ctx_t) + gfx_reset() in core/, eliminating 423x Uc creation and repeated 1 MB font/ROM loads in harness.py. harness.py: 11.654s -> 3.136s (3.7x); make test: 27.85s ([basic] 26.3s, [core] 23.0s).

2026-12-13T11:31+09:00 #34 Phase 4 on perf/post-snapshot-reuse: added fork-safe pc98_snapshot_t (pc98_snapshot_capture/restore/free) in core/ and wired _fd_machine() in bios_harness.py to capture POST once before ProcessPoolExecutor forks. make test user CPU dropped 4m48.67s -> 2m40.83s (overall 5.7x less CPU vs 15m23.57s baseline; wall 30.15s).
