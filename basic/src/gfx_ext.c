/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC's clipped graphics fallback, placed in the spare firmware bank. */
#include <stdint.h>
#include <stddef.h>
#include "mdl.h"
#include "basic_internal.h"

#define ARRAY_SLOTS 24
#define ARRAY_DIMS 64
#define ARRAY_CELLS 3072
#define MAXVAR 32

static float float_next_up(float value)
{
    union { float f; uint32_t u; } bits;
    bits.f = value;
    if (value == 0.0f) bits.u = 1;
    else if (value > 0.0f) bits.u++;
    else bits.u--;
    return bits.f;
}

static float float_next_down(float value)
{
    union { float f; uint32_t u; } bits;
    bits.f = value;
    if (value == 0.0f) bits.u = 0x80000001UL;
    else if (value > 0.0f) bits.u--;
    else bits.u++;
    return bits.f;
}

static float __attribute__((section(".numeric_slow"), noinline))
numeric_round_operation(float left, float right, unsigned char op)
{
    double exact;
    float rounded, lower, upper;
    union { float f; uint32_t u; } bits;
    if (op == 0xF3) exact = (double)left + (double)right;
    else if (op == 0xF4) exact = (double)left - (double)right;
    else if (op == 0xF5) exact = (double)left * (double)right;
    else exact = (double)left / (double)right;
    rounded = (float)exact;
    bits.f = rounded;
    if ((bits.u & 0x7f800000UL) == 0x7f800000UL ||
        exact == (double)rounded) return rounded;
    if ((double)rounded < exact) {
        lower = rounded;
        upper = float_next_up(rounded);
    } else {
        lower = float_next_down(rounded);
        upper = rounded;
    }
    if (exact - (double)lower == (double)upper - exact)
        return exact < 0.0 ? lower : upper;
    return rounded;
}

/* Return the exponent of an exact integer below 2^23 in magnitude.
   Also decode the signed word when the magnitude is below 32768. */
static int __attribute__((section(".numeric_slow"), noinline))
exact_integer(float value, int *word)
{
    union { float f; uint32_t u; } bits;
    int exponent, shift;
    uint32_t fraction;
    bits.f = value;
    exponent = (int)((bits.u >> 23) & 0xff) - 127;
    if (exponent < 0 || exponent > 22)
        return -1;
    shift = 23 - exponent;
    fraction = bits.u & 0x007fffffUL;
    if (fraction & ((1UL << shift) - 1))
        return -1;
    if (exponent <= 14) {
        int magnitude = (int)((fraction | 0x00800000UL) >> shift);
        *word = (bits.u & 0x80000000UL) ? -magnitude : magnitude;
    }
    return exponent;
}

