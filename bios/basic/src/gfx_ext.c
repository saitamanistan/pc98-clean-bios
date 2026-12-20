/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC's clipped graphics fallback, placed in the spare firmware bank. */
#include <stdint.h>
#include <stddef.h>
#include "mdl.h"
#include "basic_internal.h"
#include "cold_using.h"

#define ARRAY_SLOTS 24
#define ARRAY_DIMS 64
#define ARRAY_CELLS 2816
#define MAXVAR 32

void *__attribute__((section(".numeric_memcpy"), used))
memcpy(void *destination, const void *source, size_t length)
{
    unsigned char *out = (unsigned char *)destination;
    const unsigned char *in = (const unsigned char *)source;
    size_t i;
    for (i = 0; i < length; i++) out[i] = in[i];
    return destination;
}

int __attribute__((section(".numeric_store"), used))
mdl_numeric_store_double_ext(struct BasicNumericVariable __far *variables,
    mbf32_t __far *target, mbf32_t single_value,
    const mbf64_t __far *double_value, mbf32_t projection, int use_double)
{
    unsigned int i;
    for (i = 0; i < MAXVAR; i++) {
        if (&variables[i].v == target) {
            variables[i].double_value = use_double ? *double_value :
                                                      mbf64_from_mbf32(single_value);
            variables[i].v = projection;
            return 1;
        }
    }
    *(mbf64_t __far *)target = use_double ? *double_value :
                                          mbf64_from_mbf32(single_value);
    return 1;
}

#define NUMERIC_FORMAT_HELPER \
    __attribute__((section(".numeric_format_helpers"), noinline, used))

static unsigned int NUMERIC_FORMAT_HELPER
numeric_format_put(unsigned char __far *buffer,
                                      unsigned int length, int value)
{
    buffer[length++] = (unsigned char)value;
    return length;
}

static unsigned int NUMERIC_FORMAT_HELPER
numeric_format_unsigned(unsigned char __far *buffer,
    unsigned int length, unsigned int value)
{
    unsigned char digits[6];
    unsigned int count = 0;
    do { digits[count++] = (unsigned char)('0' + value % 10); value /= 10; }
    while (value && count < sizeof(digits));
    while (count) length = numeric_format_put(buffer, length, digits[--count]);
    return length;
}

static unsigned char numeric_format_digits[760];

static int NUMERIC_FORMAT_HELPER numeric_decimal_from_uint(unsigned int value)
{
    int length = 0;
    if (!value) { numeric_format_digits[0] = 0; return 1; }
    while (value) {
        numeric_format_digits[length++] = (unsigned char)(value % 10);
        value /= 10;
    }
    return length;
}

static int NUMERIC_FORMAT_HELPER numeric_decimal_mul_add(int length, unsigned int multiplier,
                                   unsigned int addend)
{
    unsigned int carry = addend;
    int i;
    for (i = 0; i < length; i++) {
        unsigned int current = (unsigned int)numeric_format_digits[i] *
                               multiplier + carry;
        numeric_format_digits[i] = (unsigned char)(current % 10);
        carry = current / 10;
    }
    while (carry) {
        numeric_format_digits[length++] = (unsigned char)(carry % 10);
        carry /= 10;
    }
    return length;
}

static unsigned int NUMERIC_FORMAT_HELPER
numeric_format_mbf(const unsigned char __far *bytes,
    int is_double, unsigned char __far *buffer)
{
    int precision = is_double ? 15 : 7;
    int sign, exponent, length, point, effective, decimal_exp, i;
    unsigned int out = 0;
    if (is_double) {
        if (bytes[7] == 0) { buffer[0] = '0'; buffer[1] = '#'; return 2; }
        sign = (bytes[6] & 0x80) != 0;
        length = numeric_decimal_from_uint((bytes[6] & 0x7f) | 0x80);
        for (i = 5; i >= 0; i--)
            length = numeric_decimal_mul_add(length, 256, bytes[i]);
        exponent = bytes[7] - 184;
    } else {
        if (bytes[3] == 0) { buffer[0] = '0'; buffer[1] = '!'; return 2; }
        sign = (bytes[2] & 0x80) != 0;
        length = numeric_decimal_from_uint((bytes[2] & 0x7f) | 0x80);
        length = numeric_decimal_mul_add(length, 256, bytes[1]);
        length = numeric_decimal_mul_add(length, 256, bytes[0]);
        exponent = bytes[3] - 152;
    }
    if (exponent >= 0) {
        for (i = 0; i < exponent; i++)
            length = numeric_decimal_mul_add(length, 2, 0);
        point = length;
    } else {
        for (i = 0; i < -exponent; i++)
            length = numeric_decimal_mul_add(length, 5, 0);
        point = length + exponent;
    }
    {
        int original = length;
        effective = original > precision ? precision : original;
        if (original > precision &&
            numeric_format_digits[original - precision - 1] >= 5) {
            int carry = 1;
            i = original - precision;
            while (carry && i < original) {
                int current = numeric_format_digits[i] + carry;
                numeric_format_digits[i] = (unsigned char)(current % 10);
                carry = current / 10;
                i++;
            }
            if (carry) {
                for (i = 0; i < original; i++) numeric_format_digits[i] = 0;
                numeric_format_digits[original - 1] = 1;
                point++;
            }
        }
        while (effective > 1 &&
               numeric_format_digits[original - effective] == 0) effective--;
        decimal_exp = point - 1;
        if (sign) buffer[out++] = '-';
        if (decimal_exp >= (is_double ? -15 : -4) && decimal_exp < precision) {
            if (point >= effective) {
                for (i = 0; i < effective; i++)
                    buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
                for (i = 0; i < point - effective; i++) buffer[out++] = '0';
            } else if (point > 0) {
                for (i = 0; i < point; i++)
                    buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
                buffer[out++] = '.';
                for (i = point; i < effective; i++)
                    buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
            } else {
                buffer[out++] = '.';
                for (i = 0; i < -point; i++) buffer[out++] = '0';
                for (i = 0; i < effective; i++)
                    buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
            }
            if (is_double) buffer[out++] = '#';
            return out;
        }
        buffer[out++] = '0' + numeric_format_digits[original - 1];
        if (effective > 1) {
            buffer[out++] = '.';
            for (i = 1; i < effective; i++)
                buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
        }
    }
    buffer[out++] = is_double ? 'D' : 'E';
    buffer[out++] = decimal_exp < 0 ? '-' : '+';
    if (decimal_exp < 0) decimal_exp = -decimal_exp;
    if (decimal_exp < 10) buffer[out++] = '0';
    return numeric_format_unsigned(buffer, out, (unsigned int)decimal_exp);
}

/* PRINT of a double value: 16 significant digits over the ROM's
   measured fixed window (decimal exponent -17..+15) with the 'D'
   exponent marker, the PRINT sign column, and a trailing blank
   (spec/basic/numeric-model.md, window probes 2026-12-07). */
