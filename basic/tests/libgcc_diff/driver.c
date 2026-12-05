/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * libgcc differential-test driver.
 *
 * Calls every driven libgcc helper twice with identical inputs:
 * once through the original symbol and once through a renamed copy
 * of the same libgcc archive (symbols prefixed repl_).  Results are
 * compared bit-exactly and recorded in diff_results for the host
 * runner (run_libgcc_diff.py) to read back verbatim.
 *
 * The foundation milestone links the renamed copy from the SAME
 * libgcc archive, so the expected result is total self-consistency
 * (zero mismatches).  A future replacement implementation only has
 * to provide the repl_ symbols with the same prototypes.
 *
 * Helper index order here must match NAMES in run_libgcc_diff.py.
 */

typedef long i32;
typedef unsigned long u32;
typedef long long i64;
typedef unsigned long long u64;

union f32 { float f; u32 u; };

/* ---- original libgcc entry points (regparmcall multilib) ---- */
i32 __divsi3(i32, i32);
i32 __modsi3(i32, i32);
u32 __udivsi3(u32, u32);
u32 __umodsi3(u32, u32);
i32 __ashlsi3(i32, int);
u32 __lshrsi3(u32, int);
i64 __muldi3(i64, i64);
u64 __lshrdi3(u64, int);
int __clzsi2(u32);
float __addsf3(float, float);
float __subsf3(float, float);
float __mulsf3(float, float);
float __divsf3(float, float);
int __eqsf2(float, float);
int __nesf2(float, float);
int __ltsf2(float, float);
int __lesf2(float, float);
int __gtsf2(float, float);
int __gesf2(float, float);
i32 __fixsfsi(float);
u32 __fixunssfsi(float);
float __floatsisf(i32);
float __floatunsisf(u32);

/* ---- renamed copies (same archive, repl_ prefix) ---- */
i32 repl___divsi3(i32, i32);
i32 repl___modsi3(i32, i32);
u32 repl___udivsi3(u32, u32);
u32 repl___umodsi3(u32, u32);
i32 repl___ashlsi3(i32, int);
u32 repl___lshrsi3(u32, int);
i64 repl___muldi3(i64, i64);
u64 repl___lshrdi3(u64, int);
int repl___clzsi2(u32);
float repl___addsf3(float, float);
float repl___subsf3(float, float);
float repl___mulsf3(float, float);
float repl___divsf3(float, float);
int repl___eqsf2(float, float);
int repl___nesf2(float, float);
int repl___ltsf2(float, float);
int repl___lesf2(float, float);
int repl___gtsf2(float, float);
int repl___gesf2(float, float);
i32 repl___fixsfsi(float);
u32 repl___fixunssfsi(float);
float repl___floatsisf(i32);
float repl___floatunsisf(u32);

#define NH 23
#define MAXREC 512

struct diff_rec {
    unsigned short helper;
    unsigned short kase;
    u32 a_lo, a_hi, b_lo, b_hi;
    u32 o_lo, o_hi, r_lo, r_hi;
};

struct diff_results {
    u32 magic;              /* set to 0x600D600D when the run completes */
    u32 total_cases;
    u32 total_mismatch;
    unsigned short rec_count;
    unsigned short reserved;
    struct diff_rec recs[MAXREC];
    u32 helper_cases[NH];
    u32 helper_mismatch[NH];
};

struct diff_results diff_results;

static void record(int helper, unsigned kase,
                   u32 a_lo, u32 a_hi, u32 b_lo, u32 b_hi,
                   u32 o_lo, u32 o_hi, u32 r_lo, u32 r_hi, int mismatch)
{
    diff_results.helper_cases[helper]++;
    diff_results.total_cases++;
    if (mismatch) {
        diff_results.helper_mismatch[helper]++;
        diff_results.total_mismatch++;
        if (diff_results.rec_count < MAXREC) {
            struct diff_rec *rec = &diff_results.recs[diff_results.rec_count++];
            rec->helper = (unsigned short)helper;
            rec->kase = (unsigned short)kase;
            rec->a_lo = a_lo; rec->a_hi = a_hi;
            rec->b_lo = b_lo; rec->b_hi = b_hi;
            rec->o_lo = o_lo; rec->o_hi = o_hi;
            rec->r_lo = r_lo; rec->r_hi = r_hi;
        }
    }
}

/* Deterministic input generation: fixed value tables plus an LCG
 * whose seed is part of the test record (see libgcc-inventory.md). */