float __attribute__((section(".numeric_runtime"), used))
mdl_numeric_operation_ext(float left, float right, unsigned char op)
{
    if (op == 0xF3 || op == 0xF4 || op == 0xF5) {
        int x, y;
        int a = exact_integer(left, &x);
        if (a >= 0) {
            int b = exact_integer(right, &y);
            if (b >= 0) {
                /* Every integer below 2^24 is exact in binary32. */
                if (a <= 14 && b <= 14) {
                    if (op == 0xF3) return (float)((long)x + y);
                    if (op == 0xF4) return (float)((long)x - y);
                    if (a + b <= 22) return (float)((long)x * y);
                }
                if (op == 0xF3) return left + right;
                if (op == 0xF4) return left - right;
                if (a + b <= 22) return left * right;
            }
        }
    }
    return numeric_round_operation(left, right, op);
}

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
    float __far *target, float single_value,
    const double __far *double_value, float projection, int use_double)
{
    unsigned int i;
    for (i = 0; i < MAXVAR; i++) {
        if (&variables[i].v == target) {
            variables[i].double_value = use_double ? *double_value :
                                                      (double)single_value;
            variables[i].v = projection;
            return 1;
        }
    }
    return 0;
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
        if (bytes[7] == 0) { buffer[0] = '0'; return 1; }
        sign = (bytes[6] & 0x80) != 0;
        length = numeric_decimal_from_uint((bytes[6] & 0x7f) | 0x80);
        for (i = 5; i >= 0; i--)
            length = numeric_decimal_mul_add(length, 256, bytes[i]);
        exponent = bytes[7] - 184;
    } else {
        if (bytes[3] == 0) { buffer[0] = '0'; return 1; }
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
        if (decimal_exp >= -4 && decimal_exp < precision) {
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
                buffer[out++] = '0'; buffer[out++] = '.';
                for (i = 0; i < -point; i++) buffer[out++] = '0';
                for (i = 0; i < effective; i++)
                    buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
            }
            return out;
        }
        buffer[out++] = '0' + numeric_format_digits[original - 1];
        if (effective > 1) {
            buffer[out++] = '.';
            for (i = 1; i < effective; i++)
                buffer[out++] = '0' + numeric_format_digits[original - 1 - i];
        }
    }
    buffer[out++] = 'e';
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
mdl_numeric_format_double_ext(const double __far *value,
                              unsigned char __far *buffer)
{
    union { uint64_t u; double d; } bits;
    uint64_t mantissa;
    int sign, exponent, length, point, effective, original, decimal_exp, i;
    unsigned int out;
    bits.d = *value;
    sign = (int)(bits.u >> 63);
    exponent = (int)((bits.u >> 52) & 0x7FF) - 1023 - 52;
    if ((bits.u & 0x7FFFFFFFFFFFFFFFULL) == 0) {
        length = numeric_format_put(buffer, 0, sign ? '-' : ' ');
        length = numeric_format_put(buffer, length, '0');
        return numeric_format_put(buffer, length, ' ');
    }
    mantissa = (bits.u & 0x000FFFFFFFFFFFFFULL) | 0x0010000000000000ULL;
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
mdl_numeric_format_ext(const float __far *value,
                       const unsigned char __far *mbf, int is_double,
                       unsigned char __far *buffer)
{
    if (mbf) return numeric_format_mbf(mbf, is_double, buffer);
    unsigned long sig, scale = 100000UL;
    unsigned int length = 0;
    char digs[6];
    float x = *value;
    int neg = x < 0.0f, exp10 = 0, i, n = 6, point;
    if (neg) x = -x;
    if (x == 0.0f) {
        length = numeric_format_put(buffer, length, neg ? '-' : ' ');
        length = numeric_format_put(buffer, length, '0');
        length = numeric_format_put(buffer, length, ' ');
        return length;
    }
    while (x >= 10.0f) { x /= 10.0f; exp10++; }
    while (x < 1.0f) { x *= 10.0f; exp10--; }
    sig = (unsigned long)(x * (float)scale + 0.5f);
    if (sig >= 1000000UL) { sig /= 10UL; exp10++; }
    scale = 100000UL;
    for (i = 0; i < 6; i++) {
        digs[i] = (char)(sig / scale);
        sig %= scale;
        scale /= 10UL;
    }
    length = numeric_format_put(buffer, length, neg ? '-' : ' ');
    point = exp10 + 1;
    if (exp10 >= -7 && exp10 < 6) {
        if (point <= 0) {
            length = numeric_format_put(buffer, length, '.');
            for (i = 0; i < -point; i++) length = numeric_format_put(buffer, length, '0');
            while (n > 1 && digs[n - 1] == 0) n--;
            for (i = 0; i < n; i++) length = numeric_format_put(buffer, length, '0' + digs[i]);
        } else {
            for (i = 0; i < point && i < 6; i++) length = numeric_format_put(buffer, length, '0' + digs[i]);
            for (i = 6; i < point; i++) length = numeric_format_put(buffer, length, '0');
            n = 6 - point;
            while (n > 0 && digs[point + n - 1] == 0) n--;
            if (n > 0) {
                length = numeric_format_put(buffer, length, '.');
                for (i = 0; i < n; i++) length = numeric_format_put(buffer, length, '0' + digs[point + i]);
            }
        }
    } else {
        length = numeric_format_put(buffer, length, '0' + digs[0]);
        while (n > 1 && digs[n - 1] == 0) n--;
        if (n > 1) {
            length = numeric_format_put(buffer, length, '.');
            for (i = 1; i < n; i++) length = numeric_format_put(buffer, length, '0' + digs[i]);
        }
        length = numeric_format_put(buffer, length, 'E');
        length = numeric_format_put(buffer, length, exp10 < 0 ? '-' : '+');
        if (exp10 < 0) exp10 = -exp10;
        if (exp10 < 10) length = numeric_format_put(buffer, length, '0');
        length = numeric_format_unsigned(buffer, length, (unsigned int)exp10);
    }
    length = numeric_format_put(buffer, length, ' ');
    return length;
}

#define NUMERIC_MATH_BODY \
    __attribute__((section(".numeric_math_body"), noinline, used))

static float NUMERIC_MATH_BODY numeric_atanf(float x)
{
    float x2, term, sum;
    int negative = x < 0.0f;
    if (negative) x = -x;
    if (x > 1.0f) {
        float angle = 1.57079632f - numeric_atanf(1.0f / x);
        return negative ? -angle : angle;
    }
    if (x > 0.5f) {
        float angle = 0.78539816f +
                      numeric_atanf((x - 1.0f) / (x + 1.0f));
        return negative ? -angle : angle;
    }
    x2 = x * x; term = x; sum = x;
    term *= -x2 / 3.0f; sum += term;
    term *= -x2 * 3.0f / 5.0f; sum += term;
    term *= -x2 * 5.0f / 7.0f; sum += term;
    term *= -x2 * 7.0f / 9.0f; sum += term;
    term *= -x2 * 9.0f / 11.0f; sum += term;
    term *= -x2 * 11.0f / 13.0f; sum += term;
    return negative ? -sum : sum;
}

static float NUMERIC_MATH_BODY numeric_sinf(float x)
{
    float x2, term, sum;
    while (x > 3.14159265f) x -= 6.28318530f;
    while (x < -3.14159265f) x += 6.28318530f;
    if (x > 1.57079632f) x = 3.14159265f - x;
    if (x < -1.57079632f) x = -3.14159265f - x;
    x2 = x * x; term = x; sum = x;
    term = -term * x2 / 6.0f; sum += term;
    term = -term * x2 / 20.0f; sum += term;
    term = -term * x2 / 42.0f; sum += term;
    term = -term * x2 / 72.0f; sum += term;
    term = -term * x2 / 110.0f; sum += term;
    return sum;
}

static float NUMERIC_MATH_BODY numeric_log_series(float z)
{
    float z2 = z * z, term = z, sum = z, denominator = 3.0f;
    int i;
    for (i = 3; i <= 21; i += 2) {
        term *= z2;
        sum += term / denominator;
        denominator += 2.0f;
    }
    return sum;
}

static float NUMERIC_MATH_BODY numeric_small_int_to_float(int value)
{
    union { uint32_t bits; float number; } converted;
    unsigned long magnitude, scan;
    unsigned int exponent = 0;
    uint32_t sign = 0;
    if (value < 0) { sign = 0x80000000UL; magnitude = (unsigned long)(-value); }
    else magnitude = (unsigned long)value;
    if (!magnitude) { converted.bits = 0; return converted.number; }
    scan = magnitude;
    while (scan >>= 1) exponent++;
    converted.bits = sign | ((uint32_t)(exponent + 127) << 23) |
        ((uint32_t)(magnitude - (1UL << exponent)) << (23 - exponent));
    return converted.number;
}

static float NUMERIC_MATH_BODY numeric_expf(float x)
{
    float term = 1.0f, sum = 1.0f, remainder, denominator = 1.0f;
    int i, n = (int)(x / 0.69314718f);
    remainder = x - numeric_small_int_to_float(n) * 0.69314718f;
    for (i = 1; i <= 14; i++) {
        term *= remainder / denominator;
        sum += term;
        denominator += 1.0f;
    }
    if (n > 0) while (n--) sum *= 2.0f;
    else while (n++) sum *= 0.5f;
    return sum;
}

static float NUMERIC_MATH_BODY numeric_logf(float x, int __far *error)
{
    float z;
    int exponent = 0;
    if (x <= 0.0f) { *error = 1; return 0.0f; }
    while (x >= 2.0f) { x *= 0.5f; exponent++; }
    while (x < 1.0f) { x *= 2.0f; exponent--; }
    z = (x - 1.0f) / (x + 1.0f);
    return 2.0f * numeric_log_series(z) +
           numeric_small_int_to_float(exponent) * 0.69314718f;
}

static float NUMERIC_MATH_BODY numeric_sqrtf(float x)
{
    float y;
    int i;
    if (x == 0.0f) return 0.0f;
    y = x >= 1.0f ? x : 1.0f;
    for (i = 0; i < 14; i++) y = (y + x / y) * 0.5f;
    return y;
}

static float NUMERIC_MATH_BODY numeric_integer_power(float x, float y)
{
    long exponent = (long)y;
    float result = 1.0f;
    int negative = y < 0.0f, i;
    if (negative) exponent = -exponent;
    for (i = 0; i < (int)exponent; i++) result *= x;
    return negative ? 1.0f / result : result;
}

static float NUMERIC_MATH_BODY numeric_general_power(float x, float y,
                                                       int __far *error)
{
    float exponent;
    if (x <= 0.0f) { *error = BASIC_ERR_ILLEGAL_FUNCTION; return 0.0f; }
    exponent = y * numeric_logf(x, error);
    if (*error) return 0.0f;
    if (exponent > 88.0f) { *error = 1; return 0.0f; }
    if (exponent < -87.0f) return 0.0f;
    return numeric_expf(exponent);
}

float __attribute__((section(".numeric_math_entry"), used, noinline))
mdl_numeric_math_ext(unsigned char operation, float left, float right,
                     int __far *error)
{
    (void)right;
    if (operation == 0) return numeric_atanf(left);
    if (operation == 1) return numeric_sinf(left);
    if (operation == 2) return numeric_logf(left, error);
    if (operation == 3) return numeric_expf(left);
    if (operation == 4) return numeric_sqrtf(left);
    if (operation == 5) return numeric_integer_power(left, right);
    if (operation == 6) return numeric_general_power(left, right, error);
    return 0.0f;
}

#define DOUBLE_EVAL __attribute__((section(".double_eval"), used))
struct NumericParser {
    const unsigned char __far *p;
    struct BasicNumericVariable __far *variables;
    const unsigned char __far *def_types;
    int found_double;
    int error;
};

static void DOUBLE_EVAL numeric_skip_space(struct NumericParser *parser)
{
    while (*parser->p >= 1 && *parser->p <= 10) parser->p++;
}

static double DOUBLE_EVAL numeric_expression(struct NumericParser *parser);

static double DOUBLE_EVAL numeric_from_integer(long integer)
{
    union { uint64_t u; double d; } value;
    unsigned long magnitude;
    unsigned int exponent = 0;
    if (integer < 0) magnitude = (unsigned long)(-integer);
    else magnitude = (unsigned long)integer;
    if (!magnitude) { value.u = 0; return value.d; }
    {
        unsigned long scan = magnitude;
        while (scan >>= 1) exponent++;
    }
    value.u = ((uint64_t)(integer < 0) << 63) |
        ((uint64_t)(exponent + 1023) << 52) |
        (((uint64_t)(magnitude - (1UL << exponent))) << (52 - exponent));
    return value.d;
}

static double DOUBLE_EVAL numeric_mbf_single(const unsigned char __far **cursor)
{
    union { uint32_t u; float f; } value;
    const unsigned char __far *p = *cursor;
    if (p[3] == 0) { *cursor += 4; return 0.0; }
    value.u = ((uint32_t)(p[2] & 0x80) << 24) |
              ((uint32_t)(p[3] - 2) << 23) |
              ((uint32_t)(p[2] & 0x7f) << 16) |
              ((uint32_t)p[1] << 8) | (uint32_t)p[0];
    *cursor += 4;
    return (double)value.f;
}

static double DOUBLE_EVAL numeric_mbf_double(const unsigned char __far **cursor)
{
    union { uint64_t u; double d; } value;
    uint64_t fraction, mantissa;
    unsigned int exponent;
    const unsigned char __far *p = *cursor;
    if (p[7] == 0) { *cursor += 8; return 0.0; }
    fraction = (uint64_t)p[0] | ((uint64_t)p[1] << 8) |
               ((uint64_t)p[2] << 16) | ((uint64_t)p[3] << 24) |
               ((uint64_t)p[4] << 32) | ((uint64_t)p[5] << 40) |
               ((uint64_t)(p[6] & 0x7f) << 48);
    mantissa = fraction >> 3;
    if ((fraction & 7) > 4 || ((fraction & 7) == 4 && (mantissa & 1)))
        mantissa++;
    exponent = (unsigned int)p[7] + 894;
    if (mantissa == ((uint64_t)1 << 52)) {
        mantissa = 0;
        exponent++;
    }
    value.u = ((uint64_t)((p[6] & 0x80) != 0) << 63) |
              ((uint64_t)exponent << 52) |
              (mantissa & ((((uint64_t)1 << 52) - 1)));
    *cursor += 8;
    return value.d;
}

static double DOUBLE_EVAL numeric_primary(struct NumericParser *parser)
{
    unsigned char token;
    double value = 0.0;
    numeric_skip_space(parser);
    token = *parser->p;
    if (token == '(' || (token == 0xff && parser->p[1] == 0x97)) {
        int convert = token != '(';
        parser->p += convert ? 2 : 1;
        if (convert) {
            numeric_skip_space(parser);
            if (*parser->p != '(') { parser->error = -1; return 0.0; }
            parser->p++;
        }
        value = numeric_expression(parser);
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
        unsigned int i;
        for (i = 0; i < count; i++) {
            char c = (char)*parser->p++;
            if (i == 0) b = c;
        }
        if (*parser->p == '%' || *parser->p == '!' ||
            *parser->p == '#' || *parser->p == '$')
            type = (char)*parser->p++;
        else if (parser->def_types) {
            char d = a >= 'a' && a <= 'z' ? (char)(a - 'a' + 'A') : a;
            if (d >= 'A' && d <= 'Z' && parser->def_types[d - 'A'])
                type = (char)parser->def_types[d - 'A'];
        }
        if (type == '#') parser->found_double = 1;
        if (*parser->p == '(') { parser->error = -1; return 0.0; }
        if (type == '$') { parser->error = -1; return 0.0; }
        for (i = 0; i < MAXVAR; i++) {
            if (parser->variables[i].n0 == a && parser->variables[i].n1 == b &&
                parser->variables[i].type == type)
                return type == '#' ? parser->variables[i].double_value :
                                     (double)parser->variables[i].v;
        }
        return 0.0;
    }
    parser->error = -1;
    return 0.0;
}

static double DOUBLE_EVAL numeric_power(struct NumericParser *parser)
{
    double value = numeric_primary(parser);
    for (;;) {
        unsigned int count, i;
        double exponent, base = value;
        numeric_skip_space(parser);
        if (*parser->p != 0xf7) return value;
        parser->p++;
        numeric_skip_space(parser);
        exponent = numeric_primary(parser);
        if (exponent < 0.0 || exponent > 127.0 || exponent != (long)exponent) {
            parser->error = -1;
            return 0.0;
        }
        count = (unsigned int)exponent;
        value = 1.0;
        for (i = 0; i < count; i++) value *= base;
    }
}

static double DOUBLE_EVAL numeric_factor(struct NumericParser *parser)
{
    numeric_skip_space(parser);
    if (*parser->p == 0xf4) { parser->p++; return -numeric_factor(parser); }
    if (*parser->p == 0xf3) { parser->p++; return numeric_factor(parser); }
    return numeric_power(parser);
}

static double DOUBLE_EVAL numeric_term(struct NumericParser *parser)
{
    double value = numeric_factor(parser);
    for (;;) {
        unsigned char op;
        double right;
        numeric_skip_space(parser);
        op = *parser->p;
        if (op != 0xf5 && op != 0xf6) return value;
        parser->p++;
        right = numeric_factor(parser);
        if (op == 0xf5) value *= right;
        else {
            if (right == 0.0) { parser->error = -1; return 0.0; }
            value /= right;
        }
    }
}

static double DOUBLE_EVAL numeric_sum(struct NumericParser *parser)
{
    double value = numeric_term(parser);
    for (;;) {
        unsigned char op;
        double right;
        numeric_skip_space(parser);
        op = *parser->p;
        if (op != 0xf3 && op != 0xf4) return value;
        parser->p++;
        right = numeric_term(parser);
        value = op == 0xf3 ? value + right : value - right;
    }
}

static int relation_parse(const unsigned char __far *start,
                          unsigned int *consumed);

static double DOUBLE_EVAL numeric_expression(struct NumericParser *parser)
{
    unsigned int consumed = 0;
    int relation;
    double value = numeric_sum(parser);
    numeric_skip_space(parser);
    relation = relation_parse(parser->p, &consumed);
    if (relation > 0) {
        double right;
        parser->p += consumed;
        right = numeric_sum(parser);
        if (relation == 1) return value == right ? -1.0 : 0.0;
        if (relation == 2) return value < right ? -1.0 : 0.0;
        if (relation == 3) return value > right ? -1.0 : 0.0;
        if (relation == 4) return value <= right ? -1.0 : 0.0;
        if (relation == 5) return value >= right ? -1.0 : 0.0;
        return value != right ? -1.0 : 0.0;
    }
    return value;
}

int __attribute__((section(".double_api"), used))
mdl_numeric_eval_ext(unsigned char __far *tokens,
    struct BasicNumericVariable __far *variables, double __far *double_result,
    float __far *single_result, const unsigned char __far *def_types,
    unsigned int *consumed)
{
    struct NumericParser parser;
    double result;
    const unsigned char __far *scan = tokens;
    int has_double = 0;
    for (;;) {
        unsigned char c = *scan;
        if (!c || c == ':' || c == ';' || c == ',' || c == ')') break;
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
        for (i = 0; i < 64 && variables[i].n0; i++) {
            if (variables[i].type == '#') { has_double = 1; break; }
        }
        if (!has_double) return 0;
    }
    parser.p = tokens;
    parser.variables = variables;
    parser.def_types = def_types;
    parser.found_double = 0;
    parser.error = 0;
    result = numeric_expression(&parser);
    if (parser.error) return parser.error;
    numeric_skip_space(&parser);
    if (*parser.p != 0 && *parser.p != ':' && *parser.p != ';' &&
        *parser.p != ',' && *parser.p != ')') return 0;
    if (!parser.found_double) return 0;
    *double_result = result;
    *single_result = (float)result;
    *consumed = (unsigned int)(parser.p - tokens);
    return 1;
}

static unsigned char __far * __attribute__((section(".control_wend"), noinline))
find_loop_end(
    const unsigned char __far *start_rec, unsigned char __far *start_txt,
    const unsigned char __far **end_rec, int for_loop)
{
    const unsigned char __far *rec = start_rec;
    unsigned int nested = 0;
    unsigned char open = for_loop ? 0x9e : 0xe0;
    unsigned char close = for_loop ? 0xb7 : 0xe1;
    for (;;) {
        unsigned int link = (unsigned int)rec[0] | ((unsigned int)rec[1] << 8);
        unsigned char __far *p;
        unsigned char __far *end;
        if (!link || ((link & 0xff) == 0x1a && rec[2] == 0 && rec[3] == 0))
            return 0;
        p = (unsigned char __far *)(rec == start_rec ? start_txt : rec + 4);
        end = (unsigned char __far *)(rec + link - 1);
        while (p < end) {
            unsigned char c = *p;
            if (!c) break;
            if (c == '"') {
                int span = 0;
                p++;
                while (p < end) {
                    c = *p++;
                    if (c == '"' && !span) break;
                    if (c == 0x1b && p < end) {
                        if (*p == 'K') span = 1;
                        else if (*p == 'H') span = 0;
                        p++;
                    }
                }
                continue;
            }
            if (c == 0xff) {
                if (p + 1 < end && p[1] >= 0x80 && p[1] <= 0xcf) p += 2;
                else break;
                continue;
            }
            if (c == 0x91) break;
            if (c == open) { nested++; p++; continue; }
            if (c == close) {
                p++;
                do {
                    if (for_loop) {
                        while (p < end && *p >= 1 && *p <= 9) p++;
                        if (p + 1 < end && *p >= 'A' && *p <= 'Z') {
                            p += 2 + p[1];
                            if (p < end && (*p == '%' || *p == '!')) p++;
                        }
                        while (p < end && *p >= 1 && *p <= 9) p++;
                    }
                    if (!nested) { *end_rec = rec; return p; }
                    nested--;
                    if (!for_loop || p >= end || *p != ',') break;
                    p++;
                } while (p < end);
                continue;
            }
            if (c == 0x0e || c == 0x0b || c == 0x0c || c == 0x1c) { p += 3; continue; }
            if (c == 0x0f) { p += 2; continue; }
            if (c == 0x1d) { p += 5; continue; }
            if (c == 0x1f) { p += 9; continue; }
            if (c >= 0x10 && c <= 0x1a) { p++; continue; }
            if (c >= 'A' && c <= 'Z' && p + 1 < end) {
                unsigned int n = p[1];
                p += 2 + n;
                if (p < end && (*p == '$' || *p == '%' || *p == '!' || *p == '#')) p++;
                continue;
            }
            p++;
        }
        rec += link;
    }
}

/* Find the ELSE belonging to the current IF. Token operands and quoted/raw
   tails are skipped so payload bytes cannot masquerade as control tokens. */
static unsigned char __far * __attribute__((section(".control_else"), noinline))
find_if_else(
    const unsigned char __far *cur_rec, unsigned char __far *from)
{
    unsigned int link = (unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8);
    unsigned int end = link - 5;        /* body length excluding record header and NUL */
    unsigned int i = (unsigned int)(from - (unsigned char __far *)(cur_rec + 4));
    int nested = 0;
    while (i < end) {
        unsigned char c = cur_rec[4 + i];
        if (c == 0) break;
        if (c == '"') {
            int span = 0;
            i++;
            while (i < end) {
                c = cur_rec[4 + i++];
                if (c == 0 && !span) break;
                if (c == '"' && !span) break;
                if (c == 0x1B && i < end) {
                    c = cur_rec[4 + i];
                    if (c == 'K') span = 1;
                    else if (c == 'H') span = 0;
                }
            }
            continue;
        }
        if (c == 0xFF) {
            if (i + 1 < end && cur_rec[5 + i] >= 0x80 && cur_rec[5 + i] <= 0xCF) i += 2;
            else break;                 /* REM owns the rest of the line */
            continue;
        }
        if (c == 0x91) break;           /* DATA owns the rest of the line */
        if (c == 0x0E || c == 0x0B || c == 0x0C || c == 0x1C) { i += 3; continue; }
        if (c == 0x0F) { i += 2; continue; }
        if (c == 0x1D) { i += 5; continue; }
        if (c == 0x1F) { i += 9; continue; }
        if (c >= 0x10 && c <= 0x1A) { i++; continue; }
        if (c >= 'A' && c <= 'Z' && i + 1 < end) {
            unsigned int n = cur_rec[5 + i];
            i += 2 + n;
            if (i < end && (cur_rec[4 + i] == '$' || cur_rec[4 + i] == '%' ||
                            cur_rec[4 + i] == '!' || cur_rec[4 + i] == '#')) i++;
            continue;
        }
        if (c == 0xA8) nested++;
        else if (c == 0x99) {
            if (nested == 0) return (unsigned char __far *)(cur_rec + 5 + i);
            nested--;
        }
        i++;
    }
    return 0;
}


/* These scans do not execute statements. The main bank calls this
   gate to skip an IF branch or locate the WEND for a new frame. */
typedef unsigned char __far *basic_control_token_ptr;

basic_control_token_ptr __attribute__((section(".control_scan"), used))
mdl_basic_control_scan(const unsigned char __far *rec,
                      unsigned char __far *from,
                      const unsigned char __far **end_rec, int for_loop)
{
    if (end_rec)
        return find_loop_end(rec, from, end_rec, for_loop);
    return find_if_else(rec, from);
}

struct BasicArrayMeta {
    char n0, n1, type;
    unsigned int first, count, rank, dims[ARRAY_DIMS];
};

static int array_slot(char a, char b, char type, unsigned char __far *raw)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i;
    for (i = 0; i < ARRAY_SLOTS; i++)
        if (m[i].n0 == a && m[i].n1 == b && m[i].type == type) return (int)i;
    return -1;
}