unsigned int __attribute__((section(".numeric_format"), used, noinline))
mdl_numeric_format_double_ext(const mbf64_t __far *value,
                              unsigned char __far *buffer)
{
    uint64_t bits = *value;
    uint64_t mantissa;
    int sign, exponent, length, point, effective, original, decimal_exp, i;
    unsigned int out;
    sign = mbf64_is_neg(bits);
    if (mbf64_is_zero(bits)) {
        length = numeric_format_put(buffer, 0, sign ? '-' : ' ');
        length = numeric_format_put(buffer, length, '0');
        return numeric_format_put(buffer, length, ' ');
    }
    exponent = (int)((bits >> 56) & 0xFF) - 129 - 55;
    mantissa = (bits & MBF64_MANT_MASK) | MBF64_IMP_BIT;
    length = numeric_decimal_from_uint((unsigned int)(mantissa >> 48));
    for (i = 40; i >= 0; i -= 8)
        length = numeric_decimal_mul_add(length, 256,
            (unsigned int)((mantissa >> i) & 0xFF));
    if (exponent >= 0) {
        for (i = 0; i < exponent && length < 760; i++)
            length = numeric_decimal_mul_add(length, 2, 0);
        point = length;
    } else {
        for (i = 0; i < -exponent && length < 760; i++)
            length = numeric_decimal_mul_add(length, 5, 0);
        point = length + exponent;
    }
    original = length;
    effective = original > 16 ? 16 : original;
    if (original > 16 && numeric_format_digits[original - 17] >= 5) {
        int carry = 1;
        i = original - 16;
        while (carry && i < original) {
            int current = numeric_format_digits[i] + carry;
            numeric_format_digits[i] = (unsigned char)(current % 10);
            carry = current / 10;
            i++;
        }
        if (carry) {
            for (i = 0; i < original; i++) numeric_format_digits[i] = 0;
            numeric_format_digits[original - 1] = 1;
            point++;
        }
    }
    while (effective > 1 && numeric_format_digits[original - effective] == 0)
        effective--;
    decimal_exp = point - 1;
    out = (unsigned int)numeric_format_put(buffer, 0, sign ? '-' : ' ');
    if (decimal_exp >= -17 && decimal_exp <= 15) {
        if (point >= effective) {
            for (i = 0; i < effective; i++)
                buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1 - i]);
            for (i = 0; i < point - effective; i++) buffer[out++] = '0';
        } else if (point > 0) {
            for (i = 0; i < point; i++)
                buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1 - i]);
            buffer[out++] = '.';
            for (i = point; i < effective; i++)
                buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1 - i]);
        } else {
            buffer[out++] = '.';
            for (i = 0; i < -point; i++) buffer[out++] = '0';
            for (i = 0; i < effective; i++)
                buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1 - i]);
        }
        buffer[out++] = ' ';
        return out;
    }
    buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1]);
    if (effective > 1) {
        buffer[out++] = '.';
        for (i = 1; i < effective; i++)
            buffer[out++] = (unsigned char)('0' + numeric_format_digits[original - 1 - i]);
    }
    buffer[out++] = 'D';
    buffer[out++] = decimal_exp < 0 ? '-' : '+';
    if (decimal_exp < 0) decimal_exp = -decimal_exp;
    if (decimal_exp < 10) buffer[out++] = '0';
    out = numeric_format_unsigned(buffer, out, (unsigned int)decimal_exp);
    buffer[out++] = ' ';
    return out;
}

unsigned int __attribute__((section(".numeric_format"), used, noinline))
mdl_numeric_format_ext(const mbf32_t __far *value,
                       const unsigned char __far *mbf, int is_double,
                       unsigned char __far *buffer)
{
    if (mbf) return numeric_format_mbf(mbf, is_double, buffer);
    struct BasicColdSinglePrint request;
    request.value = value;
    request.buffer = buffer;
    return (unsigned int)mdl_bank_call(
        BASIC_NUM_SVC_SINGLE_PRINT,
        (void __far *)basic_near_far(&request));
}

#define NUMERIC_MATH_BODY \
    __attribute__((section(".numeric_math_body"), noinline, used))

static mbf32_t NUMERIC_MATH_BODY numeric_poly_odd(mbf32_t x, const mbf32_t *coeffs, uint8_t count)
{
    mbf32_t u = mbf32_mul(x, x);
    mbf32_t acc = coeffs[0];
    for (uint8_t i = 1; i < count; i++) {
        acc = mbf32_add(mbf32_mul(acc, u), coeffs[i]);
    }
    return mbf32_mul(acc, x);
}

static mbf32_t NUMERIC_MATH_BODY numeric_atanf(mbf32_t x)
{
    static const mbf32_t atn_coeffs[10] = {
        0x77DF569AUL, 0x7A2BCC77UL, 0x7BF85EB2UL, 0x7C699063UL, 0x7DAAE03DUL,
        0x7D5FD51AUL, 0x7E9203AFUL, 0x7E4CC77BUL, 0x7FAAAA96UL, 0x81000000UL
    };
    int neg = mbf32_is_neg(x);
    int recip = 0;
    if (neg) x = mbf32_neg(x);
    if (mbf32_cmp(x, MBF32_ONE) >= 0) {
        x = mbf32_div(MBF32_ONE, x);
        recip = 1;
    }
    mbf32_t y = numeric_poly_odd(x, atn_coeffs, 10);
    if (recip) y = mbf32_sub(MBF32_HALF_PI, y);
    return neg ? mbf32_neg(y) : y;
}

static mbf32_t NUMERIC_MATH_BODY numeric_sinf(mbf32_t x)
{
    static const mbf32_t sin_coeffs[6] = {
        0x84E53ACEUL, 0x8627FFF5UL, 0x87996846UL,
        0x872335E0UL, 0x86A55DE7UL, 0x83490FDAUL
    };
    static const mbf64_t inv_2pi = 0x7E22F9836E4E4415ULL;
    int neg = mbf32_is_neg(x);
    if (neg) x = mbf32_neg(x);
    mbf64_t turns = mbf64_mul(mbf64_from_mbf32(x), inv_2pi);
    if (mbf64_cmp(turns, mbf64_from_u32(2147483648UL)) < 0) {
        turns = mbf64_sub(turns, mbf64_from_i32(mbf64_to_i32(turns)));
    } else {
        turns = MBF64_ZERO;
    }
    mbf32_t f = mbf64_to_mbf32(turns);
    mbf32_t g;
    if (mbf32_cmp(f, MBF32_THREE_QTR) >= 0) {
        g = mbf32_sub(f, MBF32_ONE);
    } else if (mbf32_cmp(f, MBF32_QUARTER) >= 0) {
        g = mbf32_sub(MBF32_HALF, f);
    } else {
        g = f;
    }
    mbf32_t y = numeric_poly_odd(g, sin_coeffs, 6);
    return neg ? mbf32_neg(y) : y;
}

static mbf32_t NUMERIC_MATH_BODY numeric_log_series(mbf32_t z)
{
    mbf32_t z2 = mbf32_mul(z, z), term = z, sum = z, denominator = mbf32_from_i32(3);
    int i;
    for (i = 3; i <= 21; i += 2) {
        term = mbf32_mul(term, z2);
        sum = mbf32_add(sum, mbf32_div(term, denominator));
        denominator = mbf32_add(denominator, MBF32_TWO);
    }
    return sum;
}

static mbf32_t NUMERIC_MATH_BODY numeric_expf(mbf32_t x, int __far *error)
{
    static const mbf32_t exp_coeffs[7] = {
        0x7459887CUL, 0x772697E0UL, 0x7A1E1DC4UL, 0x7C63505EUL,
        0x7E75FE1AUL, 0x80317218UL, 0x81000000UL
    };
    mbf32_t s = mbf32_mul(x, 0x8138AA3BUL);
    uint8_t es = (uint8_t)(s >> 24);
    long n;
    mbf32_t fn, f, acc, scale;
    int i;
    if (es >= 0x88U) {
        if (mbf32_is_neg(s)) return s & 0x00FFFFFFUL;
        *error = BASIC_ERR_NUMERIC_OVERFLOW;
        return MBF32_ZERO;
    }
    if (es <= 0x68U) return MBF32_ONE;
    n = mbf32_to_i32(s);
    fn = mbf32_from_i32(n);
    if (mbf32_cmp(fn, s) > 0) {
        n--;
        fn = mbf32_from_i32(n);
    }
    if ((uint8_t)(n + 0x81) == 0) {
        *error = BASIC_ERR_NUMERIC_OVERFLOW;
        return MBF32_ZERO;
    }
    f = mbf32_sub(s, fn);
    acc = exp_coeffs[0];
    for (i = 1; i < 7; i++) {
        acc = mbf32_add(mbf32_mul(acc, f), exp_coeffs[i]);
    }
    scale = ((uint32_t)(uint8_t)(n + 0x81)) << 24;
    return mbf32_mul(acc, scale);
}

