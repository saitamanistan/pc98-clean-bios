# Agent Handoff

Updated: 2026-12-06

## Purpose and state

Clean-room PC-98 firmware. IDE POST primary-master IDENTIFY and INT 1Bh services are implemented: INITIALIZE, SENSE, extended SENSE, and 512-byte LBA/CHS PIO sector READ/WRITE for classes 00h/80h and unit 0. FORMAT and fixed-disk IPL are not implemented.

## Environment and authorization

Local repository work, builds, tests, and emulator verification are authorized. The Windows host currently has no native `ia16-elf-gcc`; WSL invocation returned `E_ACCESSDENIED`. QEMU-pc98 TCG was run from a verified temporary package. NP21W MCP checks use isolated profiles and cloned media. Do not add credentials, machine-specific paths, reference ROM bytes, or test disk images to distributable sources.

## Evidence

`spec/bios/spec-1b-ide.md` defines the current slice. `src/bios/ide.c` probes IDENTIFY with bounded waits, registers IDE classes after detection, returns geometry, and transfers sectors through ATA PIO. Eight IDE Unicorn cases now cover LBA/CHS boundary reads, mock-sector writes, invalid requests, ATA ERR, and stuck-BSY handling. The full core run matched all 66 declared expectations; the ATA ERR and stuck-BSY case also passed alone.

Read-only NP21W checks showed that project BIOS bytes were loaded at E8000h, but reset pointed to FD80:0000, INT 1Bh to FD80:A800, and the IDE class table to D800h; NP21W ran its HLE paths. QEMU-pc98 TCG did execute the project reset and IDE handler against a temporary raw copy of the supplied HDI payload: POST published the disk, AH=84h returned 512-byte sectors and QEMU geometry 203/16/63, and AH=06h returned sector 0 byte-for-byte. The temporary payload hash was unchanged. The committed `MB-IDE-READ` runner exists, but its GAS probe was not rebuilt in this Windows turn because the compiler is unavailable and WSL failed; an equivalent temporary probe passed earlier. The original HDI was untouched. DOS did not reach a verified prompt, and FORMAT target listing remains unverified; no formatting or HDI write was run.

## Next actions

1. Re-run `MB-IDE-READ` with a working gcc-ia16 toolchain, then fix any mismatch in the checked-in probe path.
2. Diagnose DOS startup under QEMU TCG and reach a DOS prompt.
3. Measure FORMAT's INT 1Bh calls and target-list requirements with cloned media; stop before any formatting command.
