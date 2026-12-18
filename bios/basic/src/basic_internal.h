/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BASIC_INTERNAL_H
#define BASIC_INTERNAL_H
#include <stdint.h>
#include "mbf.h"

#define BASIC_ERR_NUMERIC_OVERFLOW 3
#define BASIC_ERR_INTEGER_DIVZERO 4
#define BASIC_ERR_ILLEGAL_FUNCTION 5
#define BASIC_ERR_TYPE_MISMATCH 9

struct BasicNumericVariable {
    char n0, n1, type;
    mbf32_t v;
    union {
        mbf64_t double_value;
        struct {
            short int_value;
            unsigned char int_dirty;
        };
    };
};

/* Kanji K-function / DATA-item service (resident gate at
   F000:7700, basic/src/gfx_ext.c): the main BASIC bank is
   full, so the kanji character scanner and the DATA item
   scanner live in the bank-2 extension module
   (basic/src/kanji_ext.c) behind this one gate, which
   forwards through the bank pager.  Service 0 takes a
   BasicKanjiRequest, service 1 a BasicDataRequest. */
struct BasicKanjiRequest {
    unsigned char fn;   /* 47h KTYPE, 48h KLEN, 49h KMID$,
                           4Ah KEXT$, 4Bh KINSTR */
    unsigned char error;    /* out: 0 ok, 1 generic,
                               2 illegal function call */
    const unsigned char __far *s;
    unsigned int slen;
    const unsigned char __far *s2;  /* KINSTR pattern */
    unsigned int s2len;
    int a1;     /* KLEN kind / KTYPE byte position /
                   KMID$ start / KEXT$ class / KINSTR start */
    int a2;     /* KMID$ count (-1 = to the end) */
    unsigned char __far *out;   /* KMID$/KEXT$ result */
    unsigned int outlen;        /* out: result length */
    int value;                  /* out: numeric result */
};

struct BasicDataRequest {
    const unsigned char __far *rec; /* in/out: record cursor */
    const unsigned char __far *pos; /* in/out: tail cursor,
                                       0 = between records */
    int status;         /* out: 1 item, 0 exhausted, -1 error */
    int is_string;      /* out: the datum is a string */
    mbf32_t number;       /* out: signed numeric datum */
    const unsigned char __far *text;    /* out: datum text,
                                           in the program image */
    unsigned int len;   /* out: datum text length */
    int val_pending;    /* out: a fractional numeric datum
                           whose value the resident gate
                           completes with mdl_val_ext (the
                           double-precision parse stays
                           resident) */
};

struct BasicDrawRequest {
    int16_t x1, y1, x2, y2;
    int16_t colour, rectangle;
    uint16_t pattern;
    int16_t clip_x1, clip_y1, clip_x2, clip_y2;
};

const unsigned char __far *basic_prog_base(void);
unsigned int basic_prog_cap(void);
unsigned int basic_prog_used(void);
uint16_t basic_ram_end_seg(void);
#ifdef __WATCOMC__
uint16_t basic_disk_c6(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t di);
#pragma aux basic_disk_c6 parm [ax] [bx] [cx] [di] value [ax] modify [ax bx cx dx si di];
#endif
unsigned char __far *basic_near_far(void *pointer);
void basic_prog_store(unsigned int number, const unsigned char *body, int length);
int basic_load(const unsigned char *tokens);
extern char basic_linebuf[];
int basic_run_file(const unsigned char *t);
extern int basic_last_load_ok;
uint16_t basic_get_def_segment(void);
void basic_repl_line(void);
void basic_command_error(unsigned int code);
void basic_clear_vars(void);
void core_list(void);
int core_run(void);
int core_run_from(unsigned int line);
void out_str(const char *s);
void basic_putc(int c);
void out_num(int value);
void out_unum(unsigned int value);
void out_hex(unsigned int value);

typedef int (*basic_cvd_operand_fn)(const unsigned char __far **cursor,
                                   mbf64_t *value);

#endif