static mbf32_t NUMERIC_MATH_BODY numeric_logf(mbf32_t x, int __far *error)
{
    const mbf32_t ln2 = 0x80317218UL;
    mbf32_t z;
    mbf32_t center, log_center;
    int exponent;
    if (mbf32_cmp(x, MBF32_ZERO) <= 0) { *error = 1; return MBF32_ZERO; }
    exponent = (int)(x >> 24) - 128;
    x = (x & 0x007FFFFFUL) | MBF32_HALF;
    /* Range reduction for the atanh series. Each log_center is the
       rounded log2(center). See the black-box FFT boundary probes. */
    if (x >= 0x80700000UL) {
        center = 0x80263000UL; /* 2659/4096 */
        log_center = 0x809f92afUL;
    } else {
        center = 0x80540000UL; /* 53/64 */
        log_center = 0x7f8b4e03UL;
    }
    z = mbf32_div(mbf32_sub(x, center), mbf32_add(x, center));
    z = mbf32_div(mbf32_mul(MBF32_TWO, numeric_log_series(z)), ln2);
    return mbf32_mul(mbf32_add(mbf32_from_i32(exponent), mbf32_add(z, log_center)), ln2);
}

static mbf32_t NUMERIC_MATH_BODY numeric_general_power(mbf32_t x, mbf32_t y,
                                                         int __far *error)
{
    mbf32_t exponent;
    if (mbf32_cmp(x, MBF32_ZERO) <= 0) { *error = BASIC_ERR_ILLEGAL_FUNCTION; return MBF32_ZERO; }
    exponent = mbf32_mul(y, numeric_logf(x, error));
    if (*error) return MBF32_ZERO;
    return numeric_expf(exponent, error);
}

static mbf32_t NUMERIC_MATH_BODY numeric_sqrtf(mbf32_t x)
{
    int dummy = 0;
    if (mbf32_is_zero(x)) return MBF32_ZERO;
    return numeric_general_power(x, MBF32_HALF, &dummy);
}

static mbf32_t NUMERIC_MATH_BODY numeric_integer_power(mbf32_t x, mbf32_t y,
                                                         int __far *error)
{
    long exponent = mbf32_to_i32(y);
    mbf32_t result;
    if (exponent == 0) return MBF32_ONE;
    if (mbf32_is_zero(x)) {
        if (mbf32_is_neg(y)) { *error = 1; return MBF32_ZERO; }
        return MBF32_ZERO;
    }
    result = numeric_general_power(mbf32_abs(x), y, error);
    if (*error) return MBF32_ZERO;
    return (mbf32_is_neg(x) && (exponent & 1L)) ? mbf32_neg(result) : result;
}

mbf32_t __attribute__((section(".numeric_math_entry"), used, noinline))
mdl_numeric_math_ext(unsigned char operation, mbf32_t left, mbf32_t right,
                     int __far *error)
{
    (void)right;
    if (operation == 0) return numeric_atanf(left);
    if (operation == 1) return numeric_sinf(left);
    if (operation == 2) return numeric_logf(left, error);
    if (operation == 3) return numeric_expf(left, error);
    if (operation == 4) return numeric_sqrtf(left);
    if (operation == 5) return numeric_integer_power(left, right, error);
    if (operation == 6) return numeric_general_power(left, right, error);
    return MBF32_ZERO;
}

#define DOUBLE_EVAL __attribute__((section(".double_eval"), used))
struct BasicArrayMeta {
    char n0, n1, type;
    uint16_t name_hash;
    uint16_t base_seg;
    uint16_t para_count;
    uint32_t count;
    unsigned int rank;
    uint32_t dims[ARRAY_DIMS];
};
mbf32_t __far *mdl_basic_array_ref_ext(char a, char b, uint16_t name_hash,
    char type, uint32_t __far *indices, unsigned int rank,
    unsigned char __far *raw, uint16_t __far *heap_cur,
    uint16_t heap_end, int implicit_size);
struct NumericParser {
    const unsigned char __far *p;
    struct BasicNumericVariable __far *variables;
    const unsigned char __far *def_types;
    unsigned char __far *arrays;
    uint16_t __far *heap_cur;
    uint16_t heap_end;
    unsigned char array_base;
    int found_double;
    int error;
    basic_cvd_operand_fn cvd;
    int saw_cvd, evaluate_cvd;
};

static void DOUBLE_EVAL numeric_skip_space(struct NumericParser *parser)
{
    while (*parser->p >= 1 && *parser->p <= 10) parser->p++;
}

static mbf64_t DOUBLE_EVAL numeric_expression(struct NumericParser *parser);

static mbf64_t DOUBLE_EVAL numeric_from_integer(long integer)
{
    return mbf64_from_i32(integer);
}

static mbf64_t DOUBLE_EVAL numeric_mbf_single(const unsigned char __far **cursor)
{
    const unsigned char __far *p = *cursor;
    mbf32_t v = (mbf32_t)p[0] | ((mbf32_t)p[1] << 8) |
                ((mbf32_t)p[2] << 16) | ((mbf32_t)p[3] << 24);
    *cursor += 4;
    return mbf64_from_mbf32(v);
}

static mbf64_t DOUBLE_EVAL numeric_mbf_double(const unsigned char __far **cursor)
{
    const unsigned char __far *p = *cursor;
    mbf64_t v = 0;
    int i;
    if (p[7] != 0) {
        for (i = 7; i >= 0; i--) v = (v << 8) | p[i];
    }
    *cursor += 8;
    return v;
}

/* Walk the string operand without evaluating it. The numeric parser may
   decline a surrounding expression and hand it back to the caller. */
static int DOUBLE_EVAL numeric_skip_cvd_argument(struct NumericParser *parser)
{
    unsigned int depth = 1;
    while (*parser->p && *parser->p != ':') {
        unsigned char token = *parser->p++;
        if (token == '(') depth++;
        else if (token == ')' && --depth == 0) return 1;
        else if (token == '"') {
            while (*parser->p && *parser->p != '"') parser->p++;
            if (!*parser->p) return 0;
            parser->p++;
        } else if (token >= 'A' && token <= 'Z') {
            unsigned int count = *parser->p++;
            parser->p += count;
        } else if (token == 0x1d) parser->p += 4;
        else if (token == 0x1f) parser->p += 8;
        else if (token == 0x0f || token == 0xff) parser->p++;
        else if (token == 0x0b || token == 0x0c || token == 0x0e ||
                 token == 0x1c) parser->p += 2;
    }
    return 0;
}

mbf64_t mdl_val_double_ext(const unsigned char __far *data, unsigned int len,
                           int __far *is_double, int __far *overflow);

int basic_kanji_data_ext(int service, void __far *request);

