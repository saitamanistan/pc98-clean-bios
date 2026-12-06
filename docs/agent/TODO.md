# Agent TODO

Updated: 2026-12-06

## P1 ? IDE primary-master recognition and DOS service

- [x] Specify IDENTIFY POST detection and add paired present/absent Unicorn cases.
- [x] Implement the probe and presence-bit publication.
- [x] Implement shared IDE class dispatch, INITIALIZE/SENSE/extended SENSE, and 512-byte PIO sector READ/WRITE.
- [x] Build firmware; eight IDE cases pass against synthetic ATA sectors.
- [x] Read supplied HDI sector 0 through project INT 1Bh READ in a read-only Unicorn probe; exact bytes matched.
- [x] Inspect NP21W vectors; project ROM bytes load, but reset/INT 1Bh route through HLE.
- [x] Verify project POST and IDE READ under qemu-pc98 TCG with a temporary raw payload clone; LBA 0 matched and no writes occurred.
- [ ] Rebuild/run committed `MB-IDE-READ` probe (gcc-ia16 unavailable natively; WSL returned `E_ACCESSDENIED`; equivalent temporary probe passed earlier).
- [ ] Diagnose DOS startup to a verified prompt.
- [ ] Measure FORMAT BIOS calls and specify/test/implement the required IDE INT 1Bh commands.
- [ ] Verify FORMAT target listing without formatting, using cloned media.

## Done when

The specification, tests, implementation, ROM image, and evidence agree. Emulator disk-presence bits alone are not proof that the project BIOS issued IDE I/O; skipped tests are not passes.
