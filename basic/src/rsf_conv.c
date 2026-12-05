/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rsf_conv.c -- in-house single-precision conversion helpers.
 *
 * Part of the runtime that replaces the libgcc float helpers (see
 * tests/libgcc-inventory.md).  Compiler plumbing, C semantics:
 * float -> integer truncates toward zero.  The BASIC language
 * conversion (round to nearest, halves away from zero, Overflow
 * error) is implemented by the language layer, not here
 * (spec/basic/numeric-runtime.md records that the conversion
 * deviations were never libgcc-caused).
 *
 * Out-of-range behaviour matches the libgcc build these replace,
 * verified with the differential runner (C leaves it undefined):
 *   __fixsfsi:    NaN -> 0; too large -> 0x7FFFFFFF;
 *                 too small -> 0x80000000.
 *   __fixunssfsi: NaN -> 0; >= 2^32 -> 0xFFFFFFFF; negative inputs
 *                 convert as the signed helper and reinterpret
 *                 (so -1.0 -> 0xFFFFFFFF, <= -2^31 -> 0x80000000).
 * Integer -> float rounds to nearest, even on ties: no genuine
 * measurement pins the tie direction for this conversion, and the
 * language evaluator converts integers through double precision,
 * so the helpers keep the C default.
 */
#include <stdint.h>

int __clzsi2(int32_t value);

static uint32_t rsf_bits(float value)
{
    union { float f; uint32_t u; } bits;
    bits.f = value;
    return bits.u;
}

static float rsf_float(uint32_t bits)
{
    union { uint32_t u; float f; } value;
    value.u = bits;
    return value.f;
}

static int rsf_isnan(uint32_t u)
{
    return (u & 0x7FFFFFFFUL) > 0x7F800000UL;
}

/* Truncated magnitude of a finite float with unbiased exponent
 * e >= 0; the caller handles range checks. */
static __attribute__((noinline)) uint32_t rsf_trunc_mag(uint32_t u, int e)
{
    uint32_t sig = (u & 0x7FFFFFUL) | 0x800000UL;
    if (e >= 23) return sig << (e - 23);
    return sig >> (23 - e);
}

__attribute__((noinline)) int32_t __fixsfsi(float a)
{
    uint32_t u = rsf_bits(a);
    int field = (int)((u >> 23) & 0xFFUL);
    int sign = (u & 0x80000000UL) != 0;
    int e;
    if (rsf_isnan(u)) return 0;
    if (field == 0xFF) return sign ? (int32_t)0x80000000UL : 0x7FFFFFFFL;
    e = field - 127;
    if (e < 0) return 0;
    if (e >= 31) return sign ? (int32_t)0x80000000UL : 0x7FFFFFFFL;
    {
        uint32_t mag = rsf_trunc_mag(u, e);
        return sign ? -(int32_t)mag : (int32_t)mag;
    }
}

__attribute__((noinline)) uint32_t __fixunssfsi(float a)
{
    uint32_t u = rsf_bits(a);
    int field = (int)((u >> 23) & 0xFFUL);
    int sign = (u & 0x80000000UL) != 0;
    int e;
    if (rsf_isnan(u)) return 0;
    if (field == 0xFF) return sign ? 0x80000000UL : 0xFFFFFFFFUL;
    e = field - 127;
    if (e < 0) return 0;
    if (!sign) {
        if (e >= 32) return 0xFFFFFFFFUL;
        return rsf_trunc_mag(u, e);
    }
    if (e >= 31) return 0x80000000UL;
    return 0UL - rsf_trunc_mag(u, e);
}

static __attribute__((noinline)) float rsf_from_mag(uint32_t mag, int sign)
{
    int lz, p, shift;
    uint32_t sig;
    if (mag == 0) return rsf_float(0UL);
    lz = __clzsi2((int32_t)mag);
    p = 31 - lz;                    /* leading bit position */
    if (p <= 23) {
        sig = mag << (23 - p);
    } else {
        uint32_t rem, half;
        shift = p - 23;
        rem = mag & ((1UL << shift) - 1UL);
        half = 1UL << (shift - 1);
        sig = mag >> shift;
        if (rem > half || (rem == half && (sig & 1UL))) {
            sig++;
            if (sig == 0x1000000UL) {
                sig >>= 1;
                p++;
            }
        }
    }
    return rsf_float(((uint32_t)sign << 31) |
                     ((uint32_t)(p + 127) << 23) | (sig & 0x7FFFFFUL));
}

__attribute__((noinline)) float __floatsisf(int32_t value)
{
    int sign = value < 0;
    uint32_t mag = sign ? 0UL - (uint32_t)value : (uint32_t)value;
    return rsf_from_mag(mag, sign);
}

__attribute__((noinline)) float __floatunsisf(uint32_t value)
{
    return rsf_from_mag(value, 0);
}
