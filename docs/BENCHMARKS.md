# BASIC Execution Benchmarks

Deterministic x86 instruction counts measured by `bios/basic/tools/bench_basic.py` under Unicorn (`basic_harness.bin`). Lower is faster.

| Date | Version | Commit | `int_for` | `goto_loop` | `float_for` | `str_chr` | Total insns | vs prev |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-12-21 | 0.1.20 | `f385134` | 424,837 | 471,184 | 700,464 | 1,064,084 | 2,660,569 | baseline |
| 2026-12-21 | 0.1.20 | `8619bde` | 424,069 | 470,961 | 651,878 | 964,547 | 2,511,455 | -5.60% |
| 2026-12-21 | 0.1.20 | `cfd445c` | 423,873 | 470,943 | 653,060 | 906,310 | 2,454,186 | -2.28% |
| 2026-12-21 | 0.1.21 | `05577b5` | 423,873 | 470,943 | 653,060 | 906,310 | 2,454,186 | +0.00% |