#define LCG_SEED 0x12345678UL
static u32 lcg_state;
static u32 lcg_next(void)
{
    lcg_state = lcg_state * 1103515245UL + 12345UL;
    return lcg_state;
}

static const u32 v32[] = {
    0UL, 1UL, 0xFFFFFFFFUL /* -1 */, 2UL, 0xFFFFFFFEUL /* -2 */,
    3UL, 10UL, 0xFFFFFFF6UL /* -10 */,
    32767UL, 0xFFFF8000UL /* -32768 */, 32768UL, 0xFFFF7FFFUL /* -32769 */,
    65535UL, 65536UL, 0xFFFF0000UL /* -65536 */,
    2147483647UL, 0x80000000UL /* INT32_MIN */,
    0x40000000UL, 0x55555555UL, 0xAAAAAAAAUL,
    1000000UL, 0xFFF0BDC0UL /* -1000000 */
};
#define NV32 (sizeof(v32) / sizeof(v32[0]))

static const u32 v64[][2] = {   /* {lo, hi} */
    {0UL, 0UL}, {1UL, 0UL}, {0xFFFFFFFFUL, 0xFFFFFFFFUL},
    {0xFFFFFFFFUL, 0UL}, {0UL, 1UL},
    {0xFFFFFFFFUL, 0x7FFFFFFFUL}, {0UL, 0x80000000UL},
    {0x89ABCDEFUL, 0x01234567UL}, {0x55555555UL, 0x55555555UL},
    {1000000UL, 0UL}
};
#define NV64 (sizeof(v64) / sizeof(v64[0]))

static const int shift_counts[] = {
     0,  1,  2,  3,  4,  5,  6,  7,
     8,  9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23,
    24, 25, 26, 27, 28, 29, 30, 31,
    32, 33, 63
};
#define NSC (sizeof(shift_counts) / sizeof(shift_counts[0]))

/* IEEE-754 single bit patterns: zeros, ones, range edges, smallest
 * denormals, infinities, NaNs, and half-ulp rounding ties. */
static const u32 vf[] = {
    0x00000000UL, 0x80000000UL,             /* +-0 */
    0x3F800000UL, 0xBF800000UL,             /* +-1 */
    0x40000000UL, 0x3F000000UL,             /* 2, 0.5 */
    0x7F7FFFFFUL, 0xFF7FFFFFUL,             /* +-max finite */
    0x00800000UL, 0x80800000UL,             /* +-min normal */
    0x00000001UL, 0x80000001UL,             /* +-min denormal */
    0x007FFFFFUL,                           /* max denormal */
    0x7F800000UL, 0xFF800000UL,             /* +-Inf */
    0x7FC00000UL, 0xFFC00000UL,             /* +-quiet NaN */
    0x7F800001UL,                           /* signalling NaN pattern */
    0x3DCCCCCDUL,                           /* 0.1 */
    0x42F6E979UL,                           /* 123.456 */
    0x3F800001UL,                           /* 1 + 2^-23 */
    0x33800000UL,                           /* 2^-24: half ulp of 1.0 */
    0x34000000UL                            /* 2^-23: one ulp of 1.0 */
};
#define NVF (sizeof(vf) / sizeof(vf[0]))

static float fbits(u32 u) { union f32 v; v.u = u; return v.f; }
static u32 fbits_of(float f) { union f32 v; v.f = f; return v.u; }

enum {
    H_DIVSI3, H_MODSI3, H_UDIVSI3, H_UMODSI3,
    H_ASHLSI3, H_LSHRSI3, H_MULDI3, H_LSHRDI3, H_CLZSI2,
    H_ADDSF3, H_SUBSF3, H_MULSF3, H_DIVSF3,
    H_EQSF2, H_NESF2, H_LTSF2, H_LESF2, H_GTSF2, H_GESF2,
    H_FIXSFSI, H_FIXUNSSFSI, H_FLOATSISF, H_FLOATUNSISF
};

static void test_i32_bin(int helper, i32 (*o)(i32, i32), i32 (*r)(i32, i32),
                         int skip_zero_divisor)
{
    unsigned kase = 0;
    unsigned i, j, k;
    for (i = 0; i < NV32; i++) {
        for (j = 0; j < NV32; j++) {
            i32 a = (i32)v32[i], b = (i32)v32[j];
            i32 x, y;
            if (skip_zero_divisor && b == 0) continue;
            x = o(a, b); y = r(a, b);
            record(helper, kase++, (u32)a, 0, (u32)b, 0,
                   (u32)x, 0, (u32)y, 0, x != y);
        }
    }
    lcg_state = LCG_SEED ^ (u32)helper;
    for (k = 0; k < 200; k++) {
        i32 a = (i32)lcg_next(), b = (i32)lcg_next();
        i32 x, y;
        if (skip_zero_divisor && b == 0) b = 1;
        x = o(a, b); y = r(a, b);
        record(helper, kase++, (u32)a, 0, (u32)b, 0,
               (u32)x, 0, (u32)y, 0, x != y);
    }
}

