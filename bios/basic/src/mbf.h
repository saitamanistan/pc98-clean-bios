/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef MBF_H
#define MBF_H

#include <stdint.h>

#ifdef __WATCOMC__
#ifndef __attribute__
#define __attribute__(x)
#endif
int __builtin_clzl(uint32_t x);
#endif

typedef uint32_t mbf32_t;
typedef uint64_t mbf64_t;

#define MBF32_SIGN_MASK  0x00800000UL
#define MBF32_EXP_MASK   0xFF000000UL
#define MBF32_MANT_MASK  0x007FFFFFUL
#define MBF32_IMP_BIT    0x00800000UL

#define MBF64_SIGN_MASK  (1ULL << 55)
#define MBF64_EXP_MASK   (0xFFULL << 56)
#define MBF64_MANT_MASK  ((1ULL << 55) - 1ULL)
#define MBF64_IMP_BIT    (1ULL << 55)

#define MBF32_ZERO       0x00000000UL
#define MBF32_HALF       0x80000000UL  /* 0.5 */
#define MBF32_ONE        0x81000000UL  /* 1.0 */
#define MBF32_TWO        0x82000000UL  /* 2.0 */
#define MBF32_TEN        0x84200000UL  /* 10.0 */
#define MBF32_TENTH      0x7D4CCCCDUL  /* 0.1 */
#define MBF32_QUARTER    0x7F000000UL  /* 0.25 */
#define MBF32_THREE_QTR  0x80400000UL  /* 0.75 */
#define MBF32_HALF_PI    0x81490FDBUL  /* pi/2 */
#define MBF32_MAX        0xFF7FFFFFUL  /* +1.7014118e+38 */

#define MBF64_ZERO       0x0000000000000000ULL
#define MBF64_HALF       0x8000000000000000ULL  /* 0.5 */
#define MBF64_ONE        0x8100000000000000ULL  /* 1.0 */
#define MBF64_TEN        0x8420000000000000ULL  /* 10.0 */
#define MBF64_TENTH      0x7D4CCCCCCCCCCCCDULL  /* 0.1 */
#define MBF64_MAX        0xFF7FFFFFFFFFFFFFULL

static inline int mbf32_is_zero(mbf32_t x) { return (x & MBF32_EXP_MASK) == 0; }
static inline int mbf32_is_neg(mbf32_t x) { return !mbf32_is_zero(x) && ((x & MBF32_SIGN_MASK) != 0); }
static inline mbf32_t mbf32_neg(mbf32_t x) { return mbf32_is_zero(x) ? 0UL : (x ^ MBF32_SIGN_MASK); }
static inline mbf32_t mbf32_abs(mbf32_t x) { return mbf32_is_zero(x) ? 0UL : (x & ~MBF32_SIGN_MASK); }

static inline int mbf64_is_zero(mbf64_t x) { return (x & MBF64_EXP_MASK) == 0; }
static inline int mbf64_is_neg(mbf64_t x) { return !mbf64_is_zero(x) && ((x & MBF64_SIGN_MASK) != 0); }
static inline mbf64_t mbf64_neg(mbf64_t x) { return mbf64_is_zero(x) ? 0ULL : (x ^ MBF64_SIGN_MASK); }
static inline mbf64_t mbf64_abs(mbf64_t x) { return mbf64_is_zero(x) ? 0ULL : (x & ~MBF64_SIGN_MASK); }

extern uint8_t mbf_overflow_flag;

mbf32_t  mbf32_add(mbf32_t a, mbf32_t b);
mbf32_t  mbf32_sub(mbf32_t a, mbf32_t b);
mbf32_t  mbf32_mul(mbf32_t a, mbf32_t b);
mbf32_t  mbf32_div(mbf32_t a, mbf32_t b);
int      mbf32_cmp(mbf32_t a, mbf32_t b);
mbf32_t  mbf32_from_i32(int32_t v);
mbf32_t  mbf32_from_u32(uint32_t v);
int32_t  mbf32_to_i32(mbf32_t x);
uint32_t mbf32_to_u32(mbf32_t x);

mbf64_t  mbf64_add(mbf64_t a, mbf64_t b);
mbf64_t  mbf64_sub(mbf64_t a, mbf64_t b);
mbf64_t  mbf64_mul(mbf64_t a, mbf64_t b);
mbf64_t  mbf64_div(mbf64_t a, mbf64_t b);
int      mbf64_cmp(mbf64_t a, mbf64_t b);
mbf64_t  mbf64_from_mbf32(mbf32_t x);
mbf32_t  mbf64_to_mbf32(mbf64_t x);
mbf64_t  mbf64_from_i32(int32_t v);
mbf64_t  mbf64_from_u32(uint32_t v);
int32_t  mbf64_to_i32(mbf64_t x);
uint32_t mbf64_to_u32(mbf64_t x);

#endif
