/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* rdf_arith.c -- in-house double-precision arithmetic helpers. */
#include <stdint.h>

static uint64_t rdf_bits(double v)
{
    union { double d; uint64_t u; } b;
    b.d = v;
    return b.u;
}

static double rdf_pack(uint64_t sign, int exp, uint64_t mant)
{
    union { double d; uint64_t u; } b;
    if (exp >= 0x7FF) {
        b.u = sign | 0x7FF0000000000000ULL;
        return b.d;
    }
    if (exp <= 0) {
        b.u = sign;
        return b.d;
    }
    b.u = sign | ((uint64_t)exp << 52) | (mant & 0x000FFFFFFFFFFFFFULL);
    return b.d;
}

static double rdf_nan(void)
{
    union { double d; uint64_t u; } b;
    b.u = 0x7FF8000000000000ULL;
    return b.d;
}

static double rdf_add_u64(uint64_t ua, uint64_t ub)
{
    uint64_t sa = ua & 0x8000000000000000ULL;
    uint64_t sb = ub & 0x8000000000000000ULL;
    int ea = (int)((ua >> 52) & 0x7FF);
    int eb = (int)((ub >> 52) & 0x7FF);
    uint64_t ma = ua & 0x000FFFFFFFFFFFFFULL;
    uint64_t mb = ub & 0x000FFFFFFFFFFFFFULL;
    int diff;
    uint64_t res;

    if (ea == 0x7FF) return ma ? rdf_nan() : rdf_pack(sa, 0x7FF, 0);
    if (eb == 0x7FF) return mb ? rdf_nan() : rdf_pack(sb, 0x7FF, 0);
    if (ea == 0) { if (eb == 0) return rdf_pack(sa & sb, 0, 0); return rdf_pack(sb, eb, mb); }
    if (eb == 0) return rdf_pack(sa, ea, ma);

    ma = (ma | 0x0010000000000000ULL) << 3;
    mb = (mb | 0x0010000000000000ULL) << 3;

    if (ea < eb || (ea == eb && ma < mb)) {
        uint64_t ts = sa; int te = ea; uint64_t tm = ma;
        sa = sb; ea = eb; ma = mb;
        sb = ts; eb = te; mb = tm;
    }

    diff = ea - eb;
    if (diff > 56) {
        mb = (mb != 0);
    } else if (diff > 0) {
        uint64_t sticky = (mb & ((1ULL << diff) - 1)) != 0;
        mb = (mb >> diff) | sticky;
    }

    if (sa == sb) {
        res = ma + mb;
        if (res & (1ULL << 56)) {
            res = (res >> 1) | (res & 1);
            ea++;
        }
    } else {
        res = ma - mb;
        if (res == 0) return 0.0;
        while ((res & (1ULL << 55)) == 0) {
            res <<= 1;
            ea--;
        }
    }

    if ((res & 7) > 4 || ((res & 7) == 4 && (res & 8))) {
        res += 8;
        if (res & (1ULL << 56)) {
            res >>= 1;
            ea++;
        }
    }
    return rdf_pack(sa, ea, res >> 3);
}

__attribute__((noinline)) double __adddf3(double a, double b)
{
    return rdf_add_u64(rdf_bits(a), rdf_bits(b));
}

__attribute__((noinline)) double __subdf3(double a, double b)
{
    return rdf_add_u64(rdf_bits(a), rdf_bits(b) ^ 0x8000000000000000ULL);
}

__attribute__((noinline)) double __muldf3(double a, double b)
{
    uint64_t ua = rdf_bits(a), ub = rdf_bits(b);
    uint64_t sign = (ua ^ ub) & 0x8000000000000000ULL;
    int ea = (int)((ua >> 52) & 0x7FF);
    int eb = (int)((ub >> 52) & 0x7FF);
    uint64_t ma = ua & 0x000FFFFFFFFFFFFFULL;
    uint64_t mb = ub & 0x000FFFFFFFFFFFFFULL;
    uint64_t a_hi, a_lo, b_hi, b_lo, p0, p1, p2, p3, hi, lo, sticky;
    int exp;

    if (ea == 0x7FF || eb == 0x7FF) {
        if ((ea == 0x7FF && ma) || (eb == 0x7FF && mb) || ea == 0 || eb == 0)
            return rdf_nan();
        return rdf_pack(sign, 0x7FF, 0);
    }
    if (ea == 0 || eb == 0) return rdf_pack(sign, 0, 0);

    ma |= 0x0010000000000000ULL;
    mb |= 0x0010000000000000ULL;
    exp = ea + eb - 1023;

    a_hi = ma >> 32; a_lo = (uint32_t)ma;
    b_hi = mb >> 32; b_lo = (uint32_t)mb;
    p0 = a_lo * b_lo;
    p1 = a_lo * b_hi;
    p2 = a_hi * b_lo;
    p3 = a_hi * b_hi;

    lo = (p0 >> 32) + (uint32_t)p1 + (uint32_t)p2;
    hi = p3 + (p1 >> 32) + (p2 >> 32) + (lo >> 32);
    sticky = ((uint32_t)p0 != 0);

    /* Result is 105 or 106 bits in hi:lo:p0_lo; bit 52 of hi:lo is at bit 40 of hi */
    if (hi & (1ULL << 41)) {
        sticky |= (lo & 1);
        lo = ((uint32_t)lo >> 1) | ((hi & 1) << 31);
        hi >>= 1;
        exp++;
    }
    /* Shift right by 52 - 32 = 20? No, hi has bits 104..64 (41 bits), so shift right by 52 means take bits 104..52:
       (hi << 12) | ((uint32_t)lo >> 20) */
    {
        uint64_t mant = (hi << 12) | ((uint32_t)lo >> 20);
        uint32_t rem = (uint32_t)lo & 0xFFFFFUL;
        if (rem > 0x80000UL || (rem == 0x80000UL && (sticky || (mant & 1)))) {
            mant++;
            if (mant & (1ULL << 53)) {
                mant >>= 1;
                exp++;
            }
        }
        return rdf_pack(sign, exp, mant);
    }
}

__attribute__((noinline)) double __divdf3(double a, double b)
{
    uint64_t ua = rdf_bits(a), ub = rdf_bits(b);
    uint64_t sign = (ua ^ ub) & 0x8000000000000000ULL;
    int ea = (int)((ua >> 52) & 0x7FF);
    int eb = (int)((ub >> 52) & 0x7FF);
    uint64_t ma = ua & 0x000FFFFFFFFFFFFFULL;
    uint64_t mb = ub & 0x000FFFFFFFFFFFFFULL;
    uint64_t q = 0;
    int exp, i;

    if (ea == 0x7FF || eb == 0x7FF) return rdf_nan();
    if (eb == 0) return (ea == 0) ? rdf_nan() : rdf_pack(sign, 0x7FF, 0);
    if (ea == 0) return rdf_pack(sign, 0, 0);

    ma |= 0x0010000000000000ULL;
    mb |= 0x0010000000000000ULL;
    exp = ea - eb + 1023;
    if (ma < mb) {
        ma <<= 1;
        exp--;
    }
    for (i = 0; i < 55; i++) {
        q <<= 1;
        if (ma >= mb) {
            ma -= mb;
            q |= 1;
        }
        ma <<= 1;
    }
    if ((q & 3) > 2 || ((q & 3) == 2 && (ma != 0 || (q & 4)))) {
        q += 4;
        if (q & (1ULL << 55)) {
            q >>= 1;
            exp++;
        }
    }
    return rdf_pack(sign, exp, q >> 2);
}
