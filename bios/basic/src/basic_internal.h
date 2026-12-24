/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BASIC_INTERNAL_H
#define BASIC_INTERNAL_H
#include <stdint.h>
#include "mbf.h"

/* Resident request for the cold-bank tokenizer gate (F800:402Ch).
   The request lives in the resident stack/data segment; all pointers
   are near offsets in that segment. */
struct BasicTokenizeReq {
    const char *source;
    unsigned char *out;
    int capacity;
    /* The table pointers are far (converted by the gate with
       basic_near_far) so the cold bank can run one far lookup for
       them and for the dynamically registered DISK-BASIC tables
       in the disk_ext module segment (Issue #284); the cold bank
       reads those from the module header itself. */
    const unsigned char __far *kwtab;
    const unsigned char __far *functab;
    int result;
};

/* Request for the cold-bank array-access gate (F800:4030h). */
struct BasicArrayRefReq {
    char a, b;
    uint16_t name_hash;
    char type;
    uint32_t __far *indices;
    unsigned int rank;
    unsigned char __far *raw;
    uint16_t __far *heap_cur;
    uint16_t heap_end;
    int implicit_size;
    mbf32_t __far *result;
};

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
/* Issue #307: request for bank-2 kanji-module service 9, the
   DISK-mode interpreter-top reservation for the resident FEP
   engine block (implemented in kanji_ext.c). */
/* Issue #307 follow-up: request for bank-2 kanji-module
   service 10, the Bytes free computation (out_free_bytes in
   entry.c prints the returned total). */
struct BasicFreeBytesRequest {
    uint32_t total;         /* out: free bytes */
};

struct BasicFepReserveRequest {
    uint16_t flags;         /* 0060:0500h system flags (40h = DISK) */
    uint16_t buffer_end;    /* published interpreter top segment */
};

