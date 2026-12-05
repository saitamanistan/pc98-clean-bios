# libgcc inventory and differential-test record

Baseline: measured on committed `main` at commit `7d91074`
(2026-12-05) from the shipped builds of that tree. Method: archive
members taken from the link maps (`basic.map`, `basic_harness.map`,
`basic_gfx_ext.map`, `src/bios/bios.map`); symbol sizes from
`ia16-elf-nm -S` on the linked ELFs (where the symbol table carries
no size, the size is the distance to the next symbol); caller
modules from the undefined references of a non-LTO rebuild of the
project objects, plus the archive cross-references in the maps.

Toolchain: gcc-ia16 6.3.0. The BASIC builds link the
**regparmcall** multilib of libgcc (the build uses `-mregparmcall`);
the BIOS build links the default (stack-argument) multilib. The ABI
column gives the C prototype, which fixes the contract for any
replacement: a replacement compiled with the same prototype and the
same multilib convention matches by construction. 32-bit results
return in DX:AX; 16-bit results in AX.

## Correctness standard

The standard for any future replacement is the behaviour of the
genuine N88-BASIC(86) as recorded in
[`../../spec/basic/numeric-runtime.md`](../../spec/basic/numeric-runtime.md),
**not** bit-identity with libgcc. libgcc is present only as the
current implementation's arithmetic core; where a replacement and
libgcc disagree, the replacement follows the specification and the
disagreement is recorded here. (Example already measured: integer
conversion rounding in the genuine ROM rounds halves away from
zero, which is not the IEEE/libgcc convention.) The differential
runner under `libgcc_diff/` compares bit-exactly; at the foundation
milestone both sides are libgcc itself, so it proves the harness by
self-consistency before any replacement exists.

## BASIC main bank (`basic.elf`) — 31 symbols, 3,519 bytes

The harness build (`basic_harness.elf`) links the identical set
with identical sizes.

| Symbol | Bytes | ABI (prototype) | Called from |
|---|---:|---|---|
| `__divsi3` | 11 | `long (long, long)` | core |
| `__modsi3` | 16 | `long (long, long)` | core |
| `__udivsi3` | 11 | `unsigned long (unsigned long, unsigned long)` | core |
| `__umodsi3` | 16 | `unsigned long (unsigned long, unsigned long)` | core |
| `__ia16_ldivmods` | 11 | compiler-internal combined div/mod body | `__divsi3`/`__modsi3` |
| `__ia16_ldivmodu` | 13 | compiler-internal combined div/mod body | `__udivsi3`/`__umodsi3` |
| `__ashlsi3` | 12 | `long (long, int)` | libgcc (`__floatunsisf`) |
| `__lshrsi3` | 12 | `unsigned long (unsigned long, int)` | libgcc (`__fixsfsi`) |
| `__muldi3` | 275 | `long long (long long, long long)` | libgcc (soft-float) |
| `__lshrdi3` | 160 | `unsigned long long (unsigned long long, int)` | libgcc (soft-float) |
| `__clzsi2` | 52 | `int (unsigned long)` | libgcc (`__floatunsisf`) |
| `__clz_tab` | 256 | data table for `__clzsi2` | libgcc (`__clzsi2`) |
| `__addsf3` | 59 | `float (float, float)` | core |
| `__subsf3` | 63 | `float (float, float)` | core |
| `__mulsf3` | 347 | `float (float, float)` | core |
| `__divsf3` | 276 | `float (float, float)` | core |
| `_fpadd_parts` | 568 | soft-float internal (local symbol) | libgcc (`__addsf3` family) |
| `__pack_f` | 337 | soft-float internal | libgcc (soft-float) |
| `__unpack_f` | 220 | soft-float internal | libgcc (soft-float) |
| `__fpcmp_parts_f` | 206 | soft-float internal | libgcc (`__eqsf2` family) |
| `__thenan_sf` | 8 | data: canonical NaN | libgcc (soft-float) |
| `__eqsf2` | 70 | `int (float, float)` | core |
| `__nesf2` | 3 | `int (float, float)` | core |
| `__ltsf2` | 3 | `int (float, float)` | core |
| `__lesf2` | 3 | `int (float, float)` | core |
| `__gtsf2` | 3 | `int (float, float)` | core |
| `__gesf2` | 70 | `int (float, float)` | core |
| `__fixsfsi` | 108 | `long (float)` | core |
| `__fixunssfsi` | 74 | `unsigned long (float)` | core |
| `__floatsisf` | 135 | `float (long)` | core |
| `__floatunsisf` | 121 | `float (unsigned long)` | core |

## Extension bank (`basic_gfx_ext.elf`) — 17 symbols, 2,193 bytes

Project caller: `gfx_ext` references `__eqsf2`, `__fixsfsi`,
`__floatunsisf`, `__ltsf2`, `__mulsf3`; the rest are pulled in by
libgcc-internal references, as in the main bank.