static mbf64_t DOUBLE_EVAL numeric_primary(struct NumericParser *parser)
{
    unsigned char token;
    mbf64_t value;
    numeric_skip_space(parser);
    token = *parser->p;
    if (token == 0xff) {
        unsigned char fn = parser->p[1];
        if (fn == 0x9a && parser->cvd) {
            int valid;
            if (parser->error) return value;
            parser->p += 2;
            numeric_skip_space(parser);
            if (*parser->p++ != '(') { parser->p--; parser->error = -1; return value; }
            parser->saw_cvd = parser->found_double = 1;
            if (parser->evaluate_cvd) valid = parser->cvd(&parser->p, &value);
            else valid = numeric_skip_cvd_argument(parser);
            if (!valid) parser->error = -1;
            return value;
        }
        if (fn == 0xc0) {
            const unsigned char __far *saved = parser->p;
            const unsigned char __far *sstart;
            unsigned int slen = 0;
            int is_dbl = 0, ovf = 0;
            parser->p += 2;
            numeric_skip_space(parser);
            if (*parser->p == '(') {
                parser->p++;
                numeric_skip_space(parser);
                if (*parser->p == '"') {
                    parser->p++;
                    sstart = parser->p;
                    while (*parser->p && *parser->p != '"') {
                        parser->p++;
                        slen++;
                    }
                    if (*parser->p == '"') {
                        parser->p++;
                        numeric_skip_space(parser);
                        if (*parser->p == ')') {
                            parser->p++;
                            value = mdl_val_double_ext(sstart, slen,
                                                       (int __far *)&is_dbl,
                                                       (int __far *)&ovf);
                            if (ovf) { parser->error = -3; return value; }
                            if (is_dbl) parser->found_double = 1;
                            return value;
                        }
                    }
                }
            }
            parser->p = saved;
            parser->error = -1;
            return value;
        }
        if (fn == 0xbb || fn == 0x9b || fn == 0xbf || fn == 0x91 ||
            fn == 0xa0 || fn == 0xaa || fn == 0xba) {
            mbf32_t sarg, sres;
            uint8_t saved_double = (uint8_t)parser->found_double;
            parser->p += 2;
            numeric_skip_space(parser);
            if (*parser->p != '(') { parser->error = -1; return value; }
            parser->p++;
            parser->found_double = 0;
            value = numeric_expression(parser);
            if (parser->error) return value;
            numeric_skip_space(parser);
            if (*parser->p == ')') parser->p++;
            else { parser->error = 1; return value; }
            if (parser->found_double || !(fn & 1)) {
                struct BasicDblMathRequest req;
                if (parser->saw_cvd && !parser->evaluate_cvd) return value;
                req.fn = fn;
                req.err = (int8_t)parser->found_double;
                req.val = (mbf64_t __far *)&value;
                if (basic_kanji_data_ext(7, (void __far *)&req))
                    parser->error = req.err;
                return value;
            }
            sarg = mbf64_to_mbf32(value);
            if (fn == 0xbb) sres = numeric_sinf(sarg);
            else if (fn == 0x9b) sres = numeric_sinf(mbf32_add(sarg, MBF32_HALF_PI));
            else if (fn == 0xbf) {
                mbf32_t c = numeric_sinf(mbf32_add(sarg, MBF32_HALF_PI));
                if (mbf32_is_zero(c)) { parser->error = -1; return value; }
                sres = mbf32_div(numeric_sinf(sarg), c);
            } else sres = numeric_atanf(sarg);
            parser->found_double = saved_double;
            return mbf64_from_mbf32(sres);
        }
    }
    if (token == '(' || (token == 0xff && parser->p[1] == 0x97)) {
        int convert = token != '(';
        parser->p += convert ? 2 : 1;
        if (convert) {
            numeric_skip_space(parser);
            if (*parser->p != '(') { parser->error = -1; return MBF64_ZERO; }
            parser->p++;
        }
        value = numeric_expression(parser);
        if (parser->error) return value;
        numeric_skip_space(parser);
        if (*parser->p == ')') parser->p++;
        else parser->error = 1;
        if (convert) parser->found_double = 1;
        return value;
    }
    if (token == 0x1f) {
        parser->p++;
        parser->found_double = 1;
        return numeric_mbf_double(&parser->p);
    }
    if (token == 0x1d) {
        parser->p++;
        return numeric_mbf_single(&parser->p);
    }
    if (token >= 0x10 && token <= 0x1a) {
        parser->p++;
        return numeric_from_integer((long)(token - 0x10));
    }
    if (token == 0x0f) {
        parser->p++;
        return numeric_from_integer((long)*parser->p++);
    }
    if (token == 0x1c || token == 0x0b || token == 0x0c) {
        unsigned int raw;
        parser->p++;
        raw = (unsigned int)*parser->p++;
        raw |= (unsigned int)*parser->p++ << 8;
        return numeric_from_integer((long)(int)(short)raw);
    }
    if (token >= 'A' && token <= 'Z') {
        char a = (char)*parser->p++, b = 0, type = '!';
        unsigned int count = *parser->p++;
        uint16_t name_hash = 21661U;
        unsigned int i;
        for (i = 0; i < count; i++) {
            char c = (char)*parser->p++;
            if (i == 0) b = c;
            name_hash = (uint16_t)((name_hash ^ (unsigned char)c) * 16777U);
        }
        name_hash = (uint16_t)(name_hash ^ count);
        if (*parser->p == '%' || *parser->p == '!' ||
            *parser->p == '#' || *parser->p == '$')
            type = (char)*parser->p++;
        else if (parser->def_types) {
            char d = a >= 'a' && a <= 'z' ? (char)(a - 'a' + 'A') : a;
            if (d >= 'A' && d <= 'Z' && parser->def_types[d - 'A'])
                type = (char)parser->def_types[d - 'A'];
        }
        if (type == '#') parser->found_double = 1;
        if (*parser->p == '(') {
            uint32_t indices[ARRAY_DIMS];
            unsigned int rank = 0;
            mbf32_t __far *cell;
            if (type == '$' || !parser->arrays) { parser->error = -1; return value; }
            parser->p++;
            for (;;) {
                mbf64_t sub;
                long isub;
                numeric_skip_space(parser);
                sub = numeric_expression(parser);
                if (parser->error) return MBF64_ZERO;
                isub = mbf64_to_i32(sub);
                if (isub < parser->array_base || rank == ARRAY_DIMS) {
                    parser->error = -2;
                    return MBF64_ZERO;
                }
                indices[rank++] = (uint32_t)(isub - parser->array_base);
                numeric_skip_space(parser);
                if (*parser->p == ')') { parser->p++; break; }
                if (*parser->p != ',') { parser->error = -1; return MBF64_ZERO; }
                parser->p++;
            }
            cell = mdl_basic_array_ref_ext(a, b, name_hash, type, indices, rank,
                parser->arrays, parser->heap_cur, parser->heap_end,
                11 - parser->array_base);
            if (!cell) { parser->error = -2; return MBF64_ZERO; }
            if (type == '#') return *(const mbf64_t __far *)cell;
            if (type == '%') return mbf64_from_mbf32(mbf32_from_i32(*(const short __far *)cell));
            return mbf64_from_mbf32(*cell);
        }
        if (type == '$') { parser->error = -1; return MBF64_ZERO; }
        for (i = 0; i < MAXVAR; i++) {
            if (parser->variables[i].n0 == a && parser->variables[i].n1 == b &&
                parser->variables[i].type == type)
                return type == '#' ? parser->variables[i].double_value :
                                     mbf64_from_mbf32(parser->variables[i].v);
        }
        return MBF64_ZERO;
    }
    parser->error = -1;
    return MBF64_ZERO;
}

static mbf64_t DOUBLE_EVAL numeric_power(struct NumericParser *parser)
{
    mbf64_t value = numeric_primary(parser);
    for (;;) {
        unsigned int count, i;
        mbf64_t exponent, base = value;
        numeric_skip_space(parser);
        if (*parser->p != 0xf7) return value;
        parser->p++;
        numeric_skip_space(parser);
        exponent = numeric_primary(parser);
        if (parser->saw_cvd && !parser->evaluate_cvd) continue;
        long iexp = mbf64_to_i32(exponent);
        if (mbf64_cmp(exponent, MBF64_ZERO) < 0 ||
            mbf64_cmp(exponent, 0x877E000000000000ULL) > 0 ||
            mbf64_cmp(exponent, mbf64_from_i32(iexp)) != 0) {
            parser->error = -1;
            return MBF64_ZERO;
        }
        count = (unsigned int)iexp;
        value = MBF64_ONE;
        for (i = 0; i < count; i++) value = mbf64_mul(value, base);
    }
}