struct BasicKanjiRequest {
    unsigned char fn;   /* 47h KTYPE, 48h KLEN, 49h KMID$,
                           4Ah KEXT$, 4Bh KINSTR; the kanji
                           service also carries 45h JIS$, 46h
                           KNJ$, 4Ch AKCNV$, 4Dh KACNV$ to the
                           DISK-BASIC resident extension;
                           error 33 = resident not loaded */
    unsigned char error;    /* out: interpreter error number
                               (0 ok, 5 illegal function call,
                               33 feature not available,
                               1 generic) */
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

/* Bank-2 RENUM request (service 2). */
#define BASIC_RENUM_MAX_LINES 128
struct BasicRenumRequest {
    unsigned char __far *prog;
    unsigned int new_start;
    unsigned int old_start;
    unsigned int step;
    int status; /* out: 0 ok, 1 illegal function call / overflow */
    unsigned int old_no[BASIC_RENUM_MAX_LINES];
    unsigned int new_no[BASIC_RENUM_MAX_LINES];
};

/* Bank-2 DRAW macro request (service 3). */
#define BASIC_DRAW_MAX_CMDS 32
struct BasicDrawCmd {
    int16_t x1, y1, x2, y2;
    int16_t colour;
    uint8_t plot;
    uint8_t op;             /* 0=line, 1=rect outline(Q), 2=rect fill(T), 3=paint(P) */
    uint16_t style;
};
struct BasicDrawMacroRequest {
    const unsigned char __far *text;
    unsigned int len;
    unsigned int pos;       /* in/out: parser cursor */
    int16_t x, y;           /* in/out: current graphics position */
    int16_t colour;         /* in/out: current colour */
    int16_t scale;          /* in/out: scale in 1/4 units (default 4) */
    int16_t angle;          /* in/out: 0..3 (90-degree CCW steps) */
    uint16_t line_style;    /* in/out: 16-bit line style (Y) */
    int16_t fill_colour;    /* in/out: fill colour (Z) */
    unsigned int count;     /* out: number of emitted cmds */
    int status;             /* out: 0 done, 1 more, -1 error */
    struct BasicDrawCmd cmds[BASIC_DRAW_MAX_CMDS];
};

/* Bank-2 random file I/O service (service 4: FIELD/LSET/RSET/GET/PUT). */
#define RND_MAX_FIELDS 8
#define RND_REC_SIZE 128
#define RND_MAX_RECS 16
struct RndField { char a, b; unsigned char off, len; };
struct BasicRndRequest {
    int op;                 /* 0=reset, 1=add field, 2=lset, 3=rset, 4=get, 5=put */
    char a, b;
    unsigned int width;     /* FIELD width or GET/PUT rec */
    const unsigned char __far *src;
    unsigned int src_len;
    unsigned char __far *dst;
    unsigned int dst_len;
    unsigned char __far *buf;
    unsigned char __far *store;
    struct RndField __far *fields;
    unsigned char __far *field_cnt;
    unsigned int __far *rec_pos;
    int status;             /* out: 0 ok, 1 error */
};

typedef uint16_t (__far *basic_disk_c6_far_fn)(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t di);

struct BasicDiskIoRequest {
    uint8_t op;             /* 0=getc, 1=read_line, 2=read_field, 3=close, 4=open, 5=kill, 6=name, 7=select */
    uint8_t is_string;
    uint8_t err;
    uint8_t eof;
    uint8_t mode;
    uint8_t fileno;
    uint16_t fcb;
    int16_t pushback;
    int16_t byte_out;
    uint16_t len;
    uint16_t cap;
    unsigned char __far *buf;
    const char __far *fname;
    const char __far *fname2;
    basic_disk_c6_far_fn c6_fn;
};

struct BasicBinIoRequest {
    uint8_t op;             /* 1=BLOAD, 2=BSAVE */
    uint8_t has_offset;
    uint8_t err;
    uint8_t reserved;
    uint16_t seg;
    uint16_t off;
    uint16_t len;
    const char __far *fname;
    const char __far *fname2;
    basic_disk_c6_far_fn c6_fn;
};

struct BasicListRequest {
    const unsigned char __far *p;
    unsigned int total;
    unsigned int pos;
    unsigned int len;
    unsigned char __far *out;
    unsigned int cap;
    const unsigned char __far *kwtab;
    const unsigned char __far *functab;
};

struct BasicDblMathRequest {
    uint8_t fn;             /* 0xbb=SIN, 0x9b=COS, 0xbf=TAN, 0x91=ATN, 0xa0=EXP, 0xaa=LOG, 0xba=SQR */
    int8_t err;             /* in: is_dbl, out: 0 ok, -1 fallback, -3 OV, -4 FC */
    mbf64_t __far *val;
};

const unsigned char __far *basic_prog_base(void);
unsigned int basic_prog_cap(void);
unsigned int basic_prog_used(void);
uint16_t basic_ram_end_seg(void);
#ifdef __WATCOMC__
uint16_t basic_disk_c6(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t di);
#pragma aux basic_disk_c6 parm [ax] [bx] [cx] [di] value [ax] modify [ax bx cx dx si di];
uint16_t basic_disk_c6_dx(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t dx, uint16_t di);
#pragma aux basic_disk_c6_dx parm [ax] [bx] [cx] [dx] [di] value [ax] modify [ax bx cx dx si di];
basic_disk_c6_far_fn basic_disk_c6_far_ptr(void);
int ow_cold_disk_io(void *rq);
#pragma aux ow_cold_disk_io = "db 09Ah" "dw 04034h" "dw 0F800h" parm [ax] value [ax] modify [ax];
uint16_t basic_disk_b4(uint16_t bp_in);
#pragma aux basic_disk_b4 parm [ax] value [ax] modify [ax bx cx dx si di];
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
int basic_disk_ext_call(struct BasicDiskIoRequest *req);
int basic_rnd_ext_call(struct BasicRndRequest *req);
extern int basic_preserve_vars;
void core_list(void);
int basic_kanji_ext_call(int svc_no, void *rq);
void core_list_one(unsigned int target);
int core_run(void);
int core_run_from(unsigned int line);
void out_str(const char *s);
void basic_putc(int c);
void out_num(int value);
void out_unum(unsigned int value);
void out_hex(unsigned int value);

typedef int (*basic_cvd_operand_fn)(const unsigned char __far **cursor,
                                   mbf64_t *value);

/* Shared interpreter state used by the INT C4h dispatcher. */
struct BasicString {
    unsigned char *data;
    unsigned int len;
};

struct BasicStringVariable {
    char n0, n1;
    uint16_t name_hash;
    unsigned char len, data[79];
};

extern unsigned char __far *txt;
extern int err;
extern mbf64_t last_expr_double;
extern mbf32_t last_expr_single;
extern int last_expr_is_double;
extern char variable_type;

mbf32_t expr(void);
void skip_ws(void);
struct BasicString string_value(void);
struct BasicString string_literal(void);
struct BasicString string_atom(void);
int is_string_function_token(void);
int is_string_variable_token(void);
void read_name(char *pa, char *pb, char *ptype);
int read_lineref(unsigned int *out);
const unsigned char __far *find_line(unsigned int no);
mbf32_t __far *variable_pointer(void);
mbf32_t __far *find_var(char a, char b, char type);
struct BasicStringVariable;
struct BasicStringVariable *find_string_var(char a, char b, int create);
unsigned char __far *statement_end(unsigned char __far *cursor);
long rounded_integer_operand(mbf32_t value);
void core_direct_mode(void);
void core_reset_status(void);
extern unsigned int mdl_numeric_format_ext(const mbf32_t __far *,
    const unsigned char __far *, int, unsigned char __far *);
extern unsigned int mdl_numeric_format_double_ext(const mbf64_t __far *,
                                                  unsigned char __far *);
extern unsigned int mdl_radix_str_ext(int, mbf32_t, unsigned char __far *);
extern mbf32_t mdl_val_ext(const unsigned char __far *, unsigned int);
extern mbf64_t mdl_val_double_ext(const unsigned char __far *, unsigned int,
                                  int __far *, int __far *);

#endif