static void test_u32_bin(int helper, u32 (*o)(u32, u32), u32 (*r)(u32, u32),
                         int skip_zero_divisor)
{
    unsigned kase = 0;
    unsigned i, j, k;
    for (i = 0; i < NV32; i++) {
        for (j = 0; j < NV32; j++) {
            u32 a = v32[i], b = v32[j];
            u32 x, y;
            if (skip_zero_divisor && b == 0) continue;
            x = o(a, b); y = r(a, b);
            record(helper, kase++, a, 0, b, 0, x, 0, y, 0, x != y);
        }
    }
    lcg_state = LCG_SEED ^ (u32)helper;
    for (k = 0; k < 200; k++) {
        u32 a = lcg_next(), b = lcg_next();
        u32 x, y;
        if (skip_zero_divisor && b == 0) b = 1;
        x = o(a, b); y = r(a, b);
        record(helper, kase++, a, 0, b, 0, x, 0, y, 0, x != y);
    }
}

static void test_shift32(void)
{
    unsigned kase = 0;
    unsigned i, j;
    for (i = 0; i < NV32; i++) {
        for (j = 0; j < NSC; j++) {
            int c = shift_counts[j];
            i32 x = __ashlsi3((i32)v32[i], c);
            i32 y = repl___ashlsi3((i32)v32[i], c);
            record(H_ASHLSI3, kase, v32[i], 0, (u32)c, 0,
                   (u32)x, 0, (u32)y, 0, x != y);
            {
                u32 p = __lshrsi3(v32[i], c);
                u32 q = repl___lshrsi3(v32[i], c);
                record(H_LSHRSI3, kase, v32[i], 0, (u32)c, 0,
                       p, 0, q, 0, p != q);
            }
            kase++;
        }
    }
}

static void test_muldi3(void)
{
    unsigned kase = 0;
    unsigned i, j, k;
    for (i = 0; i < NV64; i++) {
        for (j = 0; j < NV64; j++) {
            u64 a = ((u64)v64[i][1] << 32) | v64[i][0];
            u64 b = ((u64)v64[j][1] << 32) | v64[j][0];
            u64 x = (u64)__muldi3((i64)a, (i64)b);
            u64 y = (u64)repl___muldi3((i64)a, (i64)b);
            record(H_MULDI3, kase++, v64[i][0], v64[i][1], v64[j][0], v64[j][1],
                   (u32)x, (u32)(x >> 32), (u32)y, (u32)(y >> 32), x != y);
        }
    }
    lcg_state = LCG_SEED ^ (u32)H_MULDI3;
    for (k = 0; k < 200; k++) {
        u64 a = ((u64)lcg_next() << 32) | lcg_next();
        u64 b = ((u64)lcg_next() << 32) | lcg_next();
        u64 x = (u64)__muldi3((i64)a, (i64)b);
        u64 y = (u64)repl___muldi3((i64)a, (i64)b);
        record(H_MULDI3, kase++, (u32)a, (u32)(a >> 32), (u32)b, (u32)(b >> 32),
               (u32)x, (u32)(x >> 32), (u32)y, (u32)(y >> 32), x != y);
    }
}

static void test_lshrdi3(void)
{
    unsigned kase = 0;
    unsigned i, j;
    for (i = 0; i < NV64; i++) {
        for (j = 0; j < NSC; j++) {
            int c = shift_counts[j];
            u64 a = ((u64)v64[i][1] << 32) | v64[i][0];
            u64 x = __lshrdi3(a, c);
            u64 y = repl___lshrdi3(a, c);
            record(H_LSHRDI3, kase++, v64[i][0], v64[i][1], (u32)c, 0,
                   (u32)x, (u32)(x >> 32), (u32)y, (u32)(y >> 32), x != y);
        }
    }
}

static void test_clzsi2(void)
{
    unsigned kase = 0;
    unsigned i, k;
    for (i = 0; i < NV32; i++) {
        int x = __clzsi2(v32[i]);
        int y = repl___clzsi2(v32[i]);
        record(H_CLZSI2, kase++, v32[i], 0, 0, 0,
               (u32)x, 0, (u32)y, 0, x != y);
    }
    for (k = 0; k < 32; k++) {
        u32 a = 1UL << k;
        int x = __clzsi2(a);
        int y = repl___clzsi2(a);
        record(H_CLZSI2, kase++, a, 0, 0, 0, (u32)x, 0, (u32)y, 0, x != y);
    }
}

