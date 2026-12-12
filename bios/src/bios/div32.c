/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>

/* gcc-ia16's division helpers for the BIOS's default calling convention.
 * The caller must supply a nonzero divisor, as for C division. */
uint32_t __udivsi3(uint32_t numerator, uint32_t divisor)
{
    uint32_t bit = 1;
    uint32_t quotient = 0;

    while (divisor <= (numerator >> 1)) {
        divisor <<= 1;
        bit <<= 1;
    }
    do {
        if (numerator >= divisor) {
            numerator -= divisor;
            quotient |= bit;
        }
        divisor >>= 1;
        bit >>= 1;
    } while (bit);
    return quotient;
}

int32_t __divsi3(int32_t numerator, int32_t divisor)
{
    uint32_t a = (uint32_t)numerator;
    uint32_t b = (uint32_t)divisor;
    uint32_t quotient;

    if (numerator < 0)
        a = 0 - a;
    if (divisor < 0)
        b = 0 - b;
    quotient = __udivsi3(a, b);
    if ((numerator < 0) != (divisor < 0))
        quotient = 0 - quotient;
    return (int32_t)quotient;
}
