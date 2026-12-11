# Technical Memory & Conventions

Updated: 2026-12-07

## Specification & Workflow
- `spec/` is the behavioral source of truth. Always follow the order: **SPEC → tests → implementation → verification**.
- Separate CPU-visible ROM placement, emulator ROM packaging, and physical board mapping when reasoning about memory layouts.

## BASIC Bank 7 Cold-Code Gates
The BASIC bank calls into cold code placed in BIOS bank 7 (`F800:4000`+; mapped at physical `FC000h` in the CPU harness). Keep linker assertions and CPU harness mappings consistent with the packaged image:

| Gate | Purpose | Calling Convention / Notes |
| --- | --- | --- |
| `F800:4000` | Numeric `PRINT USING` formatter | Receives a near request in `AX`; returns rendered bytes to the normal print path. |
| `F800:4004`, `F800:4008` | MBF double encode / decode | Receive near requests in `AX`. |
| `F800:400C` | Single-precision runtime print formatter | Receives its request on the BASIC stack; stub uses `SS` as `DS` for the cold call and restores `DS` on return. |
| `F800:4014` | Error-handler statement scanner | Uses `SS` as `DS` and restores the caller's `DS`. |
| `F800:401C` | Error-text lookup | Uses `CS` as `DS` for its read-only table, returns a ROM offset, and restores the caller's `DS`. |

## Emulator & Hardware Behavior
- **NP21W HLE overrides:** NP21W may load external `bios.rom` at `E8000h` while rewriting the reset vector to `FD80:0000` and `INT 1Bh` to `FD80:A800`. Always inspect interrupt vectors and the class table before claiming project-ROM runtime behavior.
- **D8000h HLE stub:** `D8000h` can contain an emulator HLE stub even with automatic IDE BIOS flags disabled; its signature does not prove the project handler ran.

## IDE BIOS & Disk Media
- IDE POST, `INITIALIZE`/`SENSE`/extended `SENSE`, and 512-byte LBA/CHS PIO sector `READ`/`WRITE` pass eight Unicorn cases over synthetic sectors.
- QEMU-pc98 TCG executed project POST and `INT 1Bh READ` against a temporary raw payload clone of the supplied HDI; sector 0 matched and the clone hash stayed unchanged. QEMU geometry `203/16/63` is backend-specific, not the HDI header geometry.
- Always use cloned disk images for runtime checks; preserve source images and never execute `FORMAT` during target enumeration verification.
- DOS prompt reachability, `FORMAT` enumeration, fixed-disk IPL, and genuine hardware behavior remain open.

## BASIC Cold Start
- `basic_cold_continue` emits the measured `Disk version` identifier; only the no-resident/no-tokenized-program path asks `How many files(0-15)?` and stores the entered count at `0060:0504h`.
- Verified by paired startup cases and `make -C basic test` under WSL. The default value on a bare Return remains `UNVERIFIED`.

## Build & Python Environment
- The Python 3.12.3 `.venv` and `gcc-ia16` toolchain run inside WSL.
- Avoid running `uv sync` against the Linux `.venv` from Windows (a Windows-side sync previously wiped `.venv` contents on 2026-12-07). Use the WSL invocation from `AGENTS.md` for builds and tests.
