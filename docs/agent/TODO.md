# Agent TODO

Updated: 2026-12-07

## Next session (P0) ? POST protected-mode extended memory check

- [ ] Specify and test A20 enable + protected-mode extended memory probe above 1 MiB during POST, publishing `0000:0401h` / `0000:0594h` and displaying `MEMORY 640KB + xxxxKB OK`.
- [ ] Implement in POST (`src/bios/post.c` + small `.S` helper) and verify on NP21W real-ROM mode.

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

## 2026-12-07 verification update

- [x] Restore the WSL Python environment and fix BASIC cold-start identifier/files-prompt behavior against SPEC and regression cases; `make -C basic test` passes with 0 CPU/ROM case failures (32 skips per suite).

## P3 — BASIC compatibility checkpoint (2026-12-07)

- [x] Move PRINT USING numeric rendering into BIOS bank 7 and restore DEF-type and scalar SWAP from the stashed work.
- [x] Verify the measured CLEAR reset, declaration syntax, double SWAP precision and numeric SWAP type mismatch.
- [x] Make numeric CDBL expressions retain double precision in the measured large-integer addition case.
- [x] Implement stored DEF FN for single-precision numeric parameters and verify st17's function and computed-branch output.
- [x] Fix the mt05_pi single-precision display rounding and verify the entire transcript.
- [x] Preserve CVD double results in measured compound arithmetic, including a CVD on the right of an operator and parenthesized expressions.
- [ ] Implement and test ON ERROR GOTO, ERROR, ERR/ERL and RESUME with the measured same-line continuation and handler failures. Allow for the 452-byte remaining BASIC window by placing suitable helpers in bank 7.
- [ ] Close the remaining transcript differences in double arithmetic, conversions, variable names, arrays, and error handling/user functions. Use the current live transcript report before choosing the next fixture.