static int array_free_slot(unsigned char __far *raw)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i;
    for (i = 0; i < ARRAY_SLOTS; i++) if (!m[i].n0) return (int)i;
    return -1;
}

float __far *__attribute__((section(".text.array_ref"), used))
mdl_basic_array_ref_ext(char a, char b, char type, unsigned int __far *indices,
    unsigned int rank,
    unsigned char __far *raw, float __far *cells,
    unsigned int __far *used, int implicit_size)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i, n, offset = 0;
    int slot = array_slot(a, b, type, raw);
    if (slot < 0) {
        if (!implicit_size || rank != 1 || (slot = array_free_slot(raw)) < 0 ||
            *used + implicit_size > ARRAY_CELLS) return 0;
        i = (unsigned int)slot;
        m[i].n0 = a; m[i].n1 = b; m[i].type = type; m[i].first = *used;
        m[i].count = implicit_size; m[i].rank = 1; m[i].dims[0] = implicit_size;
        for (n = 0; n < implicit_size; n++) cells[*used + n] = 0.0f;
        *used += implicit_size;
    }
    i = (unsigned int)slot;
    if (rank != m[i].rank) return 0;
    for (n = 0; n < rank; n++) {
        if (indices[n] >= m[i].dims[n]) return 0;
        offset = offset * m[i].dims[n] + indices[n];
    }
    return cells + m[i].first + offset;
}

