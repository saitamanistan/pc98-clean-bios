/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BASIC_COLD_USING_H
#define BASIC_COLD_USING_H

#define USING_PREFIX_NONE 0
#define USING_PREFIX_DOLLAR 1
#define USING_PREFIX_STAR 2
#define USING_PREFIX_PLUS 3
#define USING_PREFIX_BACKSLASH 4
#define USING_SUFFIX_NONE 0
#define USING_SUFFIX_PLUS 1
#define USING_SUFFIX_MINUS 2
#define USING_MAX_REGION 18

struct UsingNum {
    unsigned char int_digits;
    unsigned char frac_digits;
    unsigned char prefix;
    unsigned char suffix;
    unsigned char comma;
    unsigned char exponent;
    char layout[USING_MAX_REGION];   /* '#' or ',' per integer slot */
    unsigned char layout_len;
};

/* The longest numeric field has at most 255 fractional positions. */
struct UsingRender {
    const struct UsingNum *number;
    float value;
    unsigned int length;
    unsigned char bytes[288];
};

struct BasicColdMbf {
    unsigned char *bytes;
    double value;
};

struct BasicColdSinglePrint {
    const float __far *value;
    unsigned char __far *buffer;
};

#endif