static mbf64_t DOUBLE_EVAL numeric_factor(struct NumericParser *parser)
{
    numeric_skip_space(parser);
    if (*parser->p == 0xf4) { parser->p++; return mbf64_neg(numeric_factor(parser)); }
    if (*parser->p == 0xf3) { parser->p++; return numeric_factor(parser); }
    return numeric_power(parser);
}

static mbf64_t DOUBLE_EVAL numeric_term(struct NumericParser *parser)
{
    mbf64_t value = numeric_factor(parser);
    for (;;) {
        unsigned char op;
        mbf64_t right;
        numeric_skip_space(parser);
        op = *parser->p;
        if (op != 0xf5 && op != 0xf6) return value;
        parser->p++;
        right = numeric_factor(parser);
        if (parser->saw_cvd && !parser->evaluate_cvd) continue;
        if (op == 0xf5) value = mbf64_mul(value, right);
        else {
            if (mbf64_is_zero(right)) { parser->error = -1; return MBF64_ZERO; }
            value = mbf64_div(value, right);
        }
    }
}

static mbf64_t DOUBLE_EVAL numeric_sum(struct NumericParser *parser)
{
    mbf64_t value = numeric_term(parser);
    for (;;) {
        unsigned char op;
        mbf64_t right;
        numeric_skip_space(parser);
        op = *parser->p;
        if (op != 0xf3 && op != 0xf4) return value;
        parser->p++;
        right = numeric_term(parser);
        value = op == 0xf3 ? mbf64_add(value, right) : mbf64_sub(value, right);
    }
}

static int relation_parse(const unsigned char __far *start,
                          unsigned int *consumed);

static mbf64_t DOUBLE_EVAL numeric_expression(struct NumericParser *parser)
{
    unsigned int consumed = 0;
    int relation;
    mbf64_t value = numeric_sum(parser);
    numeric_skip_space(parser);
    relation = relation_parse(parser->p, &consumed);
    if (relation > 0) {
        mbf64_t right;
        int cmp;
        const mbf64_t neg_one = 0x8180000000000000ULL;
        parser->p += consumed;
        right = numeric_sum(parser);
        cmp = mbf64_cmp(value, right);
        if (relation == 1) return cmp == 0 ? neg_one : MBF64_ZERO;
        if (relation == 2) return cmp < 0 ? neg_one : MBF64_ZERO;
        if (relation == 3) return cmp > 0 ? neg_one : MBF64_ZERO;
        if (relation == 4) return cmp <= 0 ? neg_one : MBF64_ZERO;
        if (relation == 5) return cmp >= 0 ? neg_one : MBF64_ZERO;
        return cmp != 0 ? neg_one : MBF64_ZERO;
    }
    return value;
}

int __attribute__((section(".double_api"), used))
mdl_numeric_eval_ext(unsigned char __far *tokens,
    struct BasicNumericVariable __far *variables, mbf64_t __far *double_result,
    mbf32_t __far *single_result, const unsigned char __far *def_types,
    unsigned int *consumed, basic_cvd_operand_fn cvd,
    unsigned char __far *arrays, uint16_t __far *heap_cur,
    uint16_t heap_end, unsigned char array_base)
{
    struct NumericParser parser;
    mbf64_t result;
    const unsigned char __far *scan = tokens;
    int has_double = 0;
    unsigned int depth = 0;
    for (;;) {
        unsigned char c = *scan;
        if (!c || c == ':' || c == ';' || (!depth && (c == ',' || c == ')'))) break;
        if (c == '(') depth++;
        if (c == ')') depth--;
        if (c == 0x1f || c == '#') { has_double = 1; break; }
        if (c == 0x1d) { scan += 5; continue; }
        if (c == 0x0e || c == 0x0b || c == 0x0c || c == 0x1c) { scan += 3; continue; }
        if (c == 0x0f) { scan += 2; continue; }
        if (c == 0xff) { has_double = 1; break; }
        if (c == '"') {
            scan++;
            while (*scan && *scan != '"') scan++;
            if (*scan == '"') scan++;
            continue;
        }
        scan++;
    }
    if (!has_double) {
        int i;
        struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)arrays;
        for (i = 0; i < MAXVAR && variables[i].n0; i++) {
            if (variables[i].type == '#') { has_double = 1; break; }
        }
        if (!has_double && m) {
            for (i = 0; i < ARRAY_SLOTS && m[i].n0; i++) {
                if (m[i].type == '#') { has_double = 1; break; }
            }
        }
        if (!has_double) return 0;
    }
    parser.p = tokens;
    parser.variables = variables;
    parser.def_types = def_types;
    parser.arrays = arrays;
    parser.heap_cur = heap_cur;
    parser.heap_end = heap_end;
    parser.array_base = array_base;
    parser.found_double = 0;
    parser.error = 0;
    parser.cvd = cvd;
    parser.saw_cvd = parser.evaluate_cvd = 0;
    mbf_overflow_flag = 0;
    result = numeric_expression(&parser);
    if (mbf_overflow_flag) { mbf_overflow_flag = 0; return -3; }
    if (parser.error) return parser.error;
    numeric_skip_space(&parser);
    if (*parser.p != 0 && *parser.p != ':' && *parser.p != ';' &&
        *parser.p != ',' && *parser.p != ')') return 0;
    if (!parser.found_double) return 0;
    if (parser.saw_cvd) {
        parser.p = tokens;
        parser.evaluate_cvd = 1;
        mbf_overflow_flag = 0;
        result = numeric_expression(&parser);
        if (mbf_overflow_flag) { mbf_overflow_flag = 0; return -3; }
        if (parser.error) return parser.error < -1 ? parser.error : -2;
        numeric_skip_space(&parser);
    }
    *double_result = result;
    *single_result = mbf64_to_mbf32(result);
    mbf_overflow_flag = 0;
    *consumed = (unsigned int)(parser.p - tokens);
    return 1;
}

unsigned char __far *__attribute__((section(".control_scan"), used))
mdl_basic_control_scan(const unsigned char __far *rec,
                       unsigned char __far *from,
                       const unsigned char __far **end_rec, int for_loop)
{
    struct BasicControlScanReq req;
    req.rec = rec;
    req.from = from;
    req.end_rec = end_rec;
    req.for_loop = for_loop;
    req.result = 0;
    mdl_bank_call(BASIC_NUM_SVC_CONTROL_SCAN,
                  (void __far *)basic_near_far(&req));
    return req.result;
}

#ifdef __WATCOMC__
void ow_cold_array_ref(uint16_t addr);
#pragma aux ow_cold_array_ref = "db 9Ah, 30h, 40h, 00h, 0F8h" \
    parm [ax] modify [ax bx cx dx si di];
#endif

mbf32_t __far *__attribute__((section(".text.array_ref"), used))
mdl_basic_array_ref_ext(char a, char b, uint16_t name_hash, char type,
    uint32_t __far *indices, unsigned int rank,
    unsigned char __far *raw, uint16_t __far *heap_cur,
    uint16_t heap_end, int implicit_size)
{
    struct BasicArrayRefReq req;
    uint16_t address = (uint16_t)(unsigned long)&req;
    req.a = a; req.b = b; req.name_hash = name_hash; req.type = type;
    req.indices = indices; req.rank = rank; req.raw = raw;
    req.heap_cur = heap_cur; req.heap_end = heap_end;
    req.implicit_size = implicit_size; req.result = 0;
#ifdef __WATCOMC__
    ow_cold_array_ref(address);
#else
    __asm__ volatile ("lcall $0xf800, $0x4030"
                      : "+a" (address) : : "bx", "cx", "dx", "si", "di", "cc", "memory");
#endif
    return req.result;
}