int __attribute__((section(".text.array_dim"), used))
mdl_basic_array_dim_ext(char a, char b, unsigned int count,
    unsigned char __far *raw, float __far *cells,
    unsigned int __far *used)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i;
    int slot;
    if (array_slot(a, b, '%', raw) >= 0 || count > ARRAY_CELLS - *used ||
        (slot = array_free_slot(raw)) < 0) return -1;
    i = (unsigned int)slot;
    m[i].n0 = a; m[i].n1 = b; m[i].type = '%'; m[i].first = *used;
    m[i].count = count;
    while (count--) cells[(*used)++] = 0.0f;
    return 0;
}

int __attribute__((section(".text.dim_statement"), used))
mdl_basic_dim_statement_ext(unsigned char __far *p, unsigned char __far *raw,
    float __far *cells, unsigned int __far *used, unsigned int base)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int pos = 0;
    for (;;) {
        unsigned int count = 1, value, i, rank = 0;
        unsigned int dims[ARRAY_DIMS];
        char a, b = 0, type = '!';
        int slot;
        while (p[pos] >= 1 && p[pos] <= 10) pos++;
        a = (char)p[pos++];
        i = p[pos++];
        if (i) { b = (char)p[pos++]; i--; while (i--) pos++; }
        if (p[pos] == '$') return -1;
        if (p[pos] == '%' || p[pos] == '#' || p[pos] == '!') type = (char)p[pos++];
        while (p[pos] >= 1 && p[pos] <= 10) pos++;
        if (p[pos++] != '(') return -1;
        for (;;) {
            while (p[pos] >= 1 && p[pos] <= 10) pos++;
            if (p[pos] >= 0x10 && p[pos] <= 0x1A) value = p[pos++] - 0x10;
            else if (p[pos] == 0x0F) { pos++; value = p[pos++]; }
            else if (p[pos] == 0x1C) { pos++; value = p[pos++]; value |= (unsigned int)p[pos++] << 8; }
            else return -1;
            if (value < base || value > 32767 || rank == ARRAY_DIMS) return -1;
            value -= base;
            dims[rank++] = value + 1;
            if (value + 1 > ARRAY_CELLS - *used ||
                count > (ARRAY_CELLS - *used) / (value + 1)) return -1;
            count *= value + 1;
            while (p[pos] >= 1 && p[pos] <= 10) pos++;
            if (p[pos] != ',') break;
            pos++;
        }
        if (p[pos++] != ')') return -1;
        if (array_slot(a, b, type, raw) >= 0 || count > ARRAY_CELLS - *used ||
            (slot = array_free_slot(raw)) < 0) return -1;
        m[slot].n0 = a; m[slot].n1 = b; m[slot].type = type; m[slot].first = *used;
        m[slot].count = count; m[slot].rank = rank;
        for (i = 0; i < rank; i++) m[slot].dims[i] = dims[i];
        while (count--) cells[(*used)++] = 0.0f;
        while (p[pos] >= 1 && p[pos] <= 10) pos++;
        if (p[pos] != ',') return (int)pos;
        pos++;
    }
}


