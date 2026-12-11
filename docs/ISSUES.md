# Known Issues

Updated: 2026-12-07

## Open Issues

### FFT Graphics Demos Stop on Clean-Room ROM
- **Reproduction:** Run `FFT001.BAS` through `FFT009.BAS` locally using `basic/tools/run_basic.py --screenshot-view graphics`.
- **Symptom:** All nine original listings emit `?SN` and terminate before drawing the FFT charts.
- **Analysis:** A minimal probe reproduced the syntax error at `CONSOLE ,,,1`. An `FFT001` copy omitting that clause printed `REAL SIGNAL` before hitting another syntax error; the failing statement after that point is unverified.

### DOS Boot Completion and `FORMAT` Enumeration Remain Open
- **Impact:** IDE POST and sector `READ` execute under the project ROM, but DOS has not yet reached a verified command prompt and `FORMAT` target enumeration is unverified.
- **Evidence:** QEMU-pc98 TCG executed project reset/POST and `INT 1Bh AH=06h` against a temporary raw payload copy of the supplied HDI; sector 0 matched and the payload hash remained unchanged. QEMU reported backend-specific geometry (`203/16/63`) rather than the HDI header geometry. NP21W still routes reset and `INT 1Bh` through HLE.
- **Attempted:** A DOS-clone boot displayed its banner and an unreadable startup line without reaching a prompt. The checked-in `MB-IDE-READ` case is registered, but its GAS probe could not be rebuilt on the Windows host (`ia16-elf-gcc` unavailable; WSL returned `E_ACCESSDENIED`), though an equivalent temporary probe passed earlier. No `FORMAT` or original-image writes were attempted.
- **Next:** Restore `gcc-ia16` access, run `MB-IDE-READ`, diagnose DOS boot to a prompt, and measure `FORMAT` calls/target listing on cloned media (stopping before formatting).

---

## Resolved Issues

### Compound `CVD` Expressions
- **Symptom:** Running `A$=MKD$(16777217#)` followed by `PRINT CVD(A$)+1;2*CVD(A$);CVD(A$)-CVD(A$)` produced `1.67772E+07`, `3.35544E+07`, and `16777217` on the clean-room ROM, instead of the genuine ROM's `16777218`, `33554434`, and `0`.
- **Resolution:** Updated the double parser to use the string-aware decoder for these operands, with paired regression tests covering parentheses and operator precedence.

### `st17_on_err_fn` Error Handling
- **Symptom:** Comparison previously diverged at `ERR: 11  140`.
- **Resolution:** Focused local genuine-ROM comparison now matches the entire `st17` program, including `ERR: 11  140` and the statement reached by `RESUME NEXT`.

### BASIC Cold-Start Display and Files Prompt
- **Impact:** The BASIC cold-start regression suite failed because the entry path omitted the measured version identifier and no-program files prompt.
- **Cause:** `basic_cold_continue` branched directly into the banner/REPL without emitting `Disk version` or invoking the prompt/count helpers.
- **Resolution:** `basic/src/entry.c` now emits the identifier and prompts for/stores the file count only on the no-resident/no-tokenized-program path. Updated the spec and `boot-repl.toml` first; `make -C basic test` passes with 0 failures (32 skips per suite at the time of fix).
- **Remaining limit:** The default file count used when pressing bare Return remains `UNVERIFIED`.
