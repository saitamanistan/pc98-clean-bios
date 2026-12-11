# TODO

Updated: 2026-12-07

## P0 — POST Protected-Mode Extended Memory Check
- [ ] Specify and test A20 enable plus a protected-mode extended memory probe above 1 MiB during POST, publishing `0000:0401h` / `0000:0594h` and displaying `MEMORY 640KB + xxxxKB OK`.
- [ ] Implement in POST (`src/bios/post.c` + small `.S` helper) and verify in NP21W real-ROM mode.

## P1 — IDE Primary-Master Recognition and DOS Service
- [x] Specify `IDENTIFY` POST detection and add paired present/absent Unicorn cases.
- [x] Implement the probe and presence-bit publication.
- [x] Implement shared IDE class dispatch, `INITIALIZE`/`SENSE`/extended `SENSE`, and 512-byte PIO sector `READ`/`WRITE`.
- [x] Build firmware; eight IDE Unicorn cases pass against synthetic ATA sectors.
- [x] Read supplied HDI sector 0 through project `INT 1Bh READ` in a read-only Unicorn probe; exact bytes matched.
- [x] Inspect NP21W vectors; project ROM bytes load, but reset/`INT 1Bh` route through HLE.
- [x] Verify project POST and IDE `READ` under QEMU-pc98 TCG with a temporary raw payload clone; LBA 0 matched and no writes occurred.
- [ ] Rebuild and run the checked-in `MB-IDE-READ` probe (previously blocked when `gcc-ia16` was unavailable natively on Windows and WSL returned `E_ACCESSDENIED`; an equivalent temporary probe passed earlier).
- [ ] Diagnose DOS startup to a verified prompt.
- [ ] Measure `FORMAT` BIOS calls and specify, test, and implement the required IDE `INT 1Bh` commands.
- [ ] Verify `FORMAT` target listing without formatting, using cloned media.

## P3 — BASIC Compatibility Checkpoint (2026-12-07)
- [x] Move `PRINT USING` numeric rendering into BIOS bank 7 and restore `DEF`-type and scalar `SWAP` from the stashed work.
- [x] Verify the measured `CLEAR` reset, declaration syntax, double `SWAP` precision, and numeric `SWAP` type mismatch.
- [x] Make numeric `CDBL` expressions retain double precision in the measured large-integer addition case.
- [x] Implement stored `DEF FN` for single-precision numeric parameters and verify `st17`'s function and computed-branch output.
- [x] Fix `mt05_pi` single-precision display rounding and verify the entire transcript.
- [x] Preserve `CVD` double results in measured compound arithmetic, including `CVD` on the right of an operator and parenthesized expressions.
- [x] Implement and test `ON ERROR GOTO`, `ERROR`, `ERR`/`ERL`, and `RESUME` with measured same-line continuation and handler failures.
- [ ] Close the remaining transcript differences in double arithmetic, conversions, variable names, arrays, and error handling/user functions. Consult the current live transcript report before choosing the next fixture.

## Verification Updates (2026-12-07)
- [x] Restore the WSL Python environment and fix BASIC cold-start identifier/files-prompt behavior against the spec and regression cases; `make -C basic test` passes with 0 CPU/ROM case failures (32 skips per suite at that checkpoint).

## Definition of Done
The specification, tests, implementation, ROM image, and verification evidence must agree. Emulator disk-presence bits alone do not prove the project BIOS issued IDE I/O, and skipped tests are not passes.