static void pixel_write(int x, int y, int colour)
{
    uint8_t ucw[0x50], pattern = 0x80;
    uint16_t ax = 0x4500, bx, cx = 0xb000;
    unsigned int i;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    for (i = 0; i < sizeof(ucw); i++) ucw[i] = 0;
    ucw[0] = (uint8_t)colour & 7;
    ucw[8] = (uint8_t)x; ucw[9] = (uint8_t)(x >> 8);
    ucw[10] = (uint8_t)y; ucw[11] = (uint8_t)(y >> 8);
    ucw[12] = 1;
    ucw[14] = (uint8_t)(unsigned long)&pattern;
    ucw[15] = (uint8_t)((unsigned long)&pattern >> 8);
    bx = (uint16_t)(unsigned long)ucw;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
}

static void direction_steps(int dir, int *x1, int *y1, int *x2, int *y2)
{
    switch (dir & 7) {
    case 0: *x1=0;  *y1=1;  *x2=1;  *y2=0;  break;
    case 1: *x1=1;  *y1=1;  *x2=1;  *y2=-1; break;
    case 2: *x1=1;  *y1=0;  *x2=0;  *y2=-1; break;
    case 3: *x1=1;  *y1=-1; *x2=-1; *y2=-1; break;
    case 4: *x1=0;  *y1=-1; *x2=-1; *y2=0;  break;
    case 5: *x1=-1; *y1=-1; *x2=-1; *y2=1;  break;
    case 6: *x1=-1; *y1=0;  *x2=0;  *y2=1;  break;
    default:*x1=-1; *y1=1;  *x2=1;  *y2=1;  break;
    }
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
            int col = i * 7 + (i >= 5 ? 3 : 2);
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
            while ((com_inb(0x32) & 0x02) == 0) { }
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
    uint16_t ax = 0x4700, bx, cx = 0xb000;
    uint8_t ucw[0x50];
    unsigned int i;
    int dx = x2 - x1, dy = y2 - y1;
    uint8_t dir = dx >= 0 ? (dy >= 0 ? 0 : 2) : (dy <= 0 ? 4 : 6);
    if (x1 < clip_x1 || x1 > clip_x2 || x2 < clip_x1 || x2 > clip_x2 ||
        y1 < clip_y1 || y1 > clip_y2 || y2 < clip_y1 || y2 > clip_y2) {
        if (!rectangle) {
            int axd = dx < 0 ? -dx : dx, ayd = dy < 0 ? -dy : dy;
            int count = axd > ayd ? axd : ayd, j;
            if (!count) {
                if (x1 >= clip_x1 && x1 <= clip_x2 &&
                    y1 >= clip_y1 && y1 <= clip_y2)
                    pixel_write(x1, y1, colour);
                return;
            }
            for (j = 0; j <= count; j++) {
                int x = x1 + (dx < 0 ? -1 : 1) *
                        (axd >= ayd ? j : (axd * j + count / 2) / count);
                int y = y1 + (dy < 0 ? -1 : 1) *
                        (ayd >= axd ? j : (ayd * j + count / 2) / count);
                if ((pattern & (0x8000U >> (j & 15))) &&
                    x >= clip_x1 && x <= clip_x2 &&
                    y >= clip_y1 && y <= clip_y2)
                    pixel_write(x, y, colour);
            }
        } else {
            int axd = dx < 0 ? -dx : dx, ayd = dy < 0 ? -dy : dy;
            int d = (dir & 3) == 0 ? ayd : axd;
            int d2 = (dir & 3) == 0 ? axd : ayd;
            int x = x1, y = y1, s1x, s1y, s2x, s2y, side, j, n = 0;
            direction_steps(dir, &s1x, &s1y, &s2x, &s2y);
            for (side = 0; side < 4; side++) {
                int len = (side & 1) ? d2 : d;
                for (j = 0; j < len; j++, n++) {
                    if ((pattern & (0x8000U >> (n & 15))) &&
                        x >= clip_x1 && x <= clip_x2 &&
                        y >= clip_y1 && y <= clip_y2)
                        pixel_write(x, y, colour);
                    if (side == 0) { x += s1x; y += s1y; }
                    else if (side == 1) { x += s2x; y += s2y; }
                    else if (side == 2) { x -= s1x; y -= s1y; }
                    else { x -= s2x; y -= s2y; }
                }
            }
        }
        return;
    }
    for (i = 0; i < sizeof(ucw); i++) ucw[i] = 0;
    ucw[0] = (uint8_t)colour & 7;
    ucw[3] = dir;
    ucw[8] = (uint8_t)x1; ucw[9] = (uint8_t)(x1 >> 8);
    ucw[10] = (uint8_t)y1; ucw[11] = (uint8_t)(y1 >> 8);
    ucw[0x16] = (uint8_t)x2; ucw[0x17] = (uint8_t)(x2 >> 8);
    ucw[0x18] = (uint8_t)y2; ucw[0x19] = (uint8_t)(y2 >> 8);
    ucw[0x20] = (uint8_t)pattern; ucw[0x21] = (uint8_t)(pattern >> 8);
    ucw[0x28] = rectangle ? 2 : 1;
    bx = (uint16_t)(unsigned long)ucw;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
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

int __attribute__((section(".text.fill_engine"), used))
mdl_fill_rect_ext(struct mdl_fill_request __far *r)
{
    int x, y, left = r->x1 < r->x2 ? r->x1 : r->x2,
        right = r->x1 > r->x2 ? r->x1 : r->x2;
    int top = r->y1 < r->y2 ? r->y1 : r->y2,
        bottom = r->y1 > r->y2 ? r->y1 : r->y2;
    left++; right--; top++; bottom--;
    if (left < r->clip_left) left = r->clip_left;
    if (right > r->clip_right) right = r->clip_right;
    if (top < r->clip_top) top = r->clip_top;
    if (bottom > r->clip_bottom) bottom = r->clip_bottom;
    for (y = top; y <= bottom; y++)
        for (x = left; x <= right; x++)
            r->write_pixel(x, y, (int)r->colour);
    return 0;
}

int __attribute__((section(".text.fill_engine"), used))
mdl_fill_area_ext(struct mdl_fill_request __far *r)
{
    int x, y, left = r->x1 < r->x2 ? r->x1 : r->x2,
        right = r->x1 > r->x2 ? r->x1 : r->x2;
    int top = r->y1 < r->y2 ? r->y1 : r->y2,
        bottom = r->y1 > r->y2 ? r->y1 : r->y2;
    for (y = top; y <= bottom; y++)
        for (x = left; x <= right; x++)
            r->write_pixel(x, y, (int)r->colour);
    return 0;
}

int __attribute__((section(".text.clear_engine"), used))
mdl_clear_rect_ext(struct mdl_clear_request __far *r)
{
    int plane, y, b, first, last;
    int x1 = r->x1, y1 = r->y1, x2 = r->x2, y2 = r->y2;
    if (r->inset_border) { x1++; y1++; x2--; y2--; }
    if (x1 < 0) x1 = 0;
    if (y1 < 0) y1 = 0;
    if (x2 > 639) x2 = 639;
    if (y2 > 399) y2 = 399;
    if (x1 > x2 || y1 > y2) return 0;
    first = x1 >> 3; last = x2 >> 3;
    for (plane = 0; plane < 3; plane++) {
        uint16_t seg = (uint16_t)(0xa800 + plane * 0x800);
        for (y = y1; y <= y2; y++)
            for (b = first; b <= last; b++) {
                uint8_t mask = 0xff;
                volatile uint8_t __far *p = (volatile uint8_t __far *)
                    (((uint32_t)seg << 16) | (uint16_t)(y * 80 + b));
                if (b == first) mask &= (uint8_t)(0xffU >> (x1 & 7));
                if (b == last) mask &= (uint8_t)(0xffU << (7 - (x2 & 7)));
                *p &= (uint8_t)~mask;
            }
    }
    return 0;
}

static void harness_pixel_write(int x, int y, int colour)
{
    int plane;
    uint16_t off = (uint16_t)(y * 80 + (x >> 3));
    uint8_t mask = (uint8_t)(0x80U >> (x & 7));
    for (plane = 0; plane < 3; plane++) {
        uint16_t seg = (uint16_t)(0xa800 + plane * 0x800);
        volatile uint8_t __far *p =
            (volatile uint8_t __far *)(((uint32_t)seg << 16) | off);
        if (colour & (1 << plane)) *p |= mask;
        else *p &= (uint8_t)~mask;
    }
}

void __attribute__((section(".text.harness_entry"), used))
mdl_gfx_draw_harness_ext(int x1, int y1, int x2, int y2, int colour,
                         int rectangle, unsigned int pattern,
                         int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    int dx = x2 - x1, dy = y2 - y1;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int dir = dx >= 0 ? (dy >= 0 ? 0 : 2) : (dy <= 0 ? 4 : 6);
    int i, n = 0;
    if (!rectangle) {
        int count = ax > ay ? ax : ay;
        if (!count) {
            if (x1 >= clip_x1 && x1 <= clip_x2 &&
                y1 >= clip_y1 && y1 <= clip_y2)
                harness_pixel_write(x1, y1, colour);
            return;
        }
        for (i = 0; i <= count; i++) {
            int x = x1 + (dx < 0 ? -1 : 1) *
                    (ax >= ay ? i : (ax * i + count / 2) / count);
            int y = y1 + (dy < 0 ? -1 : 1) *
                    (ay >= ax ? i : (ay * i + count / 2) / count);
            if ((pattern & (0x8000U >> (i & 15))) &&
                x >= clip_x1 && x <= clip_x2 &&
                y >= clip_y1 && y <= clip_y2)
                harness_pixel_write(x, y, colour);
        }
        return;
    }
    {
        int d = (dir & 3) == 0 ? ay : ax;
        int d2 = (dir & 3) == 0 ? ax : ay;
        int x = x1, y = y1, s1x, s1y, s2x, s2y, side, j;
        direction_steps(dir, &s1x, &s1y, &s2x, &s2y);
        for (side = 0; side < 4; side++) {
            int len = (side & 1) ? d2 : d;
            for (j = 0; j < len; j++, n++) {
                if ((pattern & (0x8000U >> (n & 15))) &&
                    x >= clip_x1 && x <= clip_x2 &&
                    y >= clip_y1 && y <= clip_y2)
                    harness_pixel_write(x, y, colour);
                if (side == 0) { x += s1x; y += s1y; }
                else if (side == 1) { x += s2x; y += s2y; }
                else if (side == 2) { x -= s1x; y -= s1y; }
                else { x -= s2x; y -= s2y; }
            }
        }
    }
}

float __attribute__((section(".text.rnd_entry"), used))
mdl_basic_rnd_ext(uint16_t __far *state, float __far *last,
                  int command, float argument)
{
    if (command == 2) {
        *state = 1;
        *last = 0.0f;
        return 0.0f;
    }
    if (command == 1) {
        *state = (uint16_t)(int)argument;
        *last = 0.0f;
        return 0.0f;
    }
    if (argument < 0.0f) {
        *state = (uint16_t)(-(int)argument);
        *last = 0.0f;
    }
    if (argument == 0.0f) return *last;
    *state = (uint16_t)(*state * 25173U + 13849U);
    *last = (float)*state / 65536.0f;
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

int __attribute__((section(".text.relop_entry"), used))
mdl_basic_relop_ext(const unsigned char __far *start,
                    unsigned int *consumed)
{
    return relation_parse(start, consumed);
}


int __attribute__((section(".text.strcmp_entry"), used))
mdl_basic_strrel_ext(const unsigned char __far *start,
                     unsigned int *consumed)
{
    const unsigned char __far *p = start, *left, *right;
    unsigned int left_len = 0, right_len = 0, i;
    int relation, order = 0;
    if (*p != '"') { *consumed = 0; return 0; }
    p++; left = p;
    while (*p && *p != '"') { p++; left_len++; }
    if (*p != '"') return -1;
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

/* ---- kanji K-functions and the DATA item scanner ----
 * Resident service at F000:7800 (section .text.kanji_ext),
 * called from core.c through the gate below: the main
 * BASIC bank is full, and these two scanners are the
 * kanji stage's bulk.  The contracts are
 * spec/basic/kanji-strings.md and
 * spec/basic/statements/data.md / read.md.
 *
 * The character model: a string value is a byte sequence;
 * double-byte characters are JIS X 0208 byte pairs
 * bracketed by KI (ESC K) / KO (ESC H).  The scanner walks
 * a value character by character: kind 0 a one-byte
 * character, kind 1 a two-byte full-width character (JIS
 * row outside 29h-2Bh), kind 2 a two-byte half-width
 * character (rows 29h-2Bh), kind 3 a KI or KO marker.  A
 * byte inside a span that cannot pair (a lone trailing
 * byte, a stray ESC) closes the span and counts as a
 * one-byte character.  The K-functions' shared readings,
 * pending the genuine measurements kanji-strings.md
 * names: markers are structural - they are not character
 * positions for KMID$/KINSTR - and an extraction holding
 * a two-byte character is returned bracketed, so it stays
 * a well-formed value. */
#define KEXT_SECTION __attribute__((section(".text.kanji_ext"), used))

struct KChar {
    unsigned int start;     /* byte offset of the character */
    unsigned int len;       /* 1, or 2 for a pair / a marker */
    int kind;               /* 0 one-byte, 1 full, 2 half, 3 marker */
};

static int KEXT_SECTION
kscan_next(const unsigned char __far *data, unsigned int len,
           unsigned int *pos, int *span, struct KChar *kc)
{
    unsigned int i = *pos;
    if (i >= len) return 0;
    if (i + 1 < len && data[i] == 0x1B &&
        data[i + 1] == (*span ? 'H' : 'K')) {
        kc->start = i; kc->len = 2; kc->kind = 3;
        *pos = i + 2; *span = !*span;
        return 1;
    }
    if (*span && i + 1 < len && data[i] != 0x1B) {
        kc->start = i; kc->len = 2;
        kc->kind = (data[i] >= 0x29 && data[i] <= 0x2B) ? 2 : 1;
        *pos = i + 2;
        return 1;
    }
    if (*span) *span = 0;   /* a lone trailing byte or stray ESC */
    kc->start = i; kc->len = 1; kc->kind = 0;
    *pos = i + 1;
    return 1;
}

/* The next real character of a stream, skipping any KI/KO
 * markers: markers are structural, never match targets. */
static int KEXT_SECTION
kscan_real(const unsigned char __far *data, unsigned int len,
           unsigned int *pos, int *span, struct KChar *kc)
{
    while (kscan_next(data, len, pos, span, kc))
        if (kc->kind != 3) return 1;
    return 0;
}

static int KEXT_SECTION
kanji_service(struct BasicKanjiRequest __far *r)
{
    unsigned int pos, idx;
    int span;
    struct KChar kc;
    r->error = 0;
    r->value = 0;
    r->outlen = 0;
    if (r->fn == 0x48) {                    /* KLEN */
        int total = 0;
        if (r->a1 < 0 || r->a1 > 5) { r->error = 2; return 0; }
        pos = 0; span = 0;
        while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
            if (r->a1 == 0) total++;
            else if (r->a1 == 1 && kc.kind == 0) total++;
            else if (r->a1 == 2 && (kc.kind == 1 || kc.kind == 2)) total++;
            else if (r->a1 == 3 && kc.kind == 1) total++;
            else if (r->a1 == 4 && kc.kind == 2) total++;
            else if (r->a1 == 5 && kc.kind == 3) total++;
        }
        r->value = total;
        return 0;
    }
    if (r->fn == 0x47) {                    /* KTYPE */
        if (!r->slen || r->a1 < 1 || r->a1 > (int)r->slen) {
            r->error = 2;
            return 0;
        }
        pos = 0; span = 0;
        {
            unsigned int p = (unsigned int)r->a1 - 1;
            while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
            if (p >= kc.start && p < kc.start + kc.len) {
                r->value = kc.kind == 3 ? 0 : kc.kind;
                return 0;
            }
            }
        }
        return 0;
    }
    if (r->fn == 0x4B) {                    /* KINSTR */
        unsigned int start = r->a1 < 1 ? 1 : (unsigned int)r->a1;
        unsigned int idx = 0;
        if (r->s2len == 0) { r->value = (int)start; return 0; }
        pos = 0; span = 0;
        for (;;) {
            unsigned int save_pos, q1, q2;
            int save_span, sp1, sp2, ok;
            struct KChar first, c1, c2;
            /* advance to the start-th real character, keeping
               the (pos, span) state just before it */
            save_pos = pos; save_span = span;
            if (!kscan_next(r->s, r->slen, &pos, &span, &first))
                break;
            if (first.kind == 3) continue;
            idx++;
            if (idx < start) continue;
            /* try a match at this character */
            q1 = save_pos; sp1 = save_span; q2 = 0; sp2 = 0;
            ok = 1;
            for (;;) {
                int have1 = kscan_real(r->s, r->slen, &q1, &sp1, &c1);
                int have2 = kscan_real(r->s2, r->s2len, &q2, &sp2, &c2);
                if (!have2) break;          /* pattern consumed */
                if (!have1 || c1.len != c2.len ||
                    r->s[c1.start] != r->s2[c2.start] ||
                    (c1.len == 2 &&
                     r->s[c1.start + 1] != r->s2[c2.start + 1])) {
                    ok = 0;
                    break;
                }
            }
            if (ok) { r->value = (int)idx; return 0; }
            /* the outer walk continues just past 'first':
               pos/span already hold that state */
        }
        r->value = 0;
        return 0;
    }
    if (r->fn == 0x49 || r->fn == 0x4A) {   /* KMID$ / KEXT$ */
        unsigned int o = 0, body = 0;
        int pairs = 0, pass;
        if (r->fn == 0x4A && r->a1 != 0 && r->a1 != 1) {
            r->error = 2;
            return 0;
        }
        for (pass = 0; pass < 2; pass++) {
            pos = 0; span = 0; idx = 0;
            o = (pass == 1 && pairs) ? 2 : 0;
            while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
                unsigned int k;
                if (kc.kind == 3) continue;
                idx++;
                if (r->fn == 0x49) {
                    int start = r->a1 < 1 ? 1 : r->a1;
                    if ((int)idx < start) continue;
                    if (r->a2 >= 0 &&
                        (int)(idx - (unsigned int)start) >= r->a2) break;
                } else {
                    if (r->a1 == 0 && kc.kind != 0) continue;
                    if (r->a1 == 1 && kc.kind == 0) continue;
                }
                if (pass == 0) {
                    if (kc.kind != 0) pairs = 1;
                    body += kc.len;
                } else {
                    for (k = 0; k < kc.len; k++)
                        r->out[o++] = r->s[kc.start + k];
                }
            }
            if (pass == 0 && pairs) {
                r->out[0] = 0x1B; r->out[1] = 'K';
                r->out[body + 2] = 0x1B; r->out[body + 3] = 'H';
            }
        }
        r->outlen = body + (pairs ? 4 : 0);
        return 0;
    }
    r->error = 1;
    return 0;
}

