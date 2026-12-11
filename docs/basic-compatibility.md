# BASIC Compatibility Matrix

Latest compatibility comparison of clean-room ROM BASIC against the genuine PC-9821 BASIC ROM on `HEAD` (`a6d3556` + working tree updates: `run_basic.py` fallback, bare-Return default `2`, `DATA` exponents, bare `RANDOMIZE` prompt, `CLEAR` size args, `WIDTH` / 40-col `POS(0)`, and subnormal single-literal cutoff).

- **Genuine-ROM live comparison (`tools/unicorn_diff/run_unicorn_diff.py`):** **44 / 44 match**, 0 mismatch, 0 runner errors (26.09s).
- **Recorded serial transcripts (`basic/tests/genuine_diff/test_recorded_serial.py`):** **20 / 20 match** (OK).
- **CPU harness (`basic/tools/harness.py`):** **382 / 382 pass**, 0 failed (including **18 / 18** `[Boot Repl]`).
- **Out of scope (`DRAW`, `AKCNV$`):** Both are DISK BASIC features; in ROM BASIC, the genuine ROM reports `Feature not available in <line>` in all modes ([../spec/basic/statements/draw.md](../spec/basic/statements/draw.md)).

See [../basic/STATUS.md](../basic/STATUS.md) for the build and feature matrix, [../spec/basic/unicorn-regressions.md](../spec/basic/unicorn-regressions.md) for regression contracts, and [HANDOFF.md](HANDOFF.md) for broader handoff notes.

---

## Summary Matrix

| Category | Total | Match / Pass | Mismatch / Fail | Error | Basis |
| --- | ---: | ---: | ---: | ---: | --- |
| `math/` | 11 | **11** | 0 | 0 | Live genuine-ROM diff (current) |
| `ops/` | 9 | **9** | 0 | 0 | Live genuine-ROM diff (current) |
| `structural/` | 18 | **18** | 0 | 0 | Live genuine-ROM diff (current) |
| `edge/` | 6 | **6** | 0 | 0 | Live genuine-ROM diff (current) |
| `REPL` (`[Boot Repl]`) | 18 | **18** | 0 | 0 | CPU harness (`boot-repl.toml`, current) |
| **Genuine-Diff Total** | **44** | **44** | **0** | **0** | **44 / 44 match (26.09s)** |

---

## Corpus Compatibility Matrix (44 Programs)