| Symbol | Bytes |
|---|---:|
| `__mulsf3` | 347 |
| `__pack_f` | 337 |
| `__muldi3` | 275 |
| `__clz_tab` | 256 |
| `__unpack_f` | 220 |
| `__fpcmp_parts_f` | 206 |
| `__lshrdi3` | 160 |
| `__floatunsisf` | 121 |
| `__fixsfsi` | 108 |
| `__eqsf2` | 70 |
| `__clzsi2` | 52 |
| `__ashlsi3` | 12 |
| `__lshrsi3` | 12 |
| `__thenan_sf` | 8 |
| `__lesf2` | 3 |
| `__ltsf2` | 3 |
| `__nesf2` | 3 |

## BIOS image (`src/bios/bios.elf`) — 4 symbols, 66 bytes

| Symbol | Bytes | ABI (prototype) | Called from |
|---|---:|---|---|
| `__divsi3` | 21 | `long (long, long)` | lio |
| `__udivsi3` | 21 | `unsigned long (unsigned long, unsigned long)` | graphics, lio |
| `__ia16_ldivmods` | 11 | compiler-internal combined div/mod body | `__divsi3` |
| `__ia16_ldivmodu` | 13 | compiler-internal combined div/mod body | `__udivsi3` |

## Differential coverage

Runner: `tests/libgcc_diff/run_libgcc_diff.py` (also wired into
`make -C basic test` and available as `make -C basic libgcc-diff`).
It links the driver twice against the same libgcc — original
symbols and a renamed copy (`repl_` prefix, verified to land at
distinct addresses) — runs both under the Unicorn CPU harness with
identical inputs, and compares results bit-exactly. Mismatches are
printed verbatim; there is no minimisation.

Input sets are deterministic: fixed boundary tables in
`tests/libgcc_diff/driver.c` (integer edges 0, ±1, ±2, ±10,
32767/−32768/32768/−32769, 65535/65536, INT32 edges, bit patterns;
shift counts 0/1/15/16/31/32/33/63; float patterns covering ±0,
±1, max/min normal, denormals, ±Inf, quiet and signalling NaN
patterns, and half-ulp ties such as 1.0 with 2^−24) plus
LCG-generated values with recorded seed `0x12345678`. Division and
modulo helpers are not driven with a zero divisor: division by zero
is a language-level behaviour specified in the numeric-runtime
sheet, not a helper contract. `__clzsi2` is driven over the full
table including 0 (both sides are the same code; the genuine
contract leaves the result for 0 to the implementation).

Foundation result at the baseline commit: **23 helpers driven,
9,614 cases, 0 mismatches** (self-consistency proven).

### NOT-YET-COVERED

| Symbol(s) | Reason |
|---|---|
| `__ia16_ldivmods`, `__ia16_ldivmodu` | Compiler-internal combined div/mod bodies with a non-standard register contract; no standalone prototype to drive. They are exercised transitively through `__divsi3`/`__modsi3`/`__udivsi3`/`__umodsi3`, which are covered. |
| `_fpadd_parts`, `__pack_f`, `__unpack_f`, `__fpcmp_parts_f` | Soft-float implementation internals (operand structs passed by hidden convention), not public helper entry points. Exercised transitively through the covered `__addsf3`/`__subsf3`/`__mulsf3`/`__divsf3` and comparison helpers. `_fpadd_parts` is a local symbol in the archive, so it cannot even be renamed for a separate copy. |
| `__thenan_sf`, `__clz_tab` | Data objects, not callable helpers; their content reaches results only through the covered helpers that read them. The renamed archive carries its own renamed copies, so the replacement side reads its own data. |


### Recorded spec differences (single-precision arithmetic)

The in-house single-precision helpers (src/rsf_arith.c) follow the
genuine BASIC specification (spec/basic/numeric-runtime.md) in the
two places where it differs from libgcc, and the differential
runner classifies mismatches accordingly: it reports them as
recorded spec differences and fails only on unexplained ones.

| Difference | libgcc | Replacement (spec) |
|---|---|---|
| Exact-half rounding in `__addsf3`/`__subsf3`/`__mulsf3`/`__divsf3` | round to even | round away from zero (MEASURED genuine MBF rule) |
| Result below 2^-128 | IEEE denormal | flush to zero (MBF has no denormals; MEASURED flush) |

Everything else in the float family matches libgcc bit-exactly on
the driven sets, including the comparison helpers' parts-compare
return code and its NaN convention, the conversion helpers'
truncation and out-of-range results, and NaN propagation in the
arithmetic helpers (operand pattern with the quiet bit set; the
subtract path takes the negated operand's pattern, multiply takes
the product sign).  At the Phase 2 landing the runner reports
9,614 cases, 83 mismatches, all 83 classified as the recorded
differences above (14 ties-away, 69 underflow-flush), 0
unexplained.