/* The DATA item scanner: one item per call from the
 * (rec, pos) cursor pair, which the request carries in
 * and out.  A datum is a quoted string (a quote byte
 * inside an ESC K .. ESC H span is content, as in string
 * literals), a decimal number, or an unquoted string
 * (the raw item text). */
float mdl_val_ext(const unsigned char __far *data, unsigned int len);

static int KEXT_SECTION
data_service(struct BasicDataRequest __far *r)
{
    const unsigned char __far *rec = r->rec;
    const unsigned char __far *pos = r->pos;
    const unsigned char __far *q;
    r->status = 0;
    for (;;) {
        if (pos) {
            q = pos;
            while (*q == ' ' || *q == '\t') q++;
            if (*q) { pos = q; break; }
            pos = 0;
        }
        if (!rec) { r->rec = 0; r->pos = 0; return 0; }
        {
            unsigned int link = (unsigned int)rec[0] |
                                ((unsigned int)rec[1] << 8);
            unsigned int i;
            const unsigned char __far *p = rec + 4;
            if (!link) { r->rec = 0; r->pos = 0; return 0; }
            for (i = 0; i + 4 < link; i++) {
                if (p[i] == 0xFF) break;
                if (p[i] == 0x91) { pos = p + i + 1; break; }
            }
            rec += link;
        }
    }
    q = pos;
    if (*q == '"') {
        const unsigned char __far *start = ++q;
        int span = 0;
        while (*q && (*q != '"' || span)) {
            if (q[0] == 0x1B && q[1] == 'K') { span = 1; q += 2; }
            else if (q[0] == 0x1B && q[1] == 'H') { span = 0; q += 2; }
            else q++;
        }
        r->is_string = 1;
        r->text = start;
        r->len = (unsigned int)(q - start);
        if (*q == '"') q++;
        while (*q == ' ' || *q == '\t') q++;
        if (*q == ',') q++;
        else if (*q != 0) { r->status = -1; return 0; }
        r->rec = rec; r->pos = q; r->status = 1;
        return 0;
    }
    {
        const unsigned char __far *start = q;
        const unsigned char __far *end;
        const unsigned char __far *p;
        unsigned long n = 0;
        int sign = 1, digits = 0, fractional = 0;
        while (*q && *q != ',') q++;
        end = q;
        while (end > start && (end[-1] == ' ' || end[-1] == '\t')) end--;
        if (*q == ',') q++;
        r->text = start;
        r->len = (unsigned int)(end - start);
        p = start;
        if (p < end && (*p == '+' || *p == '-')) {
            if (*p == '-') sign = -1;
            p++;
        }
        while (p < end && *p >= '0' && *p <= '9') {
            n = n * 10UL + (unsigned long)(*p++ - '0');
            digits++;
        }
        if (p < end && *p == '.') {
            fractional = 1;
            p++;
            while (p < end && *p >= '0' && *p <= '9') {
                p++;
                digits++;
            }
        }
        if (digits && p == end) {
            r->is_string = 0;
            r->number = fractional ? mdl_val_ext(start, r->len) :
                                     (float)((long)n * sign);
        } else {
            r->is_string = 1;
        }
        r->rec = rec; r->pos = q; r->status = 1;
        return 0;
    }
}

