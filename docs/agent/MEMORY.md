# Agent Memory

Updated: 2026-12-07

- `spec/` is the behavioral source of truth. Change order: SPEC, tests, implementation, verification.
- BASIC's numeric PRINT USING formatter lives at F800:4000 in BIOS bank 7. The gate receives a near request in AX and returns rendered bytes to the normal print path. The harness maps the same cold code at physical FC000h.
- The MBF double conversion gates at F800:4004 and F800:4008 also receive near requests in AX. Keep the linker assertions and the CPU harness mapping consistent with the packaged image.
- The single-precision runtime print formatter gate at F800:400C receives its request on the BASIC stack, so its stub uses SS as DS for the cold call and restores DS on return.
- The error-handler statement scanner at F800:4014 also uses SS as DS. The error-text lookup at F800:401C uses CS as DS for its read-only table and returns a ROM offset. Both gates restore the caller's DS.
- Separate CPU-visible ROM placement, emulator ROM packaging, and physical board mapping.
- NP21W may load external `bios.rom` at E8000h while rewriting reset to FD80:0000 and INT 1Bh to FD80:A800. Inspect vectors and class table before claiming project-ROM runtime behavior.
- D8000h can contain an emulator HLE stub even with automatic IDE BIOS flags disabled; its signature does not prove the project handler ran.
- IDE POST, INITIALIZE/SENSE/extended SENSE, and 512-byte LBA/CHS PIO sector READ/WRITE are implemented and pass eight Unicorn cases over synthetic sectors. qemu-pc98 TCG executed project POST and INT 1Bh READ against a temporary raw payload clone of the supplied HDI; sector 0 matched and the clone hash stayed unchanged. QEMU geometry 203/16/63 is backend-specific, not the HDI header geometry. The checked-in runtime case is registered but could not be rebuilt in the latest Windows turn (no native IA16 compiler; WSL denied); an equivalent temporary probe passed earlier. DOS prompt/FORMAT enumeration, fixed-disk IPL, and genuine behavior remain open.
- Use cloned disk images for runtime checks; preserve source images and never execute FORMAT during enumeration verification.
- BASIC cold start: emit the measured `Disk version` identifier in `basic_cold_continue`; only the no-resident/no-tokenized-program path asks `How many files(0-15)?` and stores the entered count at `0060:0504h`. Verified by the paired startup cases and `make -C basic test` under WSL. Blank-return default value remains unverified.
- This checkout's Python 3.12.3 environment and `gcc-ia16` toolchain run inside WSL; on 2026-12-07 a Windows-side uv sync removed the shared `.venv` contents, then WSL `uv sync` restored them. Use the AGENTS.md WSL invocation for build/tests; avoid syncing the Linux `.venv` from Windows.
