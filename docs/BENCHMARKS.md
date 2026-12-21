# BASIC Execution Benchmarks

Deterministic x86 instruction counts of pure `RUN` execution (from `RUN\n` echo to `Ok\n` completion, excluding boot and typing/tokenization), measured by `bios/basic/tools/bench_basic.py` under Unicorn (`basic_harness.bin`). Lower is faster.

| Date | Version | Commit | `int_for` | `goto_loop` | `float_for` | `str_chr` | Total insns | vs prev |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-12-17 | 0.1.10 | `v0.1.10` | 202,934 | 681,438 | 411,944 | 616,817 | 1,913,133 | baseline |
| 2026-12-19 | 0.1.15 | `v0.1.15` | 207,942 | 271,990 | 490,099 | 840,892 | 1,810,923 | -5.34% |
| 2026-12-20 | 0.1.18 | `v0.1.18` | 209,049 | 273,276 | 491,207 | 832,328 | 1,805,860 | -0.28% |
| 2026-12-20 | 0.1.19 | `v0.1.19` | 209,049 | 273,276 | 491,207 | 832,328 | 1,805,860 | +0.00% |
| 2026-12-21 | 0.1.20 | `v0.1.20` | 217,420 | 282,250 | 499,579 | 835,288 | 1,834,537 | +1.59% |
| 2026-12-21 | 0.1.21 | `4a546a7` | 216,816 | 268,610 | 448,623 | 679,068 | 1,613,117 | -12.07% |
