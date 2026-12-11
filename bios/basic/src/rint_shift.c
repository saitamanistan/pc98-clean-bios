/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>

/* Shift the two words separately so gcc-ia16 can use the 8086's
 * variable-count word shifts. Counts retain the runtime's 5-bit mask. */
int32_t __attribute__((section(".text.rint_ashlsi3")))
__ashlsi3(int32_t value, int count)
{
    uint16_t lo = (uint16_t)value;
    uint16_t hi = (uint16_t)((uint32_t)value >> 16);
    unsigned int n = (unsigned int)count & 31;

    if (n >= 16)
        return (int32_t)((uint32_t)(uint16_t)(lo << (n - 16)) << 16);
    if (n) {
        hi = (uint16_t)((hi << n) | (lo >> (16 - n)));
        lo <<= n;
    }
    return (int32_t)(((uint32_t)hi << 16) | lo);
}

uint32_t __attribute__((section(".text.rint_lshrsi3")))
__lshrsi3(uint32_t value, int count)
{
    uint16_t lo = (uint16_t)value;
    uint16_t hi = (uint16_t)(value >> 16);
    unsigned int n = (unsigned int)count & 31;

    if (n >= 16)
        return hi >> (n - 16);
    if (n) {
        lo = (uint16_t)((lo >> n) | (hi << (16 - n)));
        hi >>= n;
    }
    return ((uint32_t)hi << 16) | lo;
}
