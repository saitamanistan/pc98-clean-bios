/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Native MBF64 (Microsoft Binary Format, 64-bit) arithmetic,
 * comparisons, and conversions.  No IEEE-754 representation. */
#include "mbf.h"

static int mbf64_unpack(mbf64_t x, int *sign, int *exp, uint64_t *sig)
{
    int e = (int)((x >> 56) & 0xFF);
    if (e == 0) {
        *sign = 0;
        *exp = 0;
        *sig = 0;
        return 0;
    }
    *sign = (x & MBF64_SIGN_MASK) ? 1 : 0;
    *exp = e;
    *sig = (x & MBF64_MANT_MASK) | MBF64_IMP_BIT;
    return 1;
}

static mbf64_t mbf64_pack(int sign, int exp, uint64_t sig)
{
    if (sig == 0 || exp < 1) return 0ULL;
    if (exp > 255) {
        mbf_overflow_flag = 1;
        return sign ? (MBF64_MAX | MBF64_SIGN_MASK) : MBF64_MAX;
    }
    return ((uint64_t)exp << 56) | (sign ? MBF64_SIGN_MASK : 0ULL) |
           (sig & MBF64_MANT_MASK);
}

static mbf64_t mbf64_addsub(mbf64_t a, mbf64_t b, int sub)
{
    int sa, sb, ea, eb, d;
    uint64_t siga, sigb, res;
    int ca = mbf64_unpack(a, &sa, &ea, &siga);
    int cb = mbf64_unpack(b, &sb, &eb, &sigb);
    if (sub) sb ^= 1;
    if (!cb) return ca ? a : 0ULL;
    if (!ca) return mbf64_pack(sb, eb, sigb);

    if (sa == sb) {
        if (ea < eb) {
            int te = ea; ea = eb; eb = te;
            uint64_t ts = siga; siga = sigb; sigb = ts;
        }
        d = ea - eb;
        siga <<= 3;
        if (d >= 59) {
            sigb = 0;
        } else {
            uint64_t shifted = sigb << 3;
            uint64_t sticky = (d > 0 && (shifted & ((1ULL << d) - 1ULL)) != 0) ? 1ULL : 0ULL;
            sigb = (shifted >> d) | sticky;
        }
        res = siga + sigb;
        if (res & (1ULL << 59)) {
            res = (res >> 1) | (res & 1ULL);
            ea++;
        }
        if (res & 4ULL) {
            res += 8ULL;
            if (res & (1ULL << 59)) {
                res >>= 1;
                ea++;
            }
        }
        return mbf64_pack(sa, ea, res >> 3);
    }

    if (ea < eb || (ea == eb && siga < sigb)) {
        int te = ea; ea = eb; eb = te;
        uint64_t ts = siga; siga = sigb; sigb = ts;
        sa = sb;
    }
    if (ea == eb && siga == sigb) return 0ULL;

    d = ea - eb;
    siga <<= 3;
    if (d >= 59) {
        sigb = 1ULL;
    } else {
        uint64_t shifted = sigb << 3;
        uint64_t sticky = (d > 0 && (shifted & ((1ULL << d) - 1ULL)) != 0) ? 1ULL : 0ULL;
        sigb = (shifted >> d) | sticky;
    }
    res = siga - sigb;
    {
        uint32_t hi = (uint32_t)(res >> 32);
        int lz = hi ? __builtin_clzl(hi) : (32 + __builtin_clzl((uint32_t)res));
        int shift = lz - 5;
        if (shift > 0) {
            res <<= shift;
            ea -= shift;
        }
    }
    if (res & 4ULL) {
        res += 8ULL;
        if (res & (1ULL << 59)) {
            res >>= 1;
            ea++;
        }
    }
    return mbf64_pack(sa, ea, res >> 3);
}

mbf64_t mbf64_add(mbf64_t a, mbf64_t b) { return mbf64_addsub(a, b, 0); }
mbf64_t mbf64_sub(mbf64_t a, mbf64_t b) { return mbf64_addsub(a, b, 1); }

mbf64_t mbf64_mul(mbf64_t a, mbf64_t b)
{
    int sa, sb, ea, eb, sign, exp;
    uint64_t siga, sigb, a0, a1, b0, b1, p00, p01, p10, p11, mid, lo, hi, mant;
    int round_bit;
    if (!mbf64_unpack(a, &sa, &ea, &siga) ||
        !mbf64_unpack(b, &sb, &eb, &sigb)) {
        return 0ULL;
    }
    sign = sa ^ sb;
    exp = ea + eb - 129;
    a0 = (uint32_t)siga; a1 = siga >> 32;
    b0 = (uint32_t)sigb; b1 = sigb >> 32;
    p00 = a0 * b0;
    p01 = a0 * b1;
    p10 = a1 * b0;
    p11 = a1 * b1;
    mid = (p00 >> 32) + (uint32_t)p01 + (uint32_t)p10;
    lo = (p00 & 0xFFFFFFFFULL) | (mid << 32);
    hi = p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
    /* siga, sigb in [2^55, 2^56 - 1] -> prod in [2^110, 2^112 - 1] */
    if (hi & (1ULL << 47)) {
        exp++;
        mant = (hi << 8) | (lo >> 56);
        round_bit = (int)((lo >> 55) & 1ULL);
    } else {
        mant = (hi << 9) | (lo >> 55);
        round_bit = (int)((lo >> 54) & 1ULL);
    }
    if (round_bit) {
        mant++;
        if (mant & (1ULL << 56)) {
            mant >>= 1;
            exp++;
        }
    }
    return mbf64_pack(sign, exp, mant);
}