#ifdef __WATCOMC__
void gfx_outb(uint16_t port, uint8_t val);
#pragma aux gfx_outb = "out dx, al" parm [dx] [al] modify exact [];
void com_outb(uint16_t port, uint8_t val);
#pragma aux com_outb = "out dx, al" parm [dx] [al] modify exact [];
uint8_t com_inb(uint16_t port);
#pragma aux com_inb = "in al, dx" parm [dx] value [al] modify exact [ax];
void ow_cold_gfx_draw(uint16_t ax);
#pragma aux ow_cold_gfx_draw = "db 9Ah, 24h, 40h, 00h, 0F8h" parm [ax] modify [bx cx dx];
uint16_t ow_pushf_cli(void);
#pragma aux ow_pushf_cli = "pushf" "pop ax" "cli" value [ax] modify exact [ax];
void ow_popf(uint16_t flags);
#pragma aux ow_popf = "push ax" "popf" parm [ax] modify exact [];
int ow_gate_3000(int service, void __far *req);
#pragma aux ow_gate_3000 = "db 9Ah, 00h, 30h, 00h, 0F8h" parm [ax] [cx dx] value [ax] modify [bx cx dx];
#else
static inline void gfx_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}
#endif

static inline void grcg_begin(uint8_t mode, uint8_t colour)
{
    gfx_outb(0x7c, mode);
    gfx_outb(0x7e, (colour & 1) ? 0xff : 0x00);
    gfx_outb(0x7e, (colour & 2) ? 0xff : 0x00);
    gfx_outb(0x7e, (colour & 4) ? 0xff : 0x00);
    gfx_outb(0x7e, 0x00);
}

static const char fkey_bar_labels[61] =
    "load \"auto  go to list  run\r  save \"key   print edit .cont\r ";

int __attribute__((section(".text.console_ext"), used))
mdl_console_ext(int op)
{
    volatile uint16_t __far *chars =
        (volatile uint16_t __far *)0xa0000000UL;
    volatile uint8_t __far *attrs =
        (volatile uint8_t __far *)0xa0002000UL;
    const char *labels = fkey_bar_labels;
    int i, j;

    if (op >= 2) return (uint8_t)labels[op - 2];
    if (op == 0) {
        uint16_t base = 24 * 80;
        for (i = 0; i < 10; i++) {
            int col = i * 7 + (i >= 5 ? 7 : 4);
            for (j = 0; j < 6; j++) {
                chars[base + col + j] = (uint8_t)labels[i * 6 + j];
                attrs[(base + col + j) * 2] = 0xe5;
            }
        }
        return 0;
    }
    for (i = 0; i < 23 * 80; i++) {
        chars[i] = chars[i + 80];
        attrs[i * 2] = attrs[(i + 80) * 2];
    }
    for (i = 23 * 80; i < 24 * 80; i++) {
        chars[i] = ' ';
        attrs[i * 2] = 0xe1;
    }
    return 0;
}

#ifndef __WATCOMC__
static inline void com_outb(uint16_t port, uint8_t val)
{
    __asm__ volatile ("outb %0, %1" : : "a" (val), "Nd" (port));
}

static inline uint8_t com_inb(uint16_t port)
{
    uint8_t val;
    __asm__ volatile ("inb %1, %0" : "=a" (val) : "Nd" (port));
    return val;
}
#endif

/* Serial line reader for LOAD "COM1:":
 * op=0: open COM1: (8251A on 30h/32h + PIT CH2), return 0 on success, -1 if not COM1:
 * op=1: read one line into DS:buf (max 127 chars), return len or -1 on EOF/1Ah
 * op=2: close COM1: */
int __attribute__((section(".text.com_load_ext"), used))
mdl_com_load_ext(int op, char *buf)
{
    if (op == 0) {
        if ((buf[0] | 0x20) != 'c' || (buf[1] | 0x20) != 'o' ||
            (buf[2] | 0x20) != 'm' ||
            !(buf[3] == ':' || (buf[3] == '1' && buf[4] == ':')))
            return -1;
        com_outb(0x77, 0xB6);
        com_outb(0x75, 0x10); com_outb(0x75, 0x00);
        com_outb(0x32, 0x00); com_outb(0x32, 0x00);
        com_outb(0x32, 0x00); com_outb(0x32, 0x40);
        com_outb(0x32, 0x4E); com_outb(0x32, 0x37);
        return 0;
    }
    if (op == 2) {
        com_outb(0x32, 0x00);
        return 0;
    }
    {
        int n = 0;
        for (;;) {
            uint8_t ch;
            while ((com_inb(0x32) & 0x02) == 0) {
                if (mdl_check_break()) {
                    buf[0] = 0;
                    return -2;
                }
            }
            ch = com_inb(0x30);
            if (ch == 0x1a) {
                buf[n] = 0;
                return n > 0 ? n : -1;
            }
            if (ch == '\r' || ch == '\n') {
                buf[n] = 0;
                return n;
            }
            if (n < 127) buf[n++] = (char)ch;
        }
    }
}

void __attribute__((section(".text.entry")))
mdl_gfx_draw_ext(int x1, int y1, int x2, int y2, int colour,
                 int rectangle, unsigned int pattern,
                 int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    struct BasicDrawRequest req;
    uint16_t ax;
    req.x1 = (int16_t)x1; req.y1 = (int16_t)y1;
    req.x2 = (int16_t)x2; req.y2 = (int16_t)y2;
    req.colour = (int16_t)colour;
    req.rectangle = (int16_t)rectangle;
    req.pattern = (uint16_t)pattern;
    req.clip_x1 = (int16_t)clip_x1; req.clip_y1 = (int16_t)clip_y1;
    req.clip_x2 = (int16_t)clip_x2; req.clip_y2 = (int16_t)clip_y2;
    ax = (uint16_t)(unsigned long)&req;
#ifdef __WATCOMC__
    ow_cold_gfx_draw(ax);
#else
    __asm__ volatile ("lcall $0xf800, $0x4024"
                      : "+a" (ax) : : "bx", "cx", "dx", "cc", "memory");
#endif
}

int __attribute__((section(".text.paint_engine"), used))
mdl_paint_fill_ext(struct mdl_paint_request __far *r)
{
    uint16_t __far *stack_x = r->workspace;
    uint16_t __far *stack_y = stack_x + 1024;
    int target, sp = 0;
    if (r->sx < r->left || r->sx > r->right ||
        r->sy < r->top || r->sy > r->bottom) return 1;
    target = r->read_pixel(r->sx, r->sy);
    if (target == r->border || target == r->fill) return 0;
    stack_x[sp] = (uint16_t)r->sx;
    stack_y[sp++] = (uint16_t)r->sy;
    while (sp) {
        int px = stack_x[--sp], py = stack_y[sp];
        int a, b, yy, xx;
        if (r->read_pixel(px, py) != target) continue;
        a = px; b = px;
        while (a > r->left && r->read_pixel(a - 1, py) == target) a--;
        while (b < r->right && r->read_pixel(b + 1, py) == target) b++;
        for (xx = a; xx <= b; xx++) r->write_pixel(xx, py, r->fill);
        for (yy = py - 1; yy <= py + 1; yy += 2) {
            int in_run = 0;
            if (yy < r->top || yy > r->bottom) continue;
            for (xx = a; xx <= b; xx++) {
                if (r->read_pixel(xx, yy) == target) {
                    if (!in_run && sp < 1024) {
                        stack_x[sp] = (uint16_t)xx;
                        stack_y[sp++] = (uint16_t)yy;
                    }
                    in_run = 1;
                } else in_run = 0;
            }
        }
    }
    return 0;
}