unsigned int __attribute__((section(".text.radix_str"), used))
mdl_radix_str_ext(int is_hex, float x, unsigned char __far *out)
{
    unsigned int u = (unsigned int)(int)x & 0xffffU;
    unsigned char rev[6];
    int len = 0, i;
    int shift = is_hex ? 4 : 3;
    unsigned int mask = is_hex ? 15U : 7U;
    int maxd = is_hex ? 4 : 6;
    do {
        unsigned int d = u & mask;
        rev[len++] = (unsigned char)(d < 10 ? '0' + d : 'A' + d - 10);
        u >>= shift;
    } while (u && len < maxd);
    if (x < 0.0f) while (len < maxd) rev[len++] = '0';
    for (i = 0; i < len; i++) out[i] = rev[len - i - 1];
    return (unsigned int)len;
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

static float __attribute__((section(".text.val_radix"), noinline))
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
    return seen ? (float)(sign * (long)n) : 0.0f;
}

static float __attribute__((section(".text.val_radix"), noinline))
val_apply_exp(float value, int expsign, int exppower, int sign)
{
    while (exppower > 0 && exppower < 39) {
        value = expsign > 0 ? value * 10.0f : value * 0.1f;
        exppower--;
    }
    return sign < 0 ? -value : value;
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
        exp = exp * 10 + data[j++] - '0';
    }
    if (j == i + 1 || (j == i + 2 &&
        (data[i + 1] == '+' || data[i + 1] == '-'))) return 0;
    *exppower = exp;
    *expsign = esign;
    return 1;
}

