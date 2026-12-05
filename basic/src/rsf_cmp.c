/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rsf_cmp.c -- in-house single-precision comparison helpers.
 *
 * Part of the runtime that replaces the libgcc float helpers (see
 * tests/libgcc-inventory.md).  Compiler plumbing: the helpers
 * return the parts-compare code of the libgcc build they replace
 * (-1 if a < b, 0 if a == b, +1 if a > b), which is what the
 * compiler's emitted tests consume.  NaN handling, verified
 * against the libgcc build: the eq/ne/lt/le family reports any
 * NaN operand as +1 and the gt/ge family as -1, so the compiler's
 * fixed tests give IEEE unordered semantics (every comparison
 * false except !=).
 * Comparisons are exact value comparisons (spec/basic/
 * numeric-runtime.md): +0 == -0, and no epsilon anywhere.
 */
#include <stdint.h>

static int rsf_isnan(uint32_t u)
{
    return (u & 0x7FFFFFFFUL) > 0x7F800000UL;
}

static __attribute__((noinline)) int rsf_cmp_code(uint32_t ua, uint32_t ub, int gt_family)
{
    uint32_t ma, mb;
    int sa, sb, mag;
    if (rsf_isnan(ua) || rsf_isnan(ub))
        return gt_family ? -1 : 1;
    ma = ua & 0x7FFFFFFFUL;
    mb = ub & 0x7FFFFFFFUL;
    if (ma == 0 && mb == 0) return 0;
    sa = (int)(ua >> 31);
    sb = (int)(ub >> 31);
    if (sa != sb) return sa ? -1 : 1;
    if (ma == mb) return 0;
    mag = ma < mb ? -1 : 1;
    return sa ? -mag : mag;
}

static uint32_t rsf_bits(float value)
{
    union { float f; uint32_t u; } bits;
    bits.f = value;
    return bits.u;
}

__attribute__((noinline)) int __eqsf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 0);
}

__attribute__((noinline)) int __nesf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 0);
}

__attribute__((noinline)) int __ltsf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 0);
}

__attribute__((noinline)) int __lesf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 0);
}

__attribute__((noinline)) int __gtsf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 1);
}

__attribute__((noinline)) int __gesf2(float a, float b)
{
    return rsf_cmp_code(rsf_bits(a), rsf_bits(b), 1);
}
