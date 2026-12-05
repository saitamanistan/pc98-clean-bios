/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rsf_arith.c -- in-house single-precision add/sub/mul/div.
 *
 * Part of the runtime that replaces the libgcc float helpers (see
 * tests/libgcc-inventory.md).  The correctness standard is the
 * BASIC specification (spec/basic/numeric-runtime.md), not libgcc
 * bit-identity:
 *   - rounding is to nearest, halves AWAY from zero (the measured
 *     genuine MBF rule), where libgcc rounds halves to even;
 *   - a result whose magnitude is below the MBF floor 2^-128
 *     flushes to zero (MBF has no denormals), where libgcc returns
 *     an IEEE denormal;
 *   - IEEE Inf/NaN propagation is kept: the language layer's
 *     warning/saturation behaviour keys on Inf results, and MBF
 *     has no NaN encoding of its own.  A NaN operand propagates
 *     (quiet bit set); an invalid operation with no NaN operand
 *     yields the canonical quiet NaN.
 * Denormal INPUTS are handled at full precision (they are values,
 * not results).  All arithmetic here is integer arithmetic; the
 * helpers never call each other through the float ABI.
 */
#include <stdint.h>

#define RSF_SIGN 0x80000000UL
#define RSF_FRAC 0x007FFFFFUL
#define RSF_INF  0x7F800000UL
#define RSF_NAN  0x7FC00000UL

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

/* Unpack a finite nonzero float: value = sig * 2^(exp - 23) with
 * sig a 24-bit significand whose top bit is set.  Denormals are
 * normalised into the same form. */
static __attribute__((noinline)) void rsf_unpack(uint32_t u, int *sign, int *exp, uint32_t *sig)
{
    int field = (int)((u >> 23) & 0xFFUL);
    uint32_t frac = u & RSF_FRAC;
    *sign = (u & RSF_SIGN) != 0;
    if (field == 0) {
        *exp = -126;
        while ((frac & 0x800000UL) == 0) {
            frac <<= 1;
            (*exp)--;
        }
        *sig = frac;
    } else {
        *exp = field - 127;
        *sig = frac | 0x800000UL;
    }
}

static int rsf_class(uint32_t u)
{
    uint32_t rest = u & 0x7FFFFFFFUL;
    if (rest == 0) return 0;                    /* zero */
    if (rest >= RSF_INF) return rest == RSF_INF ? 2 : 3; /* Inf / NaN */
    return 1;                                   /* finite nonzero */
}

/* Pack sign/exp/S, where S is a 27-bit significand (top bit set)
 * and value = S * 2^(exp - 26).  S bit 2 is the guard bit, bit 1
 * the round bit, bit 0 the sticky bit; callers fold any bits lost
 * before S was formed into bit 0.  Rounds to nearest, halves away
 * from zero (round up iff the guard bit is set); flushes results
 * below 2^-128 to zero. */
static __attribute__((noinline)) uint32_t rsf_pack(int sign, int exp, uint32_t s)
{
    uint32_t frac;
    uint32_t out = sign ? RSF_SIGN : 0UL;
    if (exp > 127) return out | RSF_INF;
    while (exp < -126) {
        s >>= 1;
        exp++;
    }
    frac = s >> 3;
    if (s & 4UL) {
        frac++;
        if (frac == 0x1000000UL) {
            frac >>= 1;
            exp++;
            if (exp > 127) return out | RSF_INF;
        }
    }
    if (frac == 0) return out;
    if (frac >= 0x800000UL)
        return out | ((uint32_t)(exp + 127) << 23) | (frac & RSF_FRAC);
    if (frac < 0x200000UL) return out;          /* below the MBF floor */
    return out | frac;                          /* denormal encoding */
}

static __attribute__((noinline)) uint32_t rsf_addsub(uint32_t ua, uint32_t ub, int subtract)
{
    int sa, sb, ea, eb;
    uint32_t siga, sigb, a, b, s;
    int ca = rsf_class(ua), cb = rsf_class(ub);
    int esb = (int)((ub >> 31) & 1UL) ^ subtract;
    if (ca == 3) return ua | 0x00400000UL;
    if (cb == 3)
        return (ub ^ (subtract ? RSF_SIGN : 0UL)) | 0x00400000UL;
    if (ca == 2 && cb == 2)
        return ((int)((ua >> 31) & 1UL) != esb) ? RSF_NAN : ua;
    if (ca == 2) return ua;
    if (cb == 2) return (esb ? RSF_SIGN : 0UL) | RSF_INF;
    if (ca == 0 && cb == 0)
        return ((int)((ua >> 31) & 1UL) == esb) ? ua : 0UL;
    if (ca == 0) return (ub & ~RSF_SIGN) | (esb ? RSF_SIGN : 0UL);
    if (cb == 0) return ua;
    if (subtract) ub ^= RSF_SIGN;
    /* Order the operands by magnitude; the result takes the
     * larger operand's sign.  IEEE patterns with the sign masked
     * compare as magnitudes. */
    if ((ua & 0x7FFFFFFFUL) < (ub & 0x7FFFFFFFUL)) {
        uint32_t tu = ua; ua = ub; ub = tu;
    }
    rsf_unpack(ua, &sa, &ea, &siga);
    rsf_unpack(ub, &sb, &eb, &sigb);
    a = siga << 3;
    b = sigb << 3;
    {
        int d = ea - eb;
        if (d > 27) b = 1;
        else if (d) {
            uint32_t lost = b & ((1UL << d) - 1UL);
            b = (b >> d) | (lost ? 1UL : 0UL);
        }
    }
    if (sa == sb) {
        s = a + b;
        if (s & 0x8000000UL) {
            s >>= 1;
            ea++;
        }
    } else {
        s = a - b;
        if (s == 0) return 0UL;
        while ((s & 0x4000000UL) == 0) {
            s <<= 1;
            ea--;
        }
    }
    return rsf_pack(sa, ea, s);
}