float __attribute__((section(".text.val_ext"), used))
mdl_val_ext(const unsigned char __far *data, unsigned int len)
{
    unsigned int i = 0;
    int sign = 1, seen = 0, decimal = 0, expsign = 1, exppower = 0;
    long whole = 0;
    float value = 0.0f, scale = 1.0f;
    while (i < len && (data[i] == ' ' || data[i] == '\t')) i++;
    if (i < len && (data[i] == '+' || data[i] == '-')) {
        if (data[i++] == '-') sign = -1;
    }
    if (i < len && data[i] == '&') {
        unsigned int base = 0;
        i++;
        if (i < len && (data[i] == 'H' || data[i] == 'h')) { base = 16; i++; }
        else if (i < len && (data[i] == 'O' || data[i] == 'o')) { base = 8; i++; }
        if (base) return val_radix_ext(data, len, i, sign, base);
    }
    for (; i < len; i++) {
        unsigned char c = data[i];
        if (c == ' ' || c == '\t') continue;
        if (c >= '0' && c <= '9') {
            if (!decimal) whole = whole * 10L + (c - '0');
            else { scale *= 10.0f; value += (float)(c - '0') / scale; }
            seen = 1;
        } else if (c == '.' && !decimal) decimal = 1;
        else if ((c == 'E' || c == 'e' || c == 'D' || c == 'd') && seen) {
            val_parse_exp(data, len, i, &expsign, &exppower);
            break;
        } else break;
    }
    if (!seen) return 0.0f;
    return val_apply_exp(value + (float)whole, expsign, exppower, sign);
}

float __attribute__((section(".text.mbf_ext"), used))
mdl_mbf_ext(int op, float x, unsigned char __far *p)
{
    if (op == 0) {
        float m;
        unsigned long fraction;
        int exponent = 0, negative = x < 0.0f;
        if (negative) x = -x;
        if (x == 0.0f) { p[0] = p[1] = p[2] = p[3] = 0; return 0.0f; }
        m = x;
        while (m >= 2.0f) { m *= 0.5f; exponent++; }
        while (m < 1.0f) { m *= 2.0f; exponent--; }
        fraction = (unsigned long)((m - 1.0f) * 8388608.0f + 0.5f);
        if (fraction >= 0x800000UL) { fraction = 0; exponent++; }
        p[0] = (unsigned char)fraction;
        p[1] = (unsigned char)(fraction >> 8);
        p[2] = (unsigned char)((fraction >> 16) | (negative ? 0x80 : 0));
        p[3] = (unsigned char)(exponent + 129);
        return 0.0f;
    }
    if (op == 1) {
        unsigned long mantissa;
        int exponent, i, negative;
        if (p[3] == 0) return 0.0f;
        negative = (p[2] & 0x80) != 0;
        mantissa = 0x800000UL | p[0] | ((unsigned long)p[1] << 8) |
                   ((unsigned long)(p[2] & 0x7f) << 16);
        exponent = (int)p[3] - 152;
        x = (float)mantissa;
        for (i = 0; i < exponent; i++) x *= 2.0f;
        for (i = 0; i > exponent; i--) x *= 0.5f;
        return negative ? -x : x;
    }
    {
        float fraction = 0.0f, place = 1.0f / 128.0f;
        int i, exponent = (int)p[7] - 129, negative = (p[6] & 0x80) != 0;
        for (i = 6; i >= 0; i--) {
            fraction += (float)(i == 6 ? (p[i] & 0x7f) : p[i]) * place;
            place /= 256.0f;
        }
        x = 1.0f + fraction;
        for (i = 0; i < exponent; i++) x *= 2.0f;
        for (i = 0; i > exponent; i--) x *= 0.5f;
        return negative ? -x : x;
    }
}

int __attribute__((section(".text.input_parse"), used))
mdl_parse_input_values_ext(const unsigned char __far *input_text,
                           unsigned int length, float __far *values,
                           unsigned int count)
{
    unsigned int pos = 0, item;
    for (item = 0; item < count; item++) {
        unsigned int start, end, n = 0;
        int sign = 1, digits = 0;
        while (pos < length &&
               (input_text[pos] == ' ' || input_text[pos] == '\t')) pos++;
        start = pos;
        while (pos < length && input_text[pos] != ',') pos++;
        end = pos;
        while (end > start &&
               (input_text[end - 1] == ' ' || input_text[end - 1] == '\t')) end--;
        if (start == end) values[item] = 0.0f;
        else {
            if (input_text[start] == '+' || input_text[start] == '-') {
                if (input_text[start++] == '-') sign = -1;
            }
            while (start < end && input_text[start] >= '0' &&
                   input_text[start] <= '9') {
                n = n * 10U + (unsigned int)(input_text[start++] - '0');
                digits++;
            }
            if (!digits || start != end) return -1;
            values[item] = (float)(sign * (int)n);
        }
        if (item + 1 < count) {
            if (pos >= length || input_text[pos] != ',') return -1;
            pos++;
        } else if (pos < length) return -1;
    }
    return 0;
}

int __attribute__((section(".text.kanji_gate"), used))
basic_kanji_data_ext(int service, void __far *request)
{
    if (service == 0)
        return kanji_service((struct BasicKanjiRequest __far *)request);
    if (service == 1)
        return data_service((struct BasicDataRequest __far *)request);
    return -1;
}
