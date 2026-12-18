/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BASIC_COLD_USING_H
#define BASIC_COLD_USING_H
#include "mbf.h"

#define USING_PREFIX_NONE 0
#define USING_PREFIX_DOLLAR 1
#define USING_PREFIX_STAR 2
#define USING_PREFIX_PLUS 3
#define USING_PREFIX_BACKSLASH 4
#define USING_SUFFIX_NONE 0
#define USING_SUFFIX_PLUS 1
#define USING_SUFFIX_MINUS 2
#define USING_MAX_REGION 18

/* Bank-2 numeric extension module services, reached through
   mdl_bank_call (the module gate is at F800:0000; the services
   and their request structs are implemented in
   basic/src/num_ext.c).  USING takes a struct UsingRender,
   DECODE/ENCODE a struct BasicColdMbf and SINGLE_PRINT a
   struct BasicColdSinglePrint, each by far pointer. */
#define BASIC_NUM_SVC_USING        0
#define BASIC_NUM_SVC_DECODE       1
#define BASIC_NUM_SVC_ENCODE       2
#define BASIC_NUM_SVC_SINGLE_PRINT 3
#define BASIC_NUM_SVC_RADIX        4
#define BASIC_NUM_SVC_INPUT_PARSE  5
#define BASIC_NUM_SVC_CONTROL_SCAN 6

struct BasicRadixReq {
    int is_hex;
    mbf32_t x;
    unsigned char __far *out;
    unsigned int result;
};

struct BasicInputParseReq {
    const unsigned char __far *input_text;
    unsigned int length;
    mbf32_t __far *values;
    unsigned int count;
    int result;
};

struct BasicControlScanReq {
    const unsigned char __far *rec;
    unsigned char __far *from;
    const unsigned char __far **end_rec;
    int for_loop;
    unsigned char __far *result;
};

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
    mbf32_t value;
    unsigned int length;
    unsigned char bytes[288];
};

struct BasicColdMbf {
    unsigned char *bytes;
    mbf64_t value;
};

struct BasicColdSinglePrint {
    const mbf32_t __far *value;
    unsigned char __far *buffer;
};

/* The screen editor's per-key request (spec/basic/editor.md):
 * the cold side owns the editor state and applies one key --
 * cursor movement, line adoption from the text plane, and the
 * editing operations -- while the resident side only emits the
 * reported echo (one character and/or a count of BS-space-BS
 * erase triples) and places the cursor when told.  field is the
 * field start as a linear cell (row * 80 + column); home_row is
 * the buffer line's home row (-1 = no line held yet). */
struct BasicColdEditorEdit {
    unsigned char *buf;
    unsigned int max;
    int key;                    /* the key to apply */
    int cx, cy;                 /* the cursor cell */
    int ox, oy;                 /* the buffer span's start cell */
    int field;                  /* the field start cell (linear) */
    int home_row;               /* the buffer line's home row */
    unsigned int len;           /* the buffer's line length */
    unsigned int cur;           /* the cursor's offset in the line */
    unsigned char echo_char;    /* a character to emit, or 0 */
    unsigned char echo_triples; /* BS-space-BS sequences to emit */
    unsigned char cursor_set;   /* the cursor must be placed */
    unsigned char edited;       /* an editing key was applied */
    unsigned char done;         /* the line is submitted */
    unsigned char lf_submits;   /* LF submits as well as CR */
    unsigned char insert_mode;  /* 1 = insert mode, 0 = overwrite */
    unsigned char redraw_tail;  /* re-emit buf[cur..len-1] after edit */
    unsigned char tail_clear;   /* emit trailing space after tail */
};

#endif