| Category | Case | Status | Clean (s) | Genuine (s) | Notes |
| --- | --- | --- | ---: | ---: | --- |
| `math` | `mt01_primes` | **Match** | 0.12 | 0.48 | — |
| `math` | `mt02_gcd` | **Match** | 0.12 | 0.49 | — |
| `math` | `mt03_factorial` | **Match** | 0.15 | 0.52 | — |
| `math` | `mt04_fib` | **Match** | 0.14 | 0.52 | — |
| `math` | `mt05_pi` | **Match** | 0.18 | 0.47 | — |
| `math` | `mt06_e` | **Match** | 0.13 | 0.48 | — |
| `math` | `mt07_sqrt` | **Match** | 0.12 | 0.47 | — |
| `math` | `mt08_trapezoid` | **Match** | 0.11 | 0.47 | — |
| `math` | `mt09_poly` | **Match** | 0.12 | 0.48 | — |
| `math` | `mt10_digits` | **Match** | 0.13 | 0.47 | — |
| `math` | `mt11_sort` | **Match** | 0.12 | 0.49 | — |
| `ops` | `ops_arith_lit` | **Match** | 0.11 | 0.47 | — |
| `ops` | `ops_arith_mix` | **Match** | 0.12 | 0.47 | — |
| `ops` | `ops_arith_var` | **Match** | 0.12 | 0.48 | — |
| `ops` | `ops_compare1` | **Match** | 0.10 | 0.47 | — |
| `ops` | `ops_compare2` | **Match** | 0.11 | 0.51 | — |
| `ops` | `ops_compare3` | **Match** | 0.10 | 0.47 | — |
| `ops` | `ops_convert` | **Match** | 0.11 | 0.48 | — |
| `ops` | `ops_funcs` | **Match** | 0.12 | 0.47 | — |
| `ops` | `ops_intops` | **Match** | 0.11 | 0.47 | — |
| `structural` | `st01_for_next` | **Match** | 0.10 | 0.47 | — |
| `structural` | `st02_while` | **Match** | 0.10 | 0.47 | — |
| `structural` | `st03_gosub` | **Match** | 0.11 | 0.47 | — |
| `structural` | `st04_if` | **Match** | 0.11 | 0.47 | — |
| `structural` | `st05_strings` | **Match** | 0.11 | 0.48 | — |
| `structural` | `st06_arrays` | **Match** | 0.10 | 0.47 | — |
| `structural` | `st07_option_base` | **Match** | 0.11 | 0.48 | — |
| `structural` | `st08_print_fmt` | **Match** | 0.10 | 0.49 | — |
| `structural` | `st09_data_read` | **Match** | 0.11 | 0.47 | — |
| `structural` | `st10_conv` | **Match** | 0.10 | 0.48 | — |
| `structural` | `st11_divzero_real` | **Match** | 0.12 | 0.48 | — |
| `structural` | `st12_overflow_real` | **Match** | 0.10 | 0.47 | — |
| `structural` | `st13_underflow` | **Match** | 0.10 | 0.47 | — |
| `structural` | `st14_type_conv` | **Match** | 0.11 | 0.47 | — |
| `structural` | `st15_deftype_swap` | **Match** | 0.11 | 0.48 | — |
| `structural` | `st16_logic_bits` | **Match** | 0.12 | 0.48 | — |
| `structural` | `st17_on_err_fn` | **Match** | 0.10 | 0.48 | — |
| `structural` | `st18_matrix_all_types` | **Match** | 0.11 | 0.48 | — |
| `edge` | `ed01_var_names_arrays` | **Match** | 0.11 | 0.47 | — |
| `edge` | `ed02_for_while_flow` | **Match** | 0.10 | 0.49 | — |
| `edge` | `ed03_if_colon_data` | **Match** | 0.10 | 0.48 | — |
| `edge` | `ed04_string_funcs` | **Match** | 0.11 | 0.47 | — |
| `edge` | `ed05_int_div_logic` | **Match** | 0.11 | 0.47 | — |
| `edge` | `ed06_print_using_math` | **Match** | 0.11 | 0.48 | — |

---

## Non-Corpus Scope & Open Items

| Area / Item | Status | Details |
| --- | --- | --- |
| `FFT001.BAS`–`FFT009.BAS` | Open (`?SN`) | Stops at `CONSOLE ,,,1` (omitting that clause prints `REAL SIGNAL` before a later unverified `?SN`) |
| `DRAW` | Out of scope | DISK BASIC feature; genuine ROM BASIC returns `Feature not available` in all modes (removed from clean-room ROM) |
| `AKCNV$` | Out of scope | DISK BASIC feature; genuine ROM BASIC returns `Feature not available in 10` |

---

## TODO

| Priority | Item | Area / Target | Status / Next Step |
| --- | --- | --- | --- |
| **P2** | Fix `test_run_basic.py` / `rom_test_suite.py` | `basic/tests/test_run_basic.py`, `basic/tools/rom_test_suite.py` | Update 3 `test_run_basic.py` tests that still read removed `basic_gfx_ext.bin` (8/11 pass); debug `f800:7ff0` ITF boot fault in `rom_test_suite.py` |
| **P2** | Support `CONSOLE ,,,1` for FFT demos | `FFT001.BAS`–`FFT009.BAS` | Measure `CONSOLE ,,,1` on genuine ROM, update spec/tests, and check subsequent statements in `FFT001` |

---

## Verification Commands

```sh
# Run inside WSL with .venv/bin/python and ia16-elf-gcc
make -C basic test
.venv/bin/python basic/tests/genuine_diff/test_recorded_serial.py
.venv/bin/python tools/unicorn_diff/run_unicorn_diff.py --genuine-dir basic/tests/genuine-roms
```
