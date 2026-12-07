# Agent Issues

Updated: 2026-12-07

## Compound CVD expressions — measured cases resolved

- Reproduce with `A$=MKD$(16777217#)` and
  `PRINT CVD(A$)+1;2*CVD(A$);CVD(A$)-CVD(A$)`. The reference emits
  16777218, 33554434 and 0. CLEAN-ROM emitted 1.67772E+07, 3.35544E+07
  and 16777217 in the local comparison.
- The double parser now uses the string-aware decoder for these operands.
  The paired regression also covers parentheses and operator precedence.

## st17 error handling remains open

- Compare with `tools/unicorn_diff/run_unicorn_diff.py --filter st17` and
  the locally supplied ROM path. With numeric DEF FN implemented, CLEAN-ROM
  reaches the end of the computed-branch output, then misses the trapped
  error output and resumed statement. The first missing line is
  `ERR: 11  140`.
- The genuine ROM probes confirm handler entry, same-line RESUME NEXT and
  line-target RESUME, and error termination from inside the handler.

## FFT graphics demos stop on CLEAN-ROM

- Run any local `FFT001.BAS` through `FFT009.BAS` with `basic/tools/run_basic.py` and `--screenshot-view graphics`.
- All nine original listings emitted `?SN`. The harness saved the GVRAM at termination, before the requested FFT charts were drawn.
- A minimal probe reproduced the error at `CONSOLE ,,,1`. An FFT001 copy with that clause omitted printed `REAL SIGNAL` and then hit another syntax error. The failing statement after that point is unverified.

## BASIC cold-start display and files prompt — resolved

- **Impact:** The BASIC cold-start regression suite failed because the entry
  path omitted the measured version identifier and no-program files prompt.
- **Cause:** `basic_cold_continue` initialized the machine and branched directly
  into the banner/REPL without emitting `Disk version` or invoking the existing
  prompt/count helpers.
- **Fix and evidence:** `basic/src/entry.c` now emits the identifier and asks
  for/stores the file count only in the no-resident/no-tokenized-program path.
  The SPEC and paired cold-start case were updated first. `make -C basic test`
  now exits 0; CPU and packaged ROM suites each have zero failures (32 skips
  each).
- **Remaining limit:** The default count used on bare Return remains unverified.

## DOS boot completion and FORMAT enumeration remain open

- **Impact:** IDE POST and sector READ execute under the project ROM, but DOS has not been observed reaching a prompt and FORMAT target enumeration is unknown.
- **Evidence:** qemu-pc98 TCG executed project reset/POST and INT 1Bh AH=06h against a temporary raw payload copy of the supplied HDI; sector 0 matched and its hash did not change. QEMU geometry was 203/16/63, distinct from the HDI header geometry. NP21W still routes reset and INT 1Bh through HLE.
- **Attempt and result:** A DOS-clone boot showed its banner and an unreadable startup line but no verified prompt. The checked-in MB-IDE-READ case is registered, but its GAS probe could not be rebuilt on this Windows host (`ia16-elf-gcc` unavailable; WSL `E_ACCESSDENIED`). An equivalent temporary probe was previously run successfully. No FORMAT or original-image write was attempted.
- **Next:** Restore gcc-ia16 access, run the checked-in case; diagnose DOS boot to a prompt, then measure FORMAT calls and list targets with cloned media, stopping before formatting.
