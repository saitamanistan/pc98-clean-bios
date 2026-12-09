# Tasks

Updated: 2026-12-09

Priorities follow dependencies. Recheck the SPEC and case ledger before taking an item.

## P0 ? POST protected-mode extended memory check

- [x] Specify A20 gate enable, temporary protected-mode (or unreal-mode) extended memory probe above 1 MiB, work-area publication (`0000:0401h` / `0000:0594h`), and POST display (`MEMORY 640KB + xxxxKB OK`).
- [x] Add paired unit tests for extended memory sizing and POST work-area publication.
- [ ] Implement protected-mode extended memory scan in POST and verify under NP21W real-ROM mode and core tests. Implementation and core tests landed 2026-12-09 (branch bios/post-ext-memory; DOS MEM under the fork verified the same day); the NP21W real-ROM-mode verification is still open, blocked on the known NP21-layout item.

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

2026-12-07 checkpoint: the latest live run reports 37 matches, 7 mismatches
and 0 runner errors out of 44. st14 (conversions) and st15 (DEF-type and
scalar SWAP) now match. See `docs/agent/HANDOFF.md` for current evidence.

- [ ] Add executable fixtures for inventory entries without fixtures after checking ROM applicability.
- [ ] Break broad numeric, graphics, function-boundary, and state gaps into testable requirements.
- [x] Remove the out-of-ROM-scope `DRAW` interpreter and its
    `BASIC_ENABLE_DRAW` build flag (the reference ROM reports
    `Feature not available` for `DRAW` in every mode - measured
    2026-12-07; see `spec/basic/statements/draw.md`).
- [ ] Resolve Unicorn genuine-diff findings (`tools/unicorn_diff/run_unicorn_diff.py`, 2026-12-07; 38 corpus cases: 18 match, 20 mismatch):
  - Implement string `+` concatenation (`expr_string_concat_plus`), string comparisons in `IF` (`if_string_comparison`), `OPTION BASE 1` (`option_base_one_basic`), and `FOR` zero-trip skip (`for_zero_trip_skips_body` / update `for_initial_outside_limit`).
  - Implement/fix double-precision mixed/variable arithmetic & 16-digit formatting (`runtime_double_division_precision`, `runtime_cdbl_large_int_ops`, `runtime_literal_large_operand_ops`), underflow literal flush (`runtime_underflow_literal_flush`), and `COS(1)` accuracy (`func_cos_one_precision`).
  - [x] Preserve the dividend sign in real division by zero and evaluate chained `^` left to right. Both complete recorded transcripts now match.
  - Investigate and fix `mt09_poly` (`data_read_poly_colon_chain`), `st03_gosub` full error message (`return_without_gosub_message`), `st14_type_conv` (`CSNG`/`CDBL`/`CINT`/`MKI$`/`CVI`/`MKS$`/`CVS`/`MKD$`/`CVD`/`HEX$`/`OCT$`), `st15_deftype_swap` (`DEFINT`/`DEFDBL`/`DEFSTR`/`SWAP`), `st17_on_err_fn` (`DEF FN`/`ON...GOTO`/`ON ERROR GOTO`/`ERR`/`ERL`/`RESUME NEXT`), and `st18_matrix_all_types` (multi-type 2D/3D arrays + `ERASE`).

## P4 ? Specify remaining firmware

- [x] Specify ITF behavior from measured boot and hand-off contracts. (`spec/itf/spec-itf.md`, 2026-12-09; first implementation `src/itf/` on branch `itf/initial`: memory check + verbose screen, publication, probe latch, TAB boot menu, even/odd checksum, hand-over via the 04F8h trampoline.)
- [ ] Define SASI, SCSI, PCI, and other option-ROM scopes before implementation.
- [ ] Specify Sound BIOS interfaces and verification.
- [ ] Complete font generation and glyph-coverage validation.

## Completion criteria

Keep each SPEC, paired tests, implementation state, verification evidence, and `coverage.md` consistent. Skips and inferred behavior are not passes.
