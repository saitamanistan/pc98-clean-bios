# Tasks

Updated: 2026-12-06

Priorities follow dependencies. Recheck the SPEC and case ledger before taking an item.

## P0 ? POST protected-mode extended memory check (next session)

- [ ] Specify A20 gate enable, temporary protected-mode (or unreal-mode) extended memory probe above 1 MiB, work-area publication (`0000:0401h` / `0000:0594h`), and POST display (`MEMORY 640KB + xxxxKB OK`).
- [ ] Add paired unit tests for extended memory sizing and POST work-area publication.
- [ ] Implement protected-mode extended memory scan in POST and verify under NP21W real-ROM mode and core tests.

## P1 ? IDE BIOS

- [x] Specify bounded primary-master IDENTIFY probing and the project presence bit.
- [x] Implement POST detection and IDE class 00h/80h registration for unit 0.
- [x] Implement INITIALIZE, SENSE, extended SENSE, and 512-byte LBA/CHS sector READ/WRITE.
- [x] Build firmware; eight IDE Unicorn cases cover synthetic ATA sectors, CHS boundary traversal, and I/O failures.
- [x] Read sector 0 from the supplied HDI through the project INT 1Bh handler in a read-only Unicorn probe; bytes matched exactly.
- [x] Execute project POST and INT 1Bh AH=06h under qemu-pc98 TCG against a raw payload clone of the supplied HDI; sector 0 matched and image hash was unchanged. QEMU's 203/16/63 geometry is backend-specific.
- [ ] Build and run the checked-in `MB-IDE-READ` probe end-to-end; current Windows host lacks native `ia16-elf-gcc`, and WSL returned `E_ACCESSDENIED`. An equivalent temporary probe already passed.
- [ ] Run DOS through to a prompt under the project ROM. A prior boot showed the DOS banner but did not establish a prompt.
- [ ] Measure FORMAT BIOS calls; specify, test, and implement the commands required for DOS enumeration.
- [ ] Verify FORMAT target listing using cloned media; stop before formatting or writing.

## P2 ? Close BIOS gaps

- [ ] Implement expected-red contracts in `spec/bios/INDEX.md`, one SPEC/test unit at a time.
- [ ] Resolve deferred floppy and font tests by supplying the required test layer or device model.
- [ ] Measure open reference contracts before asserting behavior; retain UNVERIFIED labels until then.
- [ ] Add tests for settled graphics functions and model-generation deltas.

## P3 ? Expand BASIC coverage

- [ ] Add executable fixtures for inventory entries without fixtures after checking ROM applicability.
- [ ] Break broad numeric, graphics, function-boundary, and state gaps into testable requirements.
- [ ] Keep DRAW's build/test deferral aligned with its feature flag and case registry.

## P4 ? Specify remaining firmware

- [ ] Specify ITF behavior from measured boot and hand-off contracts.
- [ ] Define SASI, SCSI, PCI, and other option-ROM scopes before implementation.
- [ ] Specify Sound BIOS interfaces and verification.
- [ ] Complete font generation and glyph-coverage validation.

## Completion criteria

Keep each SPEC, paired tests, implementation state, verification evidence, and `coverage.md` consistent. Skips and inferred behavior are not passes.
