# Measured BASIC compatibility regressions

The contracts below are limited to the listed programs, measured on the
PC-9821 reference ROM with Unicorn on 2026-12-07. The BASIC listings under
`basic/tests/genuine_diff/corpus/` are the inputs. The paired output fixture
records the entire comparison transcript for each input. Output is compared
using the differential runner's COM1 capture and normalization rules.
These measurements do not establish general precision, typing, syntax, or
error rules outside the covered inputs. Such extensions remain UNVERIFIED.

| Corpus input | Measured behavior at the first divergence |
| --- | --- |
| math/mt05_pi | The iteration labelled PI 49 prints 3.12159. |
| math/mt09_poly | READ and the colon-separated assignments in the loop produce the polynomial rows, beginning with the row for .5. |
| math/mt10_digits | The binary conversion loop prints BIN:11111111 for the supplied input. |
| ops/ops_arith_lit | The expression labelled SS+2 prints 16777217 in fixed notation. |
| ops/ops_arith_mix | 14 / 3# prints 4.666666666666667. |
| ops/ops_arith_var | Division of the double variables in DD/V prints .6666666666666667. |
| ops/ops_convert | CDBL(16777216) + 1 prints 16777217 in CV D1. |
| ops/ops_funcs | COS(1) prints .540302. |
| structural/st01_for_next | The out-of-range FOR skips its body and continues at F07:DONE. |
| structural/st03_gosub | RETURN without an active GOSUB reports RETURN without GOSUB in 100. |
| structural/st04_if | The string comparison reaches the equality branch I05:EQ. |
| structural/st05_strings | Concatenation prints S01:HELLO WORLD and execution continues. |
| structural/st07_option_base | OPTION BASE 1 permits the tested one-based array accesses. |
| structural/st11_divzero_real | Negative real division by zero prints a negative saturated result, -1.70141E+38. |
| structural/st13_underflow | The literal 3E-39 in U02 prints as zero. |
| structural/st14_type_conv | CDBL1 prints 1.5 and the subsequent conversion rows execute. |
| structural/st15_deftype_swap | The tested DEF-type declarations and SWAP produce the recorded typed values. |
| structural/st16_logic_bits | The unparenthesized 2^3^2 expression prints 64. |
| structural/st17_on_err_fn | The program reaches FN1 and emits the recorded branch, error and resume sequence. |
| structural/st18_matrix_all_types | The typed multidimensional arrays and ERASE/re-DIM sequence produce the recorded rows. |

Exercise these contracts with `.venv/bin/python basic/tests/genuine_diff/test_recorded_serial.py`
after `make -C basic`. This compatibility target tracks the outstanding
differences separately from the standard BASIC regression suite.