mbf64_t mbf64_div(mbf64_t a, mbf64_t b)
{
    int sa, sb, ea, eb, sign, exp, i;
    uint64_t siga, sigb, q = 0;
    if (!mbf64_unpack(b, &sb, &eb, &sigb)) {
        mbf_overflow_flag = 1;
        return 0ULL;
    }
    if (!mbf64_unpack(a, &sa, &ea, &siga)) return 0ULL;
    sign = sa ^ sb;
    if (ea - eb <= -128) return 0ULL;
    if (siga < sigb) {
        siga <<= 1;
        ea--;
    }
    exp = ea - eb + 129;
    for (i = 0; i < 57; i++) {
        q <<= 1;
        if (siga >= sigb) {
            siga -= sigb;
            q |= 1ULL;
        }
        siga <<= 1;
    }
    if (q & 1ULL) {
        q += 2ULL;
        if (q & (1ULL << 57)) {
            q >>= 1;
            exp++;
        }
    }
    return mbf64_pack(sign, exp, q >> 1);
}

int mbf64_cmp(mbf64_t a, mbf64_t b)
{
    int za = mbf64_is_zero(a);
    int zb = mbf64_is_zero(b);
    int sa, sb;
    uint64_t ma, mb;
    if (za && zb) return 0;
    if (za) return mbf64_is_neg(b) ? 1 : -1;
    if (zb) return mbf64_is_neg(a) ? -1 : 1;
    sa = mbf64_is_neg(a);
    sb = mbf64_is_neg(b);
    if (sa != sb) return sa ? -1 : 1;
    ma = a & ~MBF64_SIGN_MASK;
    mb = b & ~MBF64_SIGN_MASK;
    if (ma == mb) return 0;
    if (!sa) return ma < mb ? -1 : 1;
    return ma < mb ? 1 : -1;
}

mbf64_t mbf64_from_mbf32(mbf32_t x)
{
    if (mbf32_is_zero(x)) return 0ULL;
    return ((uint64_t)x) << 32;
}

mbf32_t mbf64_to_mbf32(mbf64_t x)
{
    int sign, exp;
    uint64_t sig;
    uint32_t mant;
    if (!mbf64_unpack(x, &sign, &exp, &sig)) return 0UL;
    mant = (uint32_t)(sig >> 32);
    if ((uint32_t)sig & 0x80000000UL) {
        mant++;
        if (mant & (1UL << 24)) {
            mant >>= 1;
            exp++;
        }
    }
    if (exp > 255) {
        mbf_overflow_flag = 1;
        return sign ? (MBF32_MAX | MBF32_SIGN_MASK) : MBF32_MAX;
    }
    return ((uint32_t)exp << 24) | (sign ? MBF32_SIGN_MASK : 0UL) |
           (mant & MBF32_MANT_MASK);
}

mbf64_t mbf64_from_u32(uint32_t v)
{
    int lz, exp;
    uint64_t mant;
    if (v == 0) return 0ULL;
    lz = __builtin_clzl(v);
    exp = (31 - lz) + 129;
    mant = (uint64_t)v << (24 + lz);
    return mbf64_pack(0, exp, mant);
}

mbf64_t mbf64_from_i32(int32_t v)
{
    uint32_t mag;
    mbf64_t r;
    if (v == 0) return 0ULL;
    mag = v < 0 ? (uint32_t)(-(v + 1)) + 1UL : (uint32_t)v;
    r = mbf64_from_u32(mag);
    return v < 0 ? mbf64_neg(r) : r;
}

uint32_t mbf64_to_u32(mbf64_t x)
{
    int sign, exp, shift;
    uint64_t sig;
    if (!mbf64_unpack(x, &sign, &exp, &sig) || sign || exp < 129) return 0UL;
    exp -= 129;
    if (exp >= 32) return 0xFFFFFFFFUL;
    shift = 55 - exp;
    return (uint32_t)(sig >> shift);
}

int32_t mbf64_to_i32(mbf64_t x)
{
    int sign, exp, shift;
    uint64_t sig, mag;
    if (!mbf64_unpack(x, &sign, &exp, &sig) || exp < 129) return 0L;
    exp -= 129;
    if (exp >= 31) return sign ? (int32_t)0x80000000L : 0x7FFFFFFFL;
    shift = 55 - exp;
    mag = sig >> shift;
    return sign ? -(int32_t)mag : (int32_t)mag;
}
