/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rdf_conv.c -- in-house double-precision conversion helpers. */
#include <stdint.h>

static uint64_t rdf_from_bits_d(double v)
{
    union { double d; uint64_t u; } b;
    b.d = v;
    return b.u;
}

static double rdf_to_double(uint64_t u)
{
    union { double d; uint64_t u; } b;
    b.u = u;
    return b.d;
}

static uint32_t rdf_from_bits_f(float v)
{
    union { float f; uint32_t u; } b;
    b.f = v;
    return b.u;
}

static float rdf_to_float(uint32_t u)
{
    union { float f; uint32_t u; } b;
    b.u = u;
    return b.f;
}

__attribute__((noinline)) double __extendsfdf2(float a)
{
    uint32_t ua = rdf_from_bits_f(a);
    uint64_t sign = (uint64_t)(ua >> 31) << 63;
    uint32_t exp = (ua >> 23) & 0xFF;
    uint32_t frac = ua & 0x7FFFFFUL;
    if (exp == 0) {
        if (frac == 0) return rdf_to_double(sign);
        exp = 1;
        while ((frac & 0x800000UL) == 0) {
            frac <<= 1;
            exp--;
        }
        frac &= 0x7FFFFFUL;
        return rdf_to_double(sign | ((uint64_t)(exp + 896) << 52) | ((uint64_t)frac << 29));
    }
    if (exp == 0xFF)
        return rdf_to_double(sign | 0x7FF0000000000000ULL | ((uint64_t)frac << 29));
    return rdf_to_double(sign | ((uint64_t)(exp + 896) << 52) | ((uint64_t)frac << 29));
}

__attribute__((noinline)) float __truncdfsf2(double a)
{
    uint64_t ua = rdf_from_bits_d(a);
    uint32_t sign = (uint32_t)(ua >> 32) & 0x80000000UL;
    int exp = (int)((ua >> 52) & 0x7FF) - 1023 + 127;
    uint64_t frac = ua & 0x000FFFFFFFFFFFFFULL;
    uint32_t mant;
    if (((ua >> 52) & 0x7FF) == 0x7FF) {
        if (frac != 0) return rdf_to_float(sign | 0x7FC00000UL);
        return rdf_to_float(sign | 0x7F800000UL);
    }
    if (((ua >> 52) & 0x7FF) == 0)
        return rdf_to_float(sign);
    if (exp >= 255)
        return rdf_to_float(sign | 0x7F800000UL);
    if (exp <= 0) {
        int shift = 1 - exp;
        if (shift > 24) return rdf_to_float(sign);
        mant = (uint32_t)((0x0010000000000000ULL | frac) >> (29 + shift));
        return rdf_to_float(sign | mant);
    }
    mant = (uint32_t)(frac >> 29);
    if ((frac & 0x1FFFFFFFULL) > 0x10000000ULL ||
        ((frac & 0x1FFFFFFFULL) == 0x10000000ULL && (mant & 1))) {
        mant++;
        if (mant >= 0x800000UL) {
            mant = 0;
            exp++;
            if (exp >= 255) return rdf_to_float(sign | 0x7F800000UL);
        }
    }
    return rdf_to_float(sign | ((uint32_t)exp << 23) | mant);
}

__attribute__((noinline)) uint32_t __fixunsdfsi(double a)
{
    uint64_t ua = rdf_from_bits_d(a);
    int exp = (int)((ua >> 52) & 0x7FF) - 1023;
    uint64_t mant;
    if ((ua >> 63) || exp < 0) return 0;
    if (exp >= 32) return 0xFFFFFFFFUL;
    mant = 0x0010000000000000ULL | (ua & 0x000FFFFFFFFFFFFFULL);
    if (exp >= 52) return (uint32_t)(mant << (exp - 52));
    return (uint32_t)(mant >> (52 - exp));
}

__attribute__((noinline)) int32_t __fixdfsi(double a)
{
    uint64_t ua = rdf_from_bits_d(a);
    int neg = (int)(ua >> 63);
    int exp = (int)((ua >> 52) & 0x7FF) - 1023;
    uint64_t mant;
    uint32_t mag;
    if (exp < 0) return 0;
    if (exp >= 31) return neg ? (int32_t)0x80000000L : 0x7FFFFFFFL;
    mant = 0x0010000000000000ULL | (ua & 0x000FFFFFFFFFFFFFULL);
    mag = (uint32_t)(mant >> (52 - exp));
    return neg ? -(int32_t)mag : (int32_t)mag;
}

__attribute__((noinline)) double __floatsidf(int32_t a)
{
    uint64_t sign = 0;
    uint32_t mag;
    int exp = 1023 + 31;
    if (a == 0) return 0.0;
    if (a < 0) {
        sign = 0x8000000000000000ULL;
        mag = (uint32_t)(-(int64_t)a);
    } else {
        mag = (uint32_t)a;
    }
    while ((mag & 0x80000000UL) == 0) {
        mag <<= 1;
        exp--;
    }
    return rdf_to_double(sign | ((uint64_t)exp << 52) | (((uint64_t)(mag & 0x7FFFFFFFUL)) << 21));
}
