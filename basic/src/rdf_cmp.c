/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rdf_cmp.c -- in-house double-precision comparison helpers. */
#include <stdint.h>

static int rdf_isnan(uint64_t u)
{
    return (u & 0x7FFFFFFFFFFFFFFFULL) > 0x7FF0000000000000ULL;
}

static __attribute__((noinline)) int rdf_cmp_code(uint64_t ua, uint64_t ub, int gt_family)
{
    uint64_t ma, mb;
    int sa, sb, mag;
    if (rdf_isnan(ua) || rdf_isnan(ub))
        return gt_family ? -1 : 1;
    ma = ua & 0x7FFFFFFFFFFFFFFFULL;
    mb = ub & 0x7FFFFFFFFFFFFFFFULL;
    if (ma == 0 && mb == 0) return 0;
    sa = (int)(ua >> 63);
    sb = (int)(ub >> 63);
    if (sa != sb) return sa ? -1 : 1;
    if (ma == mb) return 0;
    mag = ma < mb ? -1 : 1;
    return sa ? -mag : mag;
}

static uint64_t rdf_bits(double value)
{
    union { double d; uint64_t u; } bits;
    bits.d = value;
    return bits.u;
}

__attribute__((noinline)) int __eqdf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 0);
}

__attribute__((noinline)) int __nedf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 0);
}

__attribute__((noinline)) int __ltdf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 0);
}

__attribute__((noinline)) int __ledf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 0);
}

__attribute__((noinline)) int __gtdf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 1);
}

__attribute__((noinline)) int __gedf2(double a, double b)
{
    return rdf_cmp_code(rdf_bits(a), rdf_bits(b), 1);
}
