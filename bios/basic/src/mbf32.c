/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Native MBF32 (Microsoft Binary Format, 32-bit) arithmetic,
 * comparisons, and conversions.  No IEEE-754 representation. */
#include "mbf.h"

uint8_t mbf_overflow_flag;

#ifndef MBF32_ONLY_FROM_I32
static int mbf32_unpack(mbf32_t x, int *sign, int *exp, uint32_t *sig)
{
    int e = (int)((x >> 24) & 0xFF);
    if (e == 0) {
        *sign = 0;
        *exp = 0;
        *sig = 0;
        return 0;
    }
    *sign = (x & MBF32_SIGN_MASK) ? 1 : 0;
    *exp = e;
    *sig = (x & MBF32_MANT_MASK) | MBF32_IMP_BIT;
    return 1;
}
#endif

static mbf32_t mbf32_pack(int sign, int exp, uint32_t sig)
{
    if (sig == 0 || exp < 1) return 0UL;
    if (exp > 255) {
        mbf_overflow_flag = 1;
        return sign ? (MBF32_MAX | MBF32_SIGN_MASK) : MBF32_MAX;
    }
    return ((uint32_t)exp << 24) | (sign ? MBF32_SIGN_MASK : 0UL) |
           (sig & MBF32_MANT_MASK);
}
#ifndef MBF32_ONLY_FROM_I32

static mbf32_t mbf32_addsub(mbf32_t a, mbf32_t b, int sub)
{
    int sa, sb, ea, eb, d;
    uint32_t siga, sigb, res;
    int ca = mbf32_unpack(a, &sa, &ea, &siga);
    int cb = mbf32_unpack(b, &sb, &eb, &sigb);
    if (sub) sb ^= 1;
    if (!cb) return ca ? a : 0UL;
    if (!ca) return mbf32_pack(sb, eb, sigb);

    if (sa == sb) {
        if (ea < eb) {
            int te = ea; ea = eb; eb = te;
            uint32_t ts = siga; siga = sigb; sigb = ts;
        }
        d = ea - eb;
        siga <<= 3;
        if (d >= 27) {
            sigb = 0;
        } else {
            uint32_t shifted = sigb << 3;
            uint32_t sticky = (d > 0 && (shifted & ((1UL << d) - 1UL)) != 0) ? 1UL : 0UL;
            sigb = (shifted >> d) | sticky;
        }
        res = siga + sigb;
        if (res & (1UL << 27)) {
            res = (res >> 1) | (res & 1UL);
            ea++;
        }
        if (res & 4UL) {
            res += 8UL;
            if (res & (1UL << 27)) {
                res >>= 1;
                ea++;
            }
        }
        return mbf32_pack(sa, ea, res >> 3);
    }

    if (ea < eb || (ea == eb && siga < sigb)) {
        int te = ea; ea = eb; eb = te;
        uint32_t ts = siga; siga = sigb; sigb = ts;
        sa = sb;
    }
    if (ea == eb && siga == sigb) return 0UL;

    d = ea - eb;
    siga <<= 3;
    if (d >= 27) {
        sigb = 1UL;
    } else {
        uint32_t shifted = sigb << 3;
        uint32_t sticky = (d > 0 && (shifted & ((1UL << d) - 1UL)) != 0) ? 1UL : 0UL;
        sigb = (shifted >> d) | sticky;
    }
    res = siga - sigb;
    {
        int shift = __builtin_clzl(res) - 5;
        if (shift > 0) {
            res <<= shift;
            ea -= shift;
        }
    }
    if (res & 4UL) {
        res += 8UL;
        if (res & (1UL << 27)) {
            res >>= 1;
            ea++;
        }
    }
    return mbf32_pack(sa, ea, res >> 3);
}

mbf32_t mbf32_add(mbf32_t a, mbf32_t b) { return mbf32_addsub(a, b, 0); }
mbf32_t mbf32_sub(mbf32_t a, mbf32_t b) { return mbf32_addsub(a, b, 1); }

mbf32_t mbf32_mul(mbf32_t a, mbf32_t b)
{
    int sa, sb, ea, eb, sign, exp;
    uint32_t siga, sigb, mant;
    uint64_t prod;
    int round_bit;
    if (!mbf32_unpack(a, &sa, &ea, &siga) ||
        !mbf32_unpack(b, &sb, &eb, &sigb)) {
        return 0UL;
    }
    sign = sa ^ sb;
    exp = ea + eb - 129;
    prod = (uint64_t)siga * (uint64_t)sigb;
    if (prod & (1ULL << 47)) {
        exp++;
        mant = (uint32_t)(prod >> 24);
        round_bit = (int)((prod >> 23) & 1ULL);
    } else {
        mant = (uint32_t)(prod >> 23);
        round_bit = (int)((prod >> 22) & 1ULL);
    }
    if (round_bit) {
        mant++;
        if (mant & (1UL << 24)) {
            mant >>= 1;
            exp++;
        }
    }
    return mbf32_pack(sign, exp, mant);
}