static int __attribute__((section(".text.fill_engine")))
grcg_fill_rect_raw(int x1, int y1, int x2, int y2, int colour)
{
    int y, b, first, last;
    uint8_t lmask, rmask;
    if (x1 < 0) x1 = 0;
    if (y1 < 0) y1 = 0;
    if (x2 > 639) x2 = 639;
    if (y2 > 399) y2 = 399;
    if (x1 > x2 || y1 > y2) return 0;
    first = x1 >> 3;
    last = x2 >> 3;
    lmask = (uint8_t)(0xffU >> (x1 & 7));
    rmask = (uint8_t)(0xffU << (7 - (x2 & 7)));
    grcg_begin(0xc8, (uint8_t)colour);
    for (y = y1; y <= y2; y++) {
        uint16_t row = (uint16_t)y * 80U;
        for (b = first; b <= last; b++) {
            uint8_t mask = 0xffU;
            if (b == first) mask &= lmask;
            if (b == last) mask &= rmask;
            *(volatile uint8_t __far *)
                (((uint32_t)0xa800U << 16) | (uint16_t)(row + b)) = mask;
        }
    }
    gfx_outb(0x7c, 0x00);
    return 0;
}

int __attribute__((section(".text.fill_engine"), used))
mdl_fill_rect_ext(struct mdl_fill_request __far *r)
{
    int left = r->x1 < r->x2 ? r->x1 : r->x2;
    int right = r->x1 > r->x2 ? r->x1 : r->x2;
    int top = r->y1 < r->y2 ? r->y1 : r->y2;
    int bottom = r->y1 > r->y2 ? r->y1 : r->y2;
    left++; right--; top++; bottom--;
    if (left < r->clip_left) left = r->clip_left;
    if (right > r->clip_right) right = r->clip_right;
    if (top < r->clip_top) top = r->clip_top;
    if (bottom > r->clip_bottom) bottom = r->clip_bottom;
    return grcg_fill_rect_raw(left, top, right, bottom, (int)r->colour);
}

int __attribute__((section(".text.fill_engine"), used))
mdl_fill_area_ext(struct mdl_fill_request __far *r)
{
    int left = r->x1 < r->x2 ? r->x1 : r->x2;
    int right = r->x1 > r->x2 ? r->x1 : r->x2;
    int top = r->y1 < r->y2 ? r->y1 : r->y2;
    int bottom = r->y1 > r->y2 ? r->y1 : r->y2;
    return grcg_fill_rect_raw(left, top, right, bottom, (int)r->colour);
}

int __attribute__((section(".text.clear_engine"), used))
mdl_clear_rect_ext(struct mdl_clear_request __far *r)
{
    int x1 = r->x1, y1 = r->y1, x2 = r->x2, y2 = r->y2;
    if (r->inset_border) { x1++; y1++; x2--; y2--; }
    return grcg_fill_rect_raw(x1, y1, x2, y2, 0);
}

mbf32_t __attribute__((section(".text.rnd_entry"), used))
mdl_basic_rnd_ext(uint16_t __far *state, mbf32_t __far *last,
                  int command, mbf32_t argument)
{
    if (command == 2) {
        *state = 1;
        *last = MBF32_ZERO;
        return MBF32_ZERO;
    }
    if (command == 1) {
        *state = (uint16_t)(int)mbf32_to_i32(argument);
        *last = MBF32_ZERO;
        return MBF32_ZERO;
    }
    if (mbf32_is_neg(argument)) {
        *state = (uint16_t)(-(int)mbf32_to_i32(argument));
        *last = MBF32_ZERO;
    }
    if (mbf32_is_zero(argument)) return *last;
    *state = (uint16_t)(*state * 25173U + 13849U);
    *last = mbf32_div(mbf32_from_u32(*state), 0x91000000UL);
    return *last;
}

static const unsigned char __far *relation_space(const unsigned char __far *p)
{
    while (*p >= 1 && *p <= 10) p++;
    return p;
}

static int relation_parse(const unsigned char __far *start,
                          unsigned int *consumed)
{
    const unsigned char __far *p = relation_space(start);
    int relation, second;
    if (*p == 0xf0) relation = 3;
    else if (*p == 0xf1) relation = 1;
    else if (*p == 0xf2) relation = 2;
    else { *consumed = 0; return 0; }
    p++; p = relation_space(p); second = *p;
    if (second >= 0xf0 && second <= 0xf2) {
        p++;
        if (relation == 2 && second == 0xf1) relation = 4;
        else if ((relation == 2 && second == 0xf0) ||
                 (relation == 3 && second == 0xf2)) relation = 6;
        else if (relation == 3 && second == 0xf1) relation = 5;
        else if (relation == 1 && second == 0xf2) relation = 4;
        else if (relation == 1 && second == 0xf0) relation = 5;
        else return -1;
    }
    *consumed = (unsigned int)(p - start);
    return relation;
}

int __attribute__((section(".text.strcmp_entry"), used))
mdl_basic_strrel_ext(const unsigned char __far *start,
                     unsigned int *consumed)
{
    const unsigned char __far *p = start;
    const unsigned char __far *left;
    const unsigned char __far *right;
    unsigned int left_len = 0, right_len = 0, i;
    int relation, order = 0;
    if (*p != '"') { *consumed = 0; return 0; }
    p++; left = p;
    while (*p && *p != '"') { p++; left_len++; }
    if (*p != '"') { *consumed = 0; return 0; }
    relation = relation_parse(p + 1, consumed);
    if (!relation) { *consumed = 0; return 0; }
    if (relation < 0) return -1;
    p += 1 + *consumed;
    p = relation_space(p);
    if (*p != '"') return -1;
    right = ++p;
    while (*p && *p != '"') { p++; right_len++; }
    if (*p != '"') return -1;
    p++;
    for (i = 0; i < left_len && i < right_len; i++) {
        if (left[i] < right[i]) { order = -1; break; }
        if (left[i] > right[i]) { order = 1; break; }
    }
    if (!order && left_len < right_len) order = -1;
    if (!order && left_len > right_len) order = 1;
    *consumed = (unsigned int)(p - start);
    if (relation == 1) return order == 0 ? 2 : 1;
    if (relation == 2) return order < 0 ? 2 : 1;
    if (relation == 3) return order > 0 ? 2 : 1;
    if (relation == 4) return order <= 0 ? 2 : 1;
    if (relation == 5) return order >= 0 ? 2 : 1;
    return order != 0 ? 2 : 1;
}


unsigned int __attribute__((section(".text.radix_str"), used))
mdl_radix_str_ext(int is_hex, mbf32_t x, unsigned char __far *out)
{
    struct BasicRadixReq req;
    req.is_hex = is_hex;
    req.x = x;
    req.out = out;
    req.result = 0;
    mdl_bank_call(BASIC_NUM_SVC_RADIX, (void __far *)basic_near_far(&req));
    return req.result;
}

int __attribute__((section(".text.gfx_map"), used))
mdl_gfx_map_coord_ext(int value, int low, int high, int screen_low,
                      int screen_high)
{
    long numerator = (long)(value - low) * (screen_high - screen_low);
    unsigned long denominator = (unsigned long)(high - low);
    int neg = numerator < 0;
    unsigned long unum = neg ? (unsigned long)(-numerator) : (unsigned long)numerator;
    int q = (int)(unum / denominator);
    return screen_low + (neg ? -q : q);
}

static mbf32_t __attribute__((section(".text.val_radix"), noinline))
val_radix_ext(const unsigned char __far *data, unsigned int len,
              unsigned int i, int sign, unsigned int base)
{
    unsigned long n = 0;
    int seen = 0;
    while (i < len) {
        unsigned char c = data[i++];
        unsigned int d;
        if (c == ' ' || c == '\t') continue;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else break;
        if (d >= base) break;
        n = n * base + d;
        seen = 1;
    }
    return seen ? mbf32_from_i32(sign * (long)n) : MBF32_ZERO;
}