static void test_f32_bin(int helper, float (*o)(float, float),
                         float (*r)(float, float))
{
    unsigned kase = 0;
    unsigned i, j, k;
    for (i = 0; i < NVF; i++) {
        for (j = 0; j < NVF; j++) {
            u32 x = fbits_of(o(fbits(vf[i]), fbits(vf[j])));
            u32 y = fbits_of(r(fbits(vf[i]), fbits(vf[j])));
            record(helper, kase++, vf[i], 0, vf[j], 0, x, 0, y, 0, x != y);
        }
    }
    lcg_state = LCG_SEED ^ ((u32)helper << 8);
    for (k = 0; k < 200; k++) {
        u32 a = lcg_next(), b = lcg_next();
        u32 x = fbits_of(o(fbits(a), fbits(b)));
        u32 y = fbits_of(r(fbits(a), fbits(b)));
        record(helper, kase++, a, 0, b, 0, x, 0, y, 0, x != y);
    }
}

static void test_f32_cmp(int helper, int (*o)(float, float),
                         int (*r)(float, float))
{
    unsigned kase = 0;
    unsigned i, j;
    for (i = 0; i < NVF; i++) {
        for (j = 0; j < NVF; j++) {
            int x = o(fbits(vf[i]), fbits(vf[j]));
            int y = r(fbits(vf[i]), fbits(vf[j]));
            record(helper, kase++, vf[i], 0, vf[j], 0,
                   (u32)x, 0, (u32)y, 0, x != y);
        }
    }
}

static void test_conversions(void)
{
    unsigned kase = 0;
    unsigned i;
    for (i = 0; i < NVF; i++) {
        i32 x = __fixsfsi(fbits(vf[i]));
        i32 y = repl___fixsfsi(fbits(vf[i]));
        record(H_FIXSFSI, kase, vf[i], 0, 0, 0, (u32)x, 0, (u32)y, 0, x != y);
        {
            u32 p = __fixunssfsi(fbits(vf[i]));
            u32 q = repl___fixunssfsi(fbits(vf[i]));
            record(H_FIXUNSSFSI, kase, vf[i], 0, 0, 0, p, 0, q, 0, p != q);
        }
        kase++;
    }
    kase = 0;
    for (i = 0; i < NV32; i++) {
        u32 x = fbits_of(__floatsisf((i32)v32[i]));
        u32 y = fbits_of(repl___floatsisf((i32)v32[i]));
        record(H_FLOATSISF, kase, v32[i], 0, 0, 0, x, 0, y, 0, x != y);
        {
            u32 p = fbits_of(__floatunsisf(v32[i]));
            u32 q = fbits_of(repl___floatunsisf(v32[i]));
            record(H_FLOATUNSISF, kase, v32[i], 0, 0, 0, p, 0, q, 0, p != q);
        }
        kase++;
    }
}

void diff_main(void)
{
    diff_results.magic = 0;
    test_i32_bin(H_DIVSI3, __divsi3, repl___divsi3, 1);
    test_i32_bin(H_MODSI3, __modsi3, repl___modsi3, 1);
    test_u32_bin(H_UDIVSI3, __udivsi3, repl___udivsi3, 1);
    test_u32_bin(H_UMODSI3, __umodsi3, repl___umodsi3, 1);
    test_shift32();
    test_muldi3();
    test_lshrdi3();
    test_clzsi2();
    test_f32_bin(H_ADDSF3, __addsf3, repl___addsf3);
    test_f32_bin(H_SUBSF3, __subsf3, repl___subsf3);
    test_f32_bin(H_MULSF3, __mulsf3, repl___mulsf3);
    test_f32_bin(H_DIVSF3, __divsf3, repl___divsf3);
    test_f32_cmp(H_EQSF2, __eqsf2, repl___eqsf2);
    test_f32_cmp(H_NESF2, __nesf2, repl___nesf2);
    test_f32_cmp(H_LTSF2, __ltsf2, repl___ltsf2);
    test_f32_cmp(H_LESF2, __lesf2, repl___lesf2);
    test_f32_cmp(H_GTSF2, __gtsf2, repl___gtsf2);
    test_f32_cmp(H_GESF2, __gesf2, repl___gesf2);
    test_conversions();
    diff_results.magic = 0x600D600DUL;
}