mbf32_t mbf32_div(mbf32_t a, mbf32_t b)
{
    int sa, sb, ea, eb, sign, exp, i;
    uint32_t siga, sigb, q = 0;
    if (!mbf32_unpack(b, &sb, &eb, &sigb)) {
        mbf_overflow_flag = 1;
        return 0UL;
    }
    if (!mbf32_unpack(a, &sa, &ea, &siga)) return 0UL;
    sign = sa ^ sb;
    if (ea - eb <= -128) return 0UL;
    if (siga < sigb) {
        siga <<= 1;
        ea--;
    }
    exp = ea - eb + 129;
    for (i = 0; i < 25; i++) {
        q <<= 1;
        if (siga >= sigb) {
            siga -= sigb;
            q |= 1UL;
        }
        siga <<= 1;
    }
    if (q & 1UL) {
        q += 2UL;
        if (q & (1UL << 25)) {
            q >>= 1;
            exp++;
        }
    }
    return mbf32_pack(sign, exp, q >> 1);
}

int mbf32_cmp(mbf32_t a, mbf32_t b)
{
    int za = mbf32_is_zero(a);
    int zb = mbf32_is_zero(b);
    int sa, sb;
    uint32_t ma, mb;
    if (za && zb) return 0;
    if (za) return mbf32_is_neg(b) ? 1 : -1;
    if (zb) return mbf32_is_neg(a) ? -1 : 1;
    sa = mbf32_is_neg(a);
    sb = mbf32_is_neg(b);
    if (sa != sb) return sa ? -1 : 1;
    ma = a & ~MBF32_SIGN_MASK;
    mb = b & ~MBF32_SIGN_MASK;
    if (ma == mb) return 0;
    if (!sa) return ma < mb ? -1 : 1;
    return ma < mb ? 1 : -1;
}
#endif

mbf32_t mbf32_from_u32(uint32_t v)
{
    int lz, exp;
    uint32_t mant;
    if (v == 0) return 0UL;
    lz = __builtin_clzl(v);
    exp = (31 - lz) + 129;
    if (lz <= 8) {
        int s = 8 - lz;
        mant = v >> s;
        if (s > 0 && ((v >> (s - 1)) & 1UL)) {
            mant++;
            if (mant & (1UL << 24)) {
                mant >>= 1;
                exp++;
            }
        }
    } else {
        mant = v << (lz - 8);
    }
    return mbf32_pack(0, exp, mant);
}

mbf32_t mbf32_from_i32(int32_t v)
{
    uint32_t mag;
    mbf32_t r;
    if (v == 0) return 0UL;
    mag = v < 0 ? (uint32_t)(-(v + 1)) + 1UL : (uint32_t)v;
    r = mbf32_from_u32(mag);
    return v < 0 ? mbf32_neg(r) : r;
}

#ifndef MBF32_ONLY_FROM_I32
uint32_t mbf32_to_u32(mbf32_t x)
{
    int sign, exp, shift;
    uint32_t sig, res;
    if (!mbf32_unpack(x, &sign, &exp, &sig) || sign || exp < 129) return 0UL;
    exp -= 129;
    if (exp >= 32) return 0xFFFFFFFFUL;
    shift = 23 - exp;
    res = (shift >= 0) ? (sig >> shift) : (sig << (-shift));
    return res;
}

int32_t mbf32_to_i32(mbf32_t x)
{
    int sign, exp, shift;
    uint32_t sig, mag;
    if (!mbf32_unpack(x, &sign, &exp, &sig) || exp < 129) return 0L;
    exp -= 129;
    if (exp >= 31) {
        if (sign && exp == 31 && sig == MBF32_IMP_BIT) return (int32_t)0x80000000L;
        return sign ? (int32_t)0x80000000L : 0x7FFFFFFFL;
    }
    shift = 23 - exp;
    mag = (shift >= 0) ? (sig >> shift) : (sig << (-shift));
    return sign ? -(int32_t)mag : (int32_t)mag;
}
#endif