static mbf64_t __attribute__((section(".text.val_radix"), noinline))
val_apply_exp64(mbf64_t value, int expsign, int exppower, int sign)
{
    if (mbf64_is_zero(value)) return MBF64_ZERO;
    if (exppower > 100) {
        if (expsign > 0) mbf_overflow_flag = 1;
        return MBF64_ZERO;
    }
    while (exppower > 0) {
        value = expsign > 0 ? mbf64_mul(value, MBF64_TEN) : mbf64_div(value, MBF64_TEN);
        if (mbf_overflow_flag) return MBF64_ZERO;
        exppower--;
    }
    return sign < 0 ? mbf64_neg(value) : value;
}

static int __attribute__((section(".text.val_radix"), noinline))
val_parse_exp(const unsigned char __far *data, unsigned int len,
              unsigned int i, int *expsign, int *exppower)
{
    int esign = 1, exp = 0;
    unsigned int j = i + 1;
    if (j < len && (data[j] == '+' || data[j] == '-')) {
        if (data[j++] == '-') esign = -1;
    }
    while (j < len && data[j] >= '0' && data[j] <= '9') {
        if (exp < 1000) exp = exp * 10 + data[j] - '0';
        j++;
    }
    if (j == i + 1 || (j == i + 2 &&
        (data[i + 1] == '+' || data[i + 1] == '-'))) return 0;
    *exppower = exp;
    *expsign = esign;
    return 1;
}

mbf64_t __attribute__((section(".text.val_ext"), used))
mdl_val_double_ext(const unsigned char __far *data, unsigned int len,
                   int __far *is_double, int __far *overflow)
{
    unsigned int i = 0;
    int sign = 1, seen = 0, decimal = 0, expsign = 1, exppower = 0;
    int sig_digits = 0, nonzero_seen = 0, saw_d = 0;
    mbf64_t value = MBF64_ZERO, scale = MBF64_ONE;
    *is_double = 0;
    *overflow = 0;
    mbf_overflow_flag = 0;
    while (i < len && (data[i] == ' ' || data[i] == '\t')) i++;
    if (i < len && (data[i] == '+' || data[i] == '-')) {
        if (data[i++] == '-') sign = -1;
    }
    if (i < len && data[i] == '&') {
        unsigned int base = 0;
        i++;
        if (i < len && (data[i] == 'H' || data[i] == 'h')) { base = 16; i++; }
        else if (i < len && (data[i] == 'O' || data[i] == 'o')) { base = 8; i++; }
        if (base) return mbf64_from_mbf32(val_radix_ext(data, len, i, sign, base));
    }
    for (; i < len; i++) {
        unsigned char c = data[i];
        if (c == ' ' || c == '\t') continue;
        if (c >= '0' && c <= '9') {
            if (c != '0') nonzero_seen = 1;
            if (nonzero_seen) sig_digits++;
            if (!decimal) {
                value = mbf64_add(mbf64_mul(value, MBF64_TEN), mbf64_from_u32(c - '0'));
            } else {
                scale = mbf64_mul(scale, MBF64_TEN);
                value = mbf64_add(value, mbf64_div(mbf64_from_u32(c - '0'), scale));
            }
            seen = 1;
        } else if (c == '.' && !decimal) decimal = 1;
        else if ((c == 'E' || c == 'e' || c == 'D' || c == 'd') && seen) {
            if (c == 'D' || c == 'd') saw_d = 1;
            val_parse_exp(data, len, i, &expsign, &exppower);
            break;
        } else break;
    }
    if (!seen) return MBF64_ZERO;
    if (saw_d || sig_digits > 7) *is_double = 1;
    value = val_apply_exp64(value, expsign, exppower, sign);
    if (mbf_overflow_flag) {
        mbf_overflow_flag = 0;
        *overflow = 1;
        return MBF64_ZERO;
    }
    return value;
}

mbf32_t __attribute__((section(".text.val_ext"), used))
mdl_val_ext(const unsigned char __far *data, unsigned int len)
{
    int is_dbl = 0, ovf = 0;
    mbf64_t v = mdl_val_double_ext(data, len,
                                   (int __far *)&is_dbl, (int __far *)&ovf);
    mbf32_t res = mbf64_to_mbf32(v);
    mbf_overflow_flag = 0;
    return res;
}

mbf32_t __attribute__((section(".text.mbf_ext"), used))
mdl_mbf_ext(int op, mbf32_t x, unsigned char __far *p)
{
    if (op == 0) {
        if (mbf32_is_zero(x)) x = 0UL;
        p[0] = (unsigned char)x;
        p[1] = (unsigned char)(x >> 8);
        p[2] = (unsigned char)(x >> 16);
        p[3] = (unsigned char)(x >> 24);
        return MBF32_ZERO;
    }
    if (op == 1) {
        if (p[3] == 0) return MBF32_ZERO;
        return (mbf32_t)p[0] | ((mbf32_t)p[1] << 8) |
               ((mbf32_t)p[2] << 16) | ((mbf32_t)p[3] << 24);
    }
    {
        mbf64_t d = 0;
        int i;
        if (p[7] == 0) return MBF32_ZERO;
        for (i = 7; i >= 0; i--) d = (d << 8) | p[i];
        return mbf64_to_mbf32(d);
    }
}

int __attribute__((section(".text.input_parse"), used))
mdl_parse_input_values_ext(const unsigned char __far *input_text,
                           unsigned int length, mbf32_t __far *values,
                           unsigned int count)
{
    struct BasicInputParseReq req;
    req.input_text = input_text;
    req.length = length;
    req.values = values;
    req.count = count;
    req.result = -1;
    mdl_bank_call(BASIC_NUM_SVC_INPUT_PARSE,
                  (void __far *)basic_near_far(&req));
    return req.result;
}

/* ---- kanji / DATA gate ----
 * The K-function scanner and the DATA item scanner live in
 * the bank-2 extension module (basic/src/kanji_ext.c); this
 * gate keeps the fixed entry and the service contract
 * (service 0: BasicKanjiRequest, service 1:
 * BasicDataRequest) and forwards through the bank pager.
 * One part of the DATA contract stays resident: a
 * fractional datum's value is VAL's double-precision
 * parse, which belongs to the numeric evaluator, so the
 * module flags it (val_pending) and the number is
 * completed here on the way back. */
mbf32_t mdl_val_ext(const unsigned char __far *data, unsigned int len);

typedef int __far (*basic_kanji_gate_fn)(int, void __far *);

static int kanji_bank_call(int service, void __far *request)
{
    basic_kanji_gate_fn gate =
        (basic_kanji_gate_fn)(void __far *)0xF8003000UL;
    int result;
    /* Page bank 2 into the F8000h window (port 043Fh bank
       select: value 0xE0 | bank << 1), call the module
       gate, then page bank 7 back.  Interrupts stay masked
       across the call: while bank 2 is paged in, the
       F8000h window does not show bank 7 (the BIOS and the
       cold gates), so the module services must be short
       and must not wait -- the two scanners are pure
       computations over far pointers.  In the CPU
       harness flat model the port writes are inert and
       the module image is pre-mapped at F8000h. */
#ifdef __WATCOMC__
    {
        uint16_t fl = ow_pushf_cli();
        gfx_outb(0x043f, 0xe4);
        result = ow_gate_3000(service, request);
        gfx_outb(0x043f, 0xee);
        ow_popf(fl);
    }
#else
    __asm__ volatile ("pushf" ::: "memory");
    __asm__ volatile ("cli" ::: "memory");
    gfx_outb(0x043f, 0xe4);
    result = gate(service, request);
    gfx_outb(0x043f, 0xee);
    __asm__ volatile ("popf" ::: "memory");
#endif
    return result;
}

int __attribute__((section(".text.kanji_gate"), used))
basic_kanji_data_ext(int service, void __far *request)
{
    int result = kanji_bank_call(service, request);
    if (service == 1) {
        struct BasicDataRequest __far *r =
            (struct BasicDataRequest __far *)request;
        if (r->val_pending) {
            r->val_pending = 0;
            r->number = mdl_val_ext(r->text, r->len);
        }
    }
    return result;
}