float __addsf3(float a, float b)
{
    return rsf_float(rsf_addsub(rsf_bits(a), rsf_bits(b), 0));
}

__attribute__((noinline)) float __subsf3(float a, float b)
{
    return rsf_float(rsf_addsub(rsf_bits(a), rsf_bits(b), 1));
}

__attribute__((noinline)) float __mulsf3(float a, float b)
{
    uint32_t ua = rsf_bits(a), ub = rsf_bits(b);
    int sa, sb, ea, eb, sign;
    uint32_t siga, sigb, s;
    union { uint64_t u; uint32_t w[2]; } pv;
    int ca = rsf_class(ua), cb = rsf_class(ub);
    sign = (int)(((ua ^ ub) >> 31) & 1UL);
    if (ca == 3)
        return rsf_float((ua & ~RSF_SIGN) | 0x00400000UL |
                         ((uint32_t)sign << 31));
    if (cb == 3)
        return rsf_float((ub & ~RSF_SIGN) | 0x00400000UL |
                         ((uint32_t)sign << 31));
    if (ca == 2 || cb == 2) {
        if (ca == 0 || cb == 0) return rsf_float(RSF_NAN);
        return rsf_float((sign ? RSF_SIGN : 0UL) | RSF_INF);
    }
    if (ca == 0 || cb == 0) return rsf_float(sign ? RSF_SIGN : 0UL);
    rsf_unpack(ua, &sa, &ea, &siga);
    rsf_unpack(ub, &sb, &eb, &sigb);
    (void)sa; (void)sb;
    pv.u = (uint64_t)siga * (uint64_t)sigb;
    if (pv.w[1] & 0x8000UL) {                   /* product bit 47 */
        s = (pv.w[1] << 11) | (pv.w[0] >> 21);
        if (pv.w[0] & 0x1FFFFFUL) s |= 1UL;
        ea++;
    } else {
        s = (pv.w[1] << 12) | (pv.w[0] >> 20);
        if (pv.w[0] & 0xFFFFFUL) s |= 1UL;
    }
    return rsf_float(rsf_pack(sign, ea + eb, s));
}

__attribute__((noinline)) float __divsf3(float a, float b)
{
    uint32_t ua = rsf_bits(a), ub = rsf_bits(b);
    int sa, sb, ea, eb, sign;
    uint32_t siga, sigb, q, rem, s;
    int i;
    int ca = rsf_class(ua), cb = rsf_class(ub);
    if (ca == 3) return rsf_float(ua | 0x00400000UL);
    if (cb == 3) return rsf_float(ub | 0x00400000UL);
    sign = (int)(((ua ^ ub) >> 31) & 1UL);
    if (ca == 2 && cb == 2) return rsf_float(RSF_NAN);
    if (ca == 2) return rsf_float((sign ? RSF_SIGN : 0UL) | RSF_INF);
    if (cb == 2) return rsf_float(sign ? RSF_SIGN : 0UL);
    if (cb == 0) {
        if (ca == 0) return rsf_float(RSF_NAN);
        return rsf_float((sign ? RSF_SIGN : 0UL) | RSF_INF);
    }
    if (ca == 0) return rsf_float(sign ? RSF_SIGN : 0UL);
    rsf_unpack(ua, &sa, &ea, &siga);
    rsf_unpack(ub, &sb, &eb, &sigb);
    (void)sa; (void)sb;
    if (siga < sigb) {
        siga <<= 1;
        ea--;
    }
    /* Serial division: q = floor(siga * 2^28 / (2 * sigb)), a
     * 28-bit quotient with bit 27 set; rem != 0 marks inexactness. */
    rem = siga;
    q = 0;
    for (i = 0; i < 28; i++) {
        rem <<= 1;
        q <<= 1;
        if (rem >= (sigb << 1)) {
            rem -= sigb << 1;
            q |= 1UL;
        }
    }
    s = (q >> 1) | (((q & 1UL) || rem) ? 1UL : 0UL);
    return rsf_float(rsf_pack(sign, ea - eb, s));
}
