# Handover

Updated: 2026-12-07

## Purpose and current state

This repository builds clean-room PC-98 firmware, including BIOS and ROM BASIC. `spec/` is the behavioral source of truth; work proceeds SPEC, tests, implementation, verification. Read `AGENTS.md`, this file, `TASKS.md`, then `docs/HANDOFF.md`, `docs/MEMORY.md`, `docs/ISSUES.md`, and `docs/TODO.md` before changing code.

The active task is IDE BIOS support. POST probes primary-master ATA IDENTIFY, caches geometry in `0000:05F0..05F5h`, and publishes a project-defined presence bit. The IDE class service implements INITIALIZE, SENSE, extended SENSE, 512-byte sector READ/WRITE for classes 00h/80h and unit 0, and primary-master fixed-disk IPL boot (`1FC0:0000`, `0584h=80h`, `"IPL1"` signature check). FORMAT is not implemented.

Recent NP21W real-ROM (HLE-disabled) verification milestones:
- FDD (`src/bios/fd.c`): added DMAC ch.2 DMA transfer with TC wait (`11h` bit 2) and 64 KiB bounce buffer (`9E00:0000`), MFM `READ ID (4Ah)` with `0Ah` fallback, `0x5F`-paced `fdc_sense_int` polling, cylinder-boundary seek in `fd_walk`, and restricted `N > 3` validation to transfer/format commands.
- Display / Keyboard / RTC: `disp_mode_set` uses 24 kHz 400-line cell heights; `keyboard.c` enqueues non-ASCII scan codes (`36h–6Fh`, arrows/function keys) as `(AL=00h, AH=make)`; `INT 1Ch AH=00h` reads the uPD4990A RTC.
- `INT 1Bh` stack (`src/bios/int1b.c`): moved internal BIOS stack from `0030:FFFE` (phys `102FEh`, which overlapped DOS read buffers) to `0030:00FE` (PC-98 reserved BIOS stack area).
- MS-DOS 3.30D boots from FDD under NP21W real-ROM mode, displays the menu with correct date/time and arrow keys, and completes `DIR C: /P` on IDE#0 including free-space calculation and return to `A>`.

## Environment, authorization, and boundaries

The user authorized local implementation, builds, tests, and emulator verification. Windows launches Ubuntu WSL for gcc-ia16 builds; `ia16-elf-gcc` and `ia16-elf-objcopy` are installed at `/usr/bin` in WSL. The Windows-only `tools/dev.py doctor` does not see WSL tools. Keep reference ROMs and disk images out of distributable sources; do not modify the original `100mb.hdi`. No publication or production change is in scope.

## Verification record

The firmware builds successfully; BIOS code is 13,638 bytes. All 66 core cases matched their declared expectations, including eight IDE Unicorn cases covering POST, queries, LBA/CHS boundary reads, mock-sector writes, invalid requests, ATA ERR, and stuck-BSY handling. Geometry is 512-byte sectors, 1505 cylinders, 8 heads, and 17 sectors/track, sourced from the supplied HDI header and mirrored in mock IDENTIFY data.

NP21W MCP checks used isolated profiles and cloned media. The new `bios.rom` matched the project build and was present in memory at E8000h, but NP21W rewrote the reset vector to FD80:0000 and INT 1Bh to FD80:A800; the IDE class table pointed to D800h. That profile ran NP21W HLE paths, not the project POST/class entry. `DISK_EQUIP` confirmed only that NP21W sees the mounted drive. The original `100mb.hdi` remained unchanged (SHA-256 `897f6e4dadee3d046380476df9532c116c9a43d75062e35823c634de381e3eeb`).

QEMU-pc98 11.0.93 under TCG executed the project reset vector and IDE INT 1Bh handler against a temporary raw copy of the supplied HDI payload. The checked-in `probe-ide.S` was compiled with WSL gcc-ia16 and the `MB-IDE-READ` assertions passed: POST registered IDE, AH=84h returned valid geometry, and AH=06h read LBA 0; the attached synthetic image hash was unchanged. QEMU's 203/16/63 geometry is backend-specific, unlike the HDI header's 1505/8/17. The 66-case core layer also matched all declared expectations. The original HDI and DISK-B image remain unchanged.

The user reports that the cleanbios NP21W setup previously showed the IDE disk and completed HDD FORMAT. A live MCP read now shows DOS 3.30D at `A>`, a directory with 101,044,224 bytes free, and boot-state word 0080h at 0584h. The latest `bios.rom` in that folder exactly matches `build/banks/BIOS.ROM` (SHA-256 `7c9fe08f14ba0692325296ccf9506f8a3366c135ef0b06d55183337a49398751`); its first 32 bytes also match memory at F800:0000. However, the reset vector is FD80:0000, INT 1Bh is 0060:7B56, and IDE class entries point to D800h. NP21W HLE routes are active, so the DOS boot and FORMAT success are real emulator observations but do not establish execution by our IDE handler. No further disk writes were issued.

## Next steps

1. Build and run `MB-IDE-READ` with gcc-ia16 enabled, so the checked-in probe is tested end-to-end.
2. Diagnose DOS startup on the QEMU TCG setup, then reach FORMAT's target list using cloned media and stop before formatting.
3. Measure FORMAT's INT 1Bh calls, extend the class contract, and add the required tested commands.
4. Continue remaining expected-red and deferred BIOS work in `spec/bios/INDEX.md`.
5. (BASIC, 2026-12-07) Use `tools/unicorn_diff/run_unicorn_diff.py --genuine-dir <local_rom_dir>` (COM1 serial output comparison, ~22s for 33 cases) to verify and resolve the 20 genuine-diff mismatches tracked in `TASKS.md` P3 and `basic/tests/cases/` (`deferred = true`).

## BASIC cold-start repair (2026-12-07)

The BASIC cold-start path had omitted the measured `Disk version` identifier
and, when no resident/tokenized program was available, the `How many files`
prompt and work-area count publication. `spec/basic/repl.md` now records the
branch behavior; `basic/tests/cases/boot-repl.toml` asserts count 3 at
`0060:0504h`. `basic/src/entry.c` emits the identifier and reads/stores the
count on the no-program path. Under WSL with the shared `.venv` and installed
gcc-ia16, `make -C basic test` completed successfully: helper unit tests 13/13,
BASIC CPU harness 242 cases with 0 failures and 32 skips, libgcc differential
11,072 inputs with 83 documented spec differences and no unexplained mismatch,
and packaged ROM suite 187 cases with 0 failures and 32 skips. No remaining
test failure from this repair is known.
