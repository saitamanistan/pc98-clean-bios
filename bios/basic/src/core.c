/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */

/* Minimal N88-BASIC(86) interpreter core -- Phase 2 + control flow.
   Statements: PRINT, LIST (via core_list), LET/assignment, END, REM,
   GOTO, FOR/NEXT, IF/THEN (comparisons in the condition),
   GOSUB/RETURN.
   Plus the interactive REPL (core_repl, below): line editing, an
   in-ROM tokenizer, program storage and direct-mode execution.
   Expressions: integer + - * / with parentheses, variables.
   Token streams use the genuine encoding layer (spec section 9):
   space runs 01h-08h, TAB 09h, counted names, integer forms
   0Fh/10h-1Ah/1Ch/0Ch, line references 0Eh, function prefix FFh,
   MBF float literals 1Dh/1Fh (LIST prints them; RUN rejects them).
   Everything else halts with an error marker (honest v1 scope).
   No hardware access here: output goes through the MDL only.

   ARCHITECTURAL RULE: Do NOT add DISK-BASIC-only command or I/O
   implementations to core.c (the 64 KiB ROM-BASIC image is tight).
   Implement DISK-BASIC extensions in disk-basic/disk_ext.c (loaded
   at 1400:0000 from disk-basic.fdi) and keep only minimal dispatch
   hooks here. */
#include "mdl.h"
#include "tokenizer.h"
#include "basic_internal.h"
#include "cold_using.h"
#include <stddef.h>

/* Back Console INS lamp (project-defined cell in the BIOS work area).
   0060:0505h is N88-BASIC's SRV-type work cell and is written by disk
   boot sectors, so it must not be used for the editor insert state. */
#define INS_MODE_CELL 0x000005E0UL

extern unsigned int mdl_numeric_format_ext();
extern int mdl_numeric_store_double_ext();
extern mbf32_t __far *mdl_basic_array_ref_ext();
extern int mdl_parse_input_values_ext();
extern mbf32_t mdl_numeric_math_ext();
extern mbf32_t mdl_mbf_ext();
extern int basic_kanji_data_ext();
extern unsigned int mdl_radix_str_ext();
extern int mdl_basic_strrel_ext();
extern mbf32_t mdl_basic_rnd_ext();
extern mbf32_t mdl_val_ext();
extern mbf64_t mdl_val_double_ext();
extern int mdl_numeric_eval_ext();
extern const unsigned char __far *mdl_basic_control_scan();
extern int mdl_gfx_map_coord_ext();


unsigned int g_prog_seg;              /* set by the cold start / trampoline */

#ifdef __WATCOMC__
void basic_machine_call(uint16_t segment, uint16_t offset, uint16_t count, uint16_t args);
#pragma aux basic_machine_call parm [ax] [dx] [cx] [bx] modify [ax cx dx];
#endif
static uint16_t usr_offsets[10], usr_defined;

#define MAXVAR 32
struct BasicNumericVariable __attribute__((used)) vars[MAXVAR];
#define MAXARRAY 24
#define MAXDIMS 64
#define ARRAYCELLS 2816
static struct BasicArray {
    char n0, n1, type;
    uint16_t name_hash;
    uint16_t base_seg;
    uint16_t para_count;
    uint32_t count;
    unsigned int rank;
    uint32_t dims[MAXDIMS];
} arrays[MAXARRAY];
static uint16_t array_heap_cur;

static uint16_t array_heap_base(void)
{
    return (uint16_t)(g_prog_seg + 0x2000U);
}

static uint16_t array_heap_ensure(void)
{
    if (!array_heap_cur) array_heap_cur = array_heap_base();
    return array_heap_cur;
}

static mbf32_t __far *array_elem_far(uint16_t base_seg, uint32_t elem_idx,
                                     unsigned int stride)
{
    uint32_t byte_off = elem_idx * (uint32_t)(stride * 4U);
    uint16_t seg = (uint16_t)(base_seg + (uint16_t)(byte_off >> 4));
    uint16_t off = (uint16_t)(byte_off & 0x0FU);
    return (mbf32_t __far *)(((uint32_t)seg << 16) | off);
}

static uint32_t basic_array_free(void)
{
    uint16_t cur = array_heap_ensure();
    uint16_t end = basic_ram_end_seg();
    return (end > cur) ? ((uint32_t)(end - cur) << 4) : 0UL;
}
static unsigned char option_base_set, array_base;
static unsigned char input_text[80];
static uint16_t def_segment;
uint16_t basic_get_def_segment(void) { return def_segment; }
static uint16_t rnd_state;
static mbf32_t rnd_last;
typedef mbf32_t (*basic_rnd_ext_fn)(uint16_t __far *, mbf32_t __far *,
                                        int, mbf32_t);
typedef mbf32_t (*basic_numeric_op_ext_fn)(mbf32_t, mbf32_t, unsigned char);
typedef int (*basic_numeric_eval_ext_fn)(unsigned char __far *,
    struct BasicNumericVariable __far *, mbf64_t __far *, mbf32_t __far *,
    const unsigned char __far *, unsigned int *, basic_cvd_operand_fn,
    unsigned char __far *, uint16_t __far *, uint16_t, unsigned char);
typedef int (*basic_numeric_store_double_ext_fn)(
    struct BasicNumericVariable __far *, mbf32_t __far *, mbf32_t,
    const mbf64_t __far *, mbf32_t, int);
unsigned char __far * __attribute__((used)) txt; /* current position in token stream */
int err;
static int col;
static int screen_cols = 80;
static int screen_rows = 25;
mbf64_t last_expr_double;
mbf32_t last_expr_single;
int last_expr_is_double;
static const unsigned char __far *cvd_end;
void out_str(const char *s);
void out_unum(unsigned int u);
static void print_putc(int c);
typedef unsigned int (*basic_numeric_format_ext_fn)(
    const mbf32_t __far *, const unsigned char __far *, int,
    unsigned char __far *);
typedef mbf32_t (*basic_numeric_math_ext_fn)(unsigned char, mbf32_t, mbf32_t,
                                                  int __far *);

/* Numeric runtime errors are kept distinct from parser/subset errors so
   the statement runner can produce the BASIC-visible error text. */
#define ERR_OVERFLOW BASIC_ERR_NUMERIC_OVERFLOW
#define ERR_INT_DIVZERO BASIC_ERR_INTEGER_DIVZERO
#define ERR_ILLEGAL_FUNCTION BASIC_ERR_ILLEGAL_FUNCTION
#define ERR_TYPE_MISMATCH BASIC_ERR_TYPE_MISMATCH
#define ERR_DUPLICATE_DEFINITION 6
#define ERR_SUBSCRIPT_RANGE 7
#define ERR_RETURN_WITHOUT_GOSUB 8
#define ERR_UNDEFINED_FN 10

static int err_fc(void) { out_str("?FC\n"); return 1; }

#define RAISED_ERROR 0x100

static unsigned int error_handler, last_error_code, last_error_line;
static const unsigned char __far *trapped_record;
static unsigned char __far *statement_start;
static unsigned char __far *trapped_statement;

static int has_runtime_error_message(void)
{
    return err >= ERR_OVERFLOW;
}

static int legacy_runtime_error(unsigned int code, const char *message)
{
    if (error_handler) err = RAISED_ERROR | code;
    else out_str(message);
    return 1;
}

static unsigned int error_number(void)
{
    static const unsigned char runtime_codes[] = {6, 11, 5, 10, 9, 3, 13, 18};
    if (err >= RAISED_ERROR) return err & 0xff;
    return runtime_codes[err - ERR_OVERFLOW];
}

#ifdef __WATCOMC__
uint16_t ow_cold_error_text(uint16_t code);
#pragma aux ow_cold_error_text = "db 9Ah, 1Ch, 40h, 00h, 0F8h" parm [ax] value [ax] modify [bx cx dx];
void ow_cold_stmt_end(uint16_t addr);
#pragma aux ow_cold_stmt_end = "db 9Ah, 14h, 40h, 00h, 0F8h" parm [ax] modify [ax bx cx dx];
void ow_cold_ed_gate(uint16_t addr);
#pragma aux ow_cold_ed_gate = "db 9Ah, 28h, 40h, 00h, 0F8h" parm [ax] modify [bx cx dx];
void ow_int_a8(uint16_t ax, uint16_t bx);
#pragma aux ow_int_a8 = "int 0A8h" parm [ax] [bx] modify [ax bx];
#endif

static void error_output(unsigned int code, unsigned int line)
{
    unsigned int offset = code;
    const unsigned char __far *message;
#ifdef __WATCOMC__
    offset = ow_cold_error_text(offset);
#else
    __asm__ volatile ("lcall $0xf800, $0x401c"
                      : "+a" (offset) : : "bx", "cx", "dx", "cc", "memory");
#endif
    message = (const unsigned char __far *)(0xf8000000UL | offset);
    while (*message) print_putc(*message++);
    if (line) {
        print_putc(' '); print_putc('i'); print_putc('n'); print_putc(' ');
        out_unum(line);
    }
    print_putc('\n');
}

static void runtime_error_output(unsigned int line)
{
    error_output(error_number(), line);
}

/* The command-level (direct mode) form of the same display: the
   message text only, no line number. */
void basic_command_error(unsigned int code)
{
    error_output(code, 0);
}

unsigned char __far *statement_end(unsigned char __far *cursor)
{
    unsigned int address = (unsigned int)&cursor;
#ifdef __WATCOMC__
    ow_cold_stmt_end(address);
#else
    __asm__ volatile ("lcall $0xf800, $0x4014"
                      : "+a" (address) : : "bx", "cx", "dx", "cc", "memory");
#endif
    return cursor;
}

static mbf32_t single_saturate(mbf32_t value)
{
    if (mbf_overflow_flag) {
        mbf_overflow_flag = 0;
        print_putc('O'); print_putc('V'); print_putc('\n');
    }
    return value;
}

static mbf32_t runtime_binary(mbf32_t left, mbf32_t right, unsigned char op)
{
    mbf_overflow_flag = 0;
    if (op == 0xF3) return single_saturate(mbf32_add(left, right));
    if (op == 0xF4) return single_saturate(mbf32_sub(left, right));
    if (op == 0xF5) return single_saturate(mbf32_mul(left, right));
    return single_saturate(mbf32_div(left, right));
}
static uint8_t print_com;
static uint8_t com_open;
static uint8_t serial_skip_lf;
#define MAX_DISK_FILES 16
static uint8_t disk_file_mode[MAX_DISK_FILES];
static uint16_t disk_file_fcb[MAX_DISK_FILES];
static uint8_t disk_file_eof[MAX_DISK_FILES];
static int16_t disk_file_pushback[MAX_DISK_FILES];
static uint16_t disk_file_len[MAX_DISK_FILES];
static uint16_t disk_file_pos[MAX_DISK_FILES];
static uint8_t disk_buf_ch, disk_buf_pos, disk_buf_len;
static unsigned char disk_buf[128];
static int disk_select_name(const char *name, uint16_t *fcb_out);
#define kanji_ext_call basic_kanji_ext_call
static uint8_t break_flag;
static uint8_t stop_trap_enabled;
static uint8_t stop_trap_pending;
static const unsigned char __far *stop_trap_record;
static uint8_t help_trap_enabled;
static uint8_t help_trap_pending;
static const unsigned char __far *help_trap_record;
int basic_preserve_vars;
#define MAX_COMMON 16
static struct { char a, b, type; } common_vars[MAX_COMMON];
static unsigned int common_count;

static int is_common_var(char a, char b, char t)
{
    unsigned int k;
    for (k = 0; k < common_count; k++) {
        if (common_vars[k].a == a && common_vars[k].b == b && common_vars[k].type == t)
            return 1;
    }
    return 0;
}
static const unsigned char __far *cont_rec;
static unsigned char __far *cont_txt;
static int last_point_x, last_point_y;
static int last_point_sx, last_point_sy;
static int graphics_foreground = 7;
static int graphics_mode = 3;
static int view_x1, view_y1, view_x2 = 639, view_y2 = 399;
static int view_border_enabled;
static int window_active, window_x1, window_y1, window_x2, window_y2;
typedef int (*basic_strrel_ext_fn)(const unsigned char __far *,
                                         unsigned int *);
typedef int (*basic_relop_ext_fn)(const unsigned char __far *,
                                        unsigned int *);
typedef mbf32_t __far *basic_far_float_ptr;
typedef basic_far_float_ptr (*basic_array_ref_ext_fn)(char, char, uint16_t,
    char, uint32_t __far *, unsigned int, unsigned char __far *,
    uint16_t __far *, uint16_t, int);
typedef int (*basic_dim_stmt_ext_fn)(unsigned char __far *, unsigned char __far *,
    mbf32_t __far *, unsigned int __far *, unsigned int);
static unsigned char string_pool[1024];
static unsigned char str_array_pool[16384];
static unsigned int str_array_used;
static struct BasicStringVariable string_vars[MAXVAR];

#define EXPR_CACHE_SLOTS 8
static unsigned int expr_cache[EXPR_CACHE_SLOTS];
#define VAR_CACHE_SLOTS 64
struct VarCache {
    unsigned int offset;
    unsigned char len;
    unsigned char var_idx;
} var_cache[VAR_CACHE_SLOTS] __attribute__((used));
static struct {
    unsigned char __far *while_token;
    const unsigned char __far *wend_rec;
    unsigned char __far *wend_txt;
} while_pair;
#define ELSE_CACHE_SLOTS 2
static struct {
    unsigned int if_off;
    unsigned int else_off;
} else_cache[ELSE_CACHE_SLOTS];

#define LINE_CACHE_SLOTS 4
static struct {
    unsigned int no;
    const unsigned char __far *rec;
} line_cache[LINE_CACHE_SLOTS];

static void clear_caches(void)
{
    int i;
    for (i = 0; i < EXPR_CACHE_SLOTS; i++) expr_cache[i] = 0;
    for (i = 0; i < VAR_CACHE_SLOTS; i++) var_cache[i].offset = 0;
    for (i = 0; i < ELSE_CACHE_SLOTS; i++) else_cache[i].if_off = 0;
    for (i = 0; i < LINE_CACHE_SLOTS; i++) line_cache[i].rec = 0;
    while_pair.while_token = 0;
}
static unsigned char numeric_format_buffer[32];
static mbf32_t numeric_format_value;
static mbf64_t numeric_format_double_value;
static unsigned int string_used;
static unsigned char def_type_table[26];

#define MAX_USER_FN 16
#define MAX_FN_PARAMS 8
static struct {
    const unsigned char __far *parameters;
    unsigned int name;
} user_functions[MAX_USER_FN];
static unsigned int user_function_count;
static unsigned int user_function_depth;

void basic_clear_vars(void)
{
    int i;
    if (basic_preserve_vars == 1) return;
    for (i = 0; i < MAXVAR; i++) {
        if (basic_preserve_vars != 2 || !is_common_var(vars[i].n0, vars[i].n1, vars[i].type))
            vars[i].n0 = 0;
    }
    for (i = 0; i < sizeof(def_type_table); i++) def_type_table[i] = 0;
    user_function_count = 0;
    error_handler = last_error_code = last_error_line = 0;
    trapped_record = 0;
    cont_rec = 0;
    cont_txt = 0;
    clear_caches();
    for (i = 0; i < MAXVAR; i++) {
        if (basic_preserve_vars != 2 || !is_common_var(string_vars[i].n0, string_vars[i].n1, '$'))
            string_vars[i].n0 = 0;
    }
    for (i = 0; i < MAXARRAY; i++) arrays[i].n0 = 0;
    array_heap_cur = array_heap_base();
    option_base_set = array_base = 0;
    def_segment = 0;
    usr_defined = 0;
    rnd_state = 1;
    rnd_last = MBF32_ZERO;
    string_used = 0;
    str_array_used = 0;
}

static uint32_t basic_var_free(void)
{
    uint32_t used = (uint32_t)string_used + (uint32_t)str_array_used;
    int i;
    for (i = 0; i < MAXVAR && vars[i].n0; i++)
        used += sizeof(struct BasicNumericVariable);
    for (i = 0; i < MAXVAR && string_vars[i].n0; i++)
        used += 4UL + (uint32_t)string_vars[i].len;
    return (used < 63488UL) ? (63488UL - used) : 0UL;
}
static uint8_t print_disk;
static uint16_t disk_save_fcb;
static uint8_t disk_save_err;

static void print_putc(int c) {
#ifdef __WATCOMC__
    if (print_disk) {
        uint16_t rc;
        if (disk_save_err) return;
        if (c == '\n') {
            rc = basic_disk_c6('\r', disk_save_fcb, 0, 0x0007);
            if (rc & 0xFF00u) { disk_save_err = (uint8_t)(rc >> 8); return; }
        }
        rc = basic_disk_c6((uint16_t)(c & 0xFF), disk_save_fcb, 0, 0x0007);
        if (rc & 0xFF00u) disk_save_err = (uint8_t)(rc >> 8);
        return;
    }
#endif
    if (print_com) {
        if (c == '\n') mdl_com_putc('\r');
        mdl_com_putc(c);
    } else mdl_putc(c);
}
void basic_putc(int c) { print_putc(c); }
void out_unum(unsigned int u);

static unsigned char rd(void) { return *txt; }
extern unsigned char adv(void);

void out_str(const char *s) { while (*s) mdl_putc(*s++); }
void out_num(int v) {
    char buf[8]; int i = 0; unsigned int u;
    if (v < 0) { print_putc('-'); u = (unsigned int)(-v); } else u = (unsigned int)v;
    if (u == 0) { print_putc('0'); return; }
    while (u) { buf[i++] = (char)('0' + (u % 10)); u /= 10; }
    while (i) print_putc(buf[--i]);
}
/* Console numeric output for the integer/single-real evaluator. Keep the
   conversion freestanding: the ROM image has no C library. */
static void out_real(mbf32_t x) {
    unsigned int i, length;
    basic_numeric_format_ext_fn format =
        (basic_numeric_format_ext_fn)mdl_numeric_format_ext;
    numeric_format_value = x;
    length = format((const mbf32_t __far *)basic_near_far(&numeric_format_value),
        0, 0, (unsigned char __far *)basic_near_far(numeric_format_buffer));
    for (i = 0; i < length; i++) print_putc(numeric_format_buffer[i]);
    col += length;
}
/* PRINT of a double-valued expression: 16 significant digits with the
   ROM's fixed window and 'D' exponent marker (numeric-model.md). */
extern unsigned int mdl_numeric_format_double_ext(const mbf64_t __far *,
                                                  unsigned char __far *);
static void out_double(mbf64_t x) {
    unsigned int i, length;
    numeric_format_double_value = x;
    length = mdl_numeric_format_double_ext(
        (const mbf64_t __far *)basic_near_far(&numeric_format_double_value),
        (unsigned char __far *)basic_near_far(numeric_format_buffer));
    for (i = 0; i < length; i++) print_putc(numeric_format_buffer[i]);
    col += length;
}
void out_unum(unsigned int u) {
    char buf[8]; int i = 0;
    if (u == 0) { print_putc('0'); return; }
    while (u) { buf[i++] = (char)('0' + (u % 10)); u /= 10; }
    while (i) print_putc(buf[--i]);
}
void out_hex(unsigned int v) {
    char buf[5]; int i = 0;
    if (v == 0) { print_putc('0'); return; }
    while (v) { unsigned int d = v & 0xF; buf[i++] = (char)(d < 10 ? '0' + d : 'A' + d - 10); v >>= 4; }
    while (i) print_putc(buf[--i]);
}

char variable_type;

static char normalized_type(char type)
{
    return type == '%' || type == '#' ? type : '!';
}

static char array_type(char type)
{
    return (type == '%' || type == '#' || type == '$') ? type : '!';
}

long rounded_integer_operand(mbf32_t value);

static void __attribute__((noinline)) sync_int_slot(struct BasicNumericVariable *slot)
{
    if (slot->type == '%' && slot->int_dirty) {
        slot->v = mbf32_from_i32(slot->int_value);
        slot->int_dirty = 0;
    }
}

static void __attribute__((noinline)) sync_var_ptr(mbf32_t __far *target)
{
    unsigned int off = (unsigned int)(unsigned long)target -
                       (unsigned int)(unsigned long)vars;
    if (off < sizeof(vars)) sync_int_slot(&vars[off / sizeof(vars[0])]);
}

static mbf32_t __attribute__((noinline)) read_numeric_cell(mbf32_t __far *vp, char type)
{
    if (type == '%') {
        unsigned int off = (unsigned int)(unsigned long)vp -
                           (unsigned int)(unsigned long)vars;
        if (off < sizeof(vars)) {
            struct BasicNumericVariable *slot = &vars[off / sizeof(vars[0])];
            if (slot->int_dirty) return mbf32_from_i32(slot->int_value);
            return *vp;
        }
        return mbf32_from_i32(*(short __far *)vp);
    }
    return *vp;
}

static void __attribute__((noinline)) store_int_cell(mbf32_t __far *target, short n)
{
    unsigned int off = (unsigned int)(unsigned long)target - (unsigned int)(unsigned long)vars;
    if (off < sizeof(vars)) {
        struct BasicNumericVariable *slot = &vars[off / sizeof(vars[0])];
        slot->int_value = n;
        slot->int_dirty = 1;
    } else {
        *(short __far *)target = n;
    }
}

static void store_numeric(mbf32_t __far *target, char type, mbf32_t value)
{
    if (type == '%') {
        long n = rounded_integer_operand(value);
        if (!err) store_int_cell(target, (short)n);
    } else if (type == '#') {
        basic_numeric_store_double_ext_fn store =
            (basic_numeric_store_double_ext_fn)mdl_numeric_store_double_ext;
        if (!store(vars, target, value, (const mbf64_t __far *)0,
                   single_saturate(value), 0)) err = 1;
    } else {
        *target = single_saturate(value);
    }
}

static void store_double(mbf32_t __far *target, mbf32_t projection)
{
    basic_numeric_store_double_ext_fn store =
        (basic_numeric_store_double_ext_fn)mdl_numeric_store_double_ext;
    if (!store(vars, target, MBF32_ZERO,
               (const mbf64_t __far *)&last_expr_double,
               single_saturate(projection), 1)) err = 1;
}

static uint16_t last_name_hash;
static uint16_t vars_hash[MAXVAR];

mbf32_t __far *find_var(char a, char b, char type) {
    int i;
    type = normalized_type(type);
    for (i = 0; i < MAXVAR; i++) {
        if (vars[i].n0 == a && vars[i].n1 == b &&
            vars_hash[i] == last_name_hash && vars[i].type == type) {
            sync_int_slot(&vars[i]);
            return &vars[i].v;
        }
        if (vars[i].n0 == 0) {
            vars[i].n0 = a; vars[i].n1 = b;
            vars_hash[i] = last_name_hash;
            vars[i].type = type; vars[i].v = MBF32_ZERO; vars[i].double_value = MBF64_ZERO;
            return &vars[i].v;
        }
    }
    err = 1; return &vars[0].v;
}

struct BasicStringVariable *find_string_var(char a, char b, int create)
{
    int i;
    for (i = 0; i < MAXVAR; i++) {
        if (string_vars[i].n0 == a && string_vars[i].n1 == b &&
            string_vars[i].name_hash == last_name_hash)
            return &string_vars[i];
        if (create && string_vars[i].n0 == 0) {
            string_vars[i].n0 = a;
            string_vars[i].n1 = b;
            string_vars[i].name_hash = last_name_hash;
            string_vars[i].len = 0;
            return &string_vars[i];
        }
    }
    err = 1;
    return &string_vars[0];
}

/* whitespace in the token stream: space runs 01h-08h, TAB 09h,
   space-run-of-10 0Ah */
extern void skip_ws(void);
#define FAST_SKIP_WS() do { if ((unsigned char)(*txt - 1) < 0x0A) skip_ws(); } while (0)
#ifdef __WATCOMC__
#define FAST_ADV() (txt++)
#else
#define FAST_ADV() __asm__ volatile ("incw %0" : "+m"(txt) : : "cc")
#endif
static mbf32_t expr_single(void);
mbf32_t expr(void);
static int __attribute__((noinline)) try_int_expr(long *out);
static long __attribute__((noinline)) expr_i32(void);
static int __attribute__((noinline)) expr_int(void);

/* counted name: first char, count byte, that many chars, optional
   type suffix; variable identity is the first two chars (v1 scope).
   Without an explicit suffix the DEF-type declaration decides
   (corpus st15: DEFINT I-N / DEFDBL D / DEFSTR S). */
void read_name(char *pa, char *pb, char *ptype) {
    char a = (char)adv(), b = 0;
    char type = '!';
    unsigned char cnt = adv();
    uint16_t h = 21661U;
    int k;
    for (k = 0; k < cnt; k++) {
        char c = (char)adv();
        if (k == 0) b = c;
        h = (uint16_t)((h ^ (unsigned char)c) * 16777U);
    }
    last_name_hash = (uint16_t)(h ^ cnt);
    if (rd() == '$' || rd() == '%' || rd() == '!' || rd() == '#') type = (char)adv();
    else {
        unsigned char d = (unsigned char)(a >= 'a' && a <= 'z' ? a - 'a' + 'A' : a);
        if (d >= 'A' && d <= 'Z' && def_type_table[d - 'A']) type = (char)def_type_table[d - 'A'];
    }
    *pa = a; *pb = b;
    *ptype = type;
}
static struct VarCache * __attribute__((noinline)) find_var_cache(unsigned long location)
{
    unsigned int offset = (unsigned int)location;
    if ((unsigned int)(location >> 16) == g_prog_seg && offset)
        return &var_cache[(offset ^ (offset >> 7)) & (VAR_CACHE_SLOTS - 1)];
    return 0;
}

static struct BasicNumericVariable *lookup_scalar_cached(void)
{
    unsigned long location = (unsigned long)txt;
    struct VarCache *vc = find_var_cache(location);
    if (vc && vc->offset == (unsigned int)location && !(vc->var_idx & 0x80)) {
        txt += vc->len;
        return &vars[vc->var_idx];
    }
    return 0;
}

static struct BasicNumericVariable *cache_scalar(unsigned long location,
                                                 mbf32_t __far *cell)
{
    unsigned char idx = (unsigned char)(((unsigned int)(unsigned long)cell -
                         (unsigned int)(unsigned long)vars) / sizeof(vars[0]));
    struct VarCache *vc = !err ? find_var_cache(location) : 0;
    if (vc) {
        unsigned int len = (unsigned int)(unsigned long)txt - (unsigned int)location;
        if (len < 255) {
            vc->offset = (unsigned int)location;
            vc->len = (unsigned char)len;
            vc->var_idx = idx;
        }
    }
    return &vars[idx];
}

mbf32_t __far *variable_pointer(void) {
    char a, b, type;
    unsigned long location = (unsigned long)txt;
    unsigned int offset = (unsigned int)location;
    struct VarCache *vc = find_var_cache(location);
    if (vc && vc->offset == offset) {
        if (!(vc->var_idx & 0x80)) {
            struct BasicNumericVariable *slot = &vars[vc->var_idx];
            txt += vc->len;
            variable_type = slot->type;
            sync_int_slot(slot);
            return &slot->v;
        } else {
            struct BasicArray *ap = &arrays[vc->var_idx & 0x7f];
            long iv;
            unsigned char __far *saved = txt;
            txt += vc->len;
            if (rd() == '(') {
                adv();
                if (try_int_expr(&iv)) {
                    skip_ws();
                    if (rd() == ')') {
                        adv();
                        iv -= array_base;
                        if ((unsigned long)iv >= ap->dims[0]) {
                            err = ERR_SUBSCRIPT_RANGE;
                            return &vars[0].v;
                        }
                        variable_type = ap->type;
                        return array_elem_far(ap->base_seg, (uint32_t)iv, (ap->type == '#' ? 2U : 1U));
                    }
                }
            }
            txt = saved;
        }
    }
    read_name(&a, &b, &type);
    variable_type = normalized_type(type);
    skip_ws();
    if (rd() == '(') {
        uint16_t name_hash = last_name_hash;
        uint32_t indices[MAXDIMS];
        unsigned int rank = 0;
        unsigned int lparen_off = (unsigned int)(unsigned long)txt;
        adv();
        for (;;) {
            long iv;
            if (try_int_expr(&iv)) {
                if (iv < 0 || rank == MAXDIMS) { err = 1; return &vars[0].v; }
                indices[rank++] = (uint32_t)iv;
            } else {
                mbf32_t sub = expr();
                int32_t isub = mbf32_to_i32(sub);
                if (mbf32_cmp(sub, MBF32_ZERO) < 0 ||
                    mbf32_cmp(sub, mbf32_from_i32(isub)) != 0 ||
                    rank == MAXDIMS) { err = 1; return &vars[0].v; }
                indices[rank++] = (uint32_t)isub;
            }
            skip_ws();
            if (rd() == ')') { adv(); break; }
            if (rd() != ',') { err = 1; return &vars[0].v; }
            adv();
        }
        {
            unsigned int i;
            for (i = 0; i < rank; i++) {
                if (indices[i] < (uint32_t)array_base) { err = ERR_SUBSCRIPT_RANGE; return &vars[0].v; }
                indices[i] -= (uint32_t)array_base;
            }
            array_heap_ensure();
            basic_array_ref_ext_fn ref = (basic_array_ref_ext_fn)mdl_basic_array_ref_ext;
            mbf32_t __far *v = ref(a, b, name_hash, normalized_type(type), indices, rank,
                                 (unsigned char __far *)arrays,
                                 (uint16_t __far *)basic_near_far(&array_heap_cur),
                                 basic_ram_end_seg(),
                                 11 - array_base);
            if (!v) { err = ERR_SUBSCRIPT_RANGE; return &vars[0].v; }
            variable_type = normalized_type(type);
            if (vc && rank == 1 && lparen_off - offset < 255) {
                struct BasicArray *ap;
                for (ap = arrays; ap < arrays + MAXARRAY && ap->n0; ap++) {
                    if (ap->n0 == a && ap->n1 == b &&
                        ap->name_hash == name_hash &&
                        ap->type == variable_type && ap->rank == 1) {
                        vc->offset = offset;
                        vc->len = (unsigned char)(lparen_off - offset);
                        vc->var_idx = (unsigned char)((ap - arrays) | 0x80);
                        break;
                    }
                }
            }
            return v;
        }
    }
    return &cache_scalar(location, find_var(a, b, variable_type))->v;
}
struct BasicString string_value(void);
struct BasicString string_literal(void);

typedef int (*basic_input_parse_ext_fn)(const unsigned char __far *,
                                              unsigned int, mbf32_t __far *,
                                              unsigned int);

static int parse_input_values(unsigned int length, mbf32_t *values,
                              unsigned int count)
{
    basic_input_parse_ext_fn parse = (basic_input_parse_ext_fn)mdl_parse_input_values_ext;
    return parse((const unsigned char __far *)basic_near_far(input_text),
                 length, (mbf32_t __far *)basic_near_far(values), count);
}

static unsigned int read_serial_record(void)
{
    unsigned int length = 0;
    int ch;
    while ((ch = mdl_com_getc()) >= 0) {
        if (serial_skip_lf) {
            serial_skip_lf = 0;
            if (ch == '\n') continue;
        }
        if (ch == '\r') { serial_skip_lf = 1; break; }
        if (ch == '\n') break;
        if (length < sizeof(input_text) - 1)
            input_text[length++] = (unsigned char)ch;
    }
    return length;
}

static struct BasicDiskIoRequest disk_req;

static int disk_req_call(uint8_t op)
{
#ifdef __WATCOMC__
    disk_req.op = op;
    disk_req.err = 0;
    disk_req.c6_fn = basic_disk_c6_far_ptr();
    if (!basic_disk_ext_call(&disk_req)) {
        if (disk_req.err) err = RAISED_ERROR | (int)disk_req.err;
        return 0;
    }
    return 1;
#else
    (void)op;
    return 0;
#endif
}

static int disk_req_fname(uint8_t op, const char *fn)
{
    disk_req.fname = (const char __far *)basic_near_far((void *)fn);
    return disk_req_call(op);
}

static int disk_io_call(int ch, uint8_t op, int is_string)
{
#ifdef __WATCOMC__
    int ok;
    if (ch < 0 || ch >= MAX_DISK_FILES || !disk_file_mode[ch]) return -1;
    disk_req.is_string = (uint8_t)is_string;
    disk_req.eof = disk_file_eof[ch];
    disk_req.fcb = disk_file_fcb[ch];
    disk_req.pushback = disk_file_pushback[ch];
    disk_req.byte_out = -1;
    disk_req.len = 0;
    disk_req.cap = (uint16_t)(op == 18 ? sizeof(disk_buf) : sizeof(input_text) - 1);
    disk_req.buf = (unsigned char __far *)basic_near_far(op == 18 ? disk_buf : input_text);
    ok = disk_req_call(op);
    disk_file_eof[ch] = disk_req.eof;
    disk_file_pushback[ch] = disk_req.pushback;
    if (op == 0) return disk_req.byte_out;
    return ok;
#else
    (void)ch; (void)op; (void)is_string;
    return -1;
#endif
}

static int disk_file_close_channel(int ch)
{
    int ok;
    if (ch < 0 || ch >= MAX_DISK_FILES || !disk_file_mode[ch]) return 0;
    ok = disk_io_call(ch, 3, 0);
    if (disk_buf_ch == (uint8_t)ch) disk_buf_ch = 0;
    disk_file_mode[ch] = 0;
    return ok ? 0 : 1;
}

static void close_all_files(void)
{
    int i;
    if (com_open) { mdl_com_close(); com_open = 0; }
    for (i = 1; i < MAX_DISK_FILES; i++) {
        if (disk_file_mode[i]) (void)disk_file_close_channel(i);
    }
    err = 0;
}

static int disk_file_getc(int ch)
{
    int b;
    if (disk_file_pushback[ch] >= 0) {
        b = disk_file_pushback[ch];
        disk_file_pushback[ch] = -1;
        goto got;
    }
    if (disk_buf_ch != (uint8_t)ch || disk_buf_pos >= disk_buf_len) {
        if (disk_file_eof[ch]) return -1;
        disk_buf_ch = 0;
        if (disk_io_call(ch, 18, 0) != 1) return -1;
        disk_buf_ch = (uint8_t)ch;
        disk_buf_pos = 0;
        disk_buf_len = (uint8_t)disk_req.len;
    }
    b = disk_buf[disk_buf_pos++];
got:
    disk_file_pos[ch]++;
    return b;
}

static int disk_file_read_line(int ch, unsigned int *len_out)
{
    int ok = disk_io_call(ch, 1, 0) == 1;
    if (len_out) *len_out = disk_req.len;
    return ok;
}

static int disk_file_read_field(int ch, unsigned int *len_out, int is_string)
{
    int ok = disk_io_call(ch, 2, is_string) == 1;
    if (len_out) *len_out = disk_req.len;
    return ok;
}

static int raise_err(int code)
{
    err = RAISED_ERROR | code;
    return 1;
}

static int raise_fc(void)
{
    err = ERR_ILLEGAL_FUNCTION;
    return 1;
}

static int is_com_device(const char *s)
{
    return (s[0] | 0x20) == 'c' && (s[1] | 0x20) == 'o' && (s[2] | 0x20) == 'm' &&
           ((s[3] == ':' && s[4] == 0) || (s[3] == '1' && s[4] == ':' && s[5] == 0));
}

static int parse_io_channel(int want_write, int require_comma, int *is_com)
{
    int ch;
    adv();
    ch = expr_int();
    if (err) return -1;
    if (ch < 1 || ch >= MAX_DISK_FILES) return -raise_err(52);
    skip_ws();
    if (require_comma) {
        if (rd() != ',') return -raise_err(2);
        adv(); skip_ws();
    }
    *is_com = 0;
    if (ch == 1 && com_open) {
        *is_com = 1;
        return ch;
    }
    if (disk_file_mode[ch]) {
        if (want_write ? (disk_file_mode[ch] != 'o' && disk_file_mode[ch] != 'a')
                       : (disk_file_mode[ch] != 'i')) {
            err = RAISED_ERROR | 59;
            return -1;
        }
        return ch;
    }
    err = RAISED_ERROR | (ch == 1 ? 2 : 60);
    return -1;
}

static struct BasicString __far *string_array_cell(char a, char b, uint16_t name_hash)
{
    uint32_t indices[MAXDIMS];
    unsigned int rank = 0;
    basic_array_ref_ext_fn ref = (basic_array_ref_ext_fn)mdl_basic_array_ref_ext;
    mbf32_t __far *cell;
    adv();
    for (;;) {
        long iv = expr_i32();
        if (err || iv < array_base || rank == MAXDIMS) { err = ERR_SUBSCRIPT_RANGE; return 0; }
        indices[rank++] = (uint32_t)(iv - array_base);
        skip_ws();
        if (rd() == ')') { adv(); break; }
        if (rd() != ',') { err = 1; return 0; }
        adv();
    }
    array_heap_ensure();
    cell = ref(a, b, name_hash, '$', indices, rank,
               (unsigned char __far *)arrays,
               (uint16_t __far *)basic_near_far(&array_heap_cur),
               basic_ram_end_seg(), 11 - array_base);
    if (!cell) { err = ERR_SUBSCRIPT_RANGE; return 0; }
    return (struct BasicString __far *)cell;
}

static int st_dim(void)
{
    basic_array_ref_ext_fn ref = (basic_array_ref_ext_fn)mdl_basic_array_ref_ext;
    array_heap_ensure();
    for (;;) {
        char a, b, type;
        uint16_t name_hash;
        uint32_t dims[MAXDIMS];
        unsigned int rank = 0;
        skip_ws();
        if (!(rd() >= 'A' && rd() <= 'Z')) { err = 1; return 1; }
        read_name(&a, &b, &type);
        name_hash = last_name_hash;
        if (err) { err = 1; return 1; }
        skip_ws();
        if (rd() != '(') { err = 1; return 1; }
        adv();
        for (;;) {
            long iv = expr_i32();
            if (err || iv < array_base || rank == MAXDIMS) { err = 1; return 1; }
            dims[rank++] = (uint32_t)(iv - array_base) + 1UL;
            skip_ws();
            if (rd() == ')') { adv(); break; }
            if (rd() != ',') { err = 1; return 1; }
            adv();
        }
        if (!ref(a, b, name_hash, array_type(type), dims, rank,
                 (unsigned char __far *)arrays,
                 (uint16_t __far *)basic_near_far(&array_heap_cur),
                 basic_ram_end_seg(), -1)) {
            return raise_err(7);
        }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    clear_caches();
    return 0;
}

static int st_erase(void)
{
    for (;;) {
        char a, b, type, atype;
        uint16_t name_hash, base, paras, p;
        int slot = -1;
        unsigned int i;
        skip_ws();
        if (!(rd() >= 'A' && rd() <= 'Z')) { err = 1; return 1; }
        read_name(&a, &b, &type);
        if (err) { err = 1; return 1; }
        name_hash = last_name_hash;
        atype = array_type(type);
        for (i = 0; i < MAXARRAY && arrays[i].n0; i++) {
            if (arrays[i].n0 == a && arrays[i].n1 == b &&
                arrays[i].name_hash == name_hash && arrays[i].type == atype) {
                slot = (int)i;
                break;
            }
        }
        if (slot < 0) return raise_fc();
        base = arrays[slot].base_seg;
        paras = arrays[slot].para_count;
        for (p = base; p + paras < array_heap_cur; p++) {
            const uint32_t __far *s = (const uint32_t __far *)((uint32_t)(p + paras) << 16);
            uint32_t __far *d = (uint32_t __far *)((uint32_t)p << 16);
            d[0] = s[0]; d[1] = s[1]; d[2] = s[2]; d[3] = s[3];
        }
        array_heap_cur = (uint16_t)(array_heap_cur - paras);
        for (i = (unsigned int)slot; i + 1U < MAXARRAY; i++)
            arrays[i] = arrays[i + 1U];
        arrays[MAXARRAY - 1U].n0 = 0;
        for (i = 0; i < MAXARRAY && arrays[i].n0; i++) {
            if (arrays[i].base_seg > base) arrays[i].base_seg = (uint16_t)(arrays[i].base_seg - paras);
        }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    clear_caches();
    return 0;
}

static int st_option(void)
{
    int base;
    skip_ws();
    if (rd() != 'B' || txt[1] != 3 || txt[2] != 'A' ||
        txt[3] != 'S' || txt[4] != 'E') { err = 1; return 1; }
    txt += 5;
    skip_ws();
    if (rd() != 0x10 && rd() != 0x11) { err = 1; return 1; }
    base = adv() - 0x10;
    skip_ws();
    if (rd() && rd() != ':' && rd() != 0x99) { err = 1; return 1; }
    if (option_base_set || arrays[0].n0) { err = ERR_DUPLICATE_DEFINITION; return 1; }
    option_base_set = 1;
    array_base = base;
    return 0;
}

/* The console line editor (spec/basic/editor.md), shared by the Ok
   prompt and console INPUT.  The screen is the buffer: the cursor
   keys (console codes 1Ch-1Fh) move the cursor over the displayed
   text, and an editing key or Return first adopts the logical line
   under the cursor -- gathered from the text plane by the cold
   bank (gate 0x4028) -- into the line buffer, so editing a listed
   line and submitting it behaves like editing fresh input.  In the
   buffer, printable bytes and TAB are written at the cursor
   (overwrite, the genuine default mode), BS deletes the character
   left of the cursor, DEL the character at it, CTRL+E deletes from
   the cursor to the end of the line and CTRL+U the whole line;
   CTRL+K homes the cursor to the screen origin and CTRL+X moves it
   to the end of the line's text.  A deletion left of the cursor
   echoes one BS-space-BS erase sequence per character; the adopted
   line's displayed tail is not rewritten.  Return gathers and
   submits the line containing the cursor.  Insert mode is not
   implemented; BREAK inside the editor is break.md's contract, so
   CTRL+C is ignored here like the other unassigned control keys.
   lf_submits keeps console INPUT's long-standing LF-ends-the-line
   behaviour; the prompt submits on CR only.  Returns the line
   length; buf is NUL-terminated. */
#define EDIT_COLS 80
#define EDIT_ROWS 24

/* The shape of the last edit_read_line submit: whether the
 * line was gathered from a roamed-to screen line, and whether
 * any editing key was applied during the read.  core_repl uses
 * them for its newline (see spec/basic/editor.md). */
static int edit_roamed, edit_edited, edit_next_row;

/* The editor's cold gate: the cold bank owns the editor state
 * and applies each key (see cold_using.h); the resident side
 * only emits the reported echo and places the cursor. */
static void __attribute__((noinline)) ed_gate(struct BasicColdEditorEdit *req)
{
    struct BasicColdEditorEdit *address = req;
#ifdef __WATCOMC__
    ow_cold_ed_gate((uint16_t)(uintptr_t)address);
#else
    __asm__ volatile ("lcall $0xf800, $0x4028"
                      : "+a" (address)
                      : : "bx", "cx", "dx", "cc", "memory");
#endif
}

static void ed_erase1(void)
{
    mdl_putc(0x08);
    mdl_putc(' ');
    mdl_putc(0x08);
}

static unsigned int edit_read_line(unsigned char *buf, unsigned int max,
                                   int lf_submits)
{
    struct BasicColdEditorEdit req;
    req.buf = buf;
    req.max = max;
    req.lf_submits = (unsigned char)lf_submits;
    mdl_get_cursor(&req.cx, &req.cy);
    if (req.cy >= EDIT_ROWS) req.cy = EDIT_ROWS - 1;
    req.ox = req.cx;
    req.oy = req.cy;
    req.field = req.cy * EDIT_COLS + req.cx;
    req.home_row = -1;
    req.len = 0;
    req.cur = 0;
    req.edited = 0;
    req.insert_mode = 0;
    *(volatile uint8_t __far *)INS_MODE_CELL = 0;
    for (;;) {
        req.key = mdl_getkey();
    fep_offer:
        if (*(volatile uint16_t __far *)0x00601432UL) {
            /* Issue #307: the resident FEP gate is present;
             * offer the key to its pump (block segment at
             * 0060:1430h, key entry at block+4).  0xFFFF =
             * consumed, 0 = process the key as-is, anything
             * else is the replacement key to process. */
            uint16_t seg = *(volatile uint16_t __far *)0x00601430UL;
            uint16_t (__far *gate)(uint16_t, uint16_t);
            uint16_t r;
            *(uint32_t *)&gate = ((uint32_t)seg << 16) | 4u;
            r = gate((uint16_t)req.key, seg);
            if (r == 0xFFFF) { req.key = 0; goto fep_offer; }
            if (r) req.key = (int)r;
        }
        {
            int kiko_handled = 0;
            if (*(volatile uint16_t __far *)0x00601432UL) {
                uint16_t seg = *(volatile uint16_t __far *)0x00601430UL;
                if (*(volatile uint8_t __far *)(((uint32_t)seg << 16) | 0x2Du) == 0xE9u) {
                    int (__far *kiko)(struct BasicColdEditorEdit __far *);
                    *(uint32_t *)&kiko = ((uint32_t)seg << 16) | 0x2Du;
                    kiko_handled = kiko((struct BasicColdEditorEdit __far *)&req);
                }
            }
            if (kiko_handled != 1)
                ed_gate(&req);
            *(volatile uint8_t __far *)INS_MODE_CELL = req.insert_mode;
            if (req.echo_char) mdl_putc(req.echo_char);
            while (req.echo_triples) {
                req.echo_triples--;
                ed_erase1();
            }
            if (req.cursor_set) mdl_set_cursor(req.cx, req.cy);
            if (req.redraw_tail) {
                unsigned int i;
                if (kiko_handled == 1) {
                    mdl_set_cursor(req.ox, req.oy);
                    mdl_putc(0x1B);
                    mdl_putc('H');
                    for (i = 0; i < req.len; i++) mdl_putc(req.buf[i]);
                    if (req.tail_clear) {
                        mdl_putc(0x1B);
                        mdl_putc('H');
                        mdl_putc(' ');
                        mdl_putc(' ');
                    }
                } else {
                    for (i = req.cur; i < req.len; i++) mdl_putc(req.buf[i]);
                    if (req.tail_clear) mdl_putc(' ');
                }
                mdl_set_cursor(req.cx, req.cy);
            }
        }
        if (req.done) {
            *(volatile uint8_t __far *)INS_MODE_CELL = 0;
            buf[req.len] = 0;
            edit_roamed = req.home_row != -1;
            edit_edited = req.edited;
            edit_next_row = req.len
                ? (req.oy * EDIT_COLS + req.ox + (int)req.len - 1)
                      / EDIT_COLS + 1
                : req.oy;
            return req.len;
        }
        if ((req.key & 0xFF00) == 0x100) {
            /* Issue #307: that key was a staged FEP byte;
             * the gate may hold more -- poll it again
             * before reading a physical key. */
            req.key = 0;
            goto fep_offer;
        }
    }
}

static int st_input(void)
{
    unsigned int i, count = 0, j;
    unsigned int sep = 0;
    struct BasicString prompt;
    mbf32_t __far *targets[MAXVAR];
    struct BasicStringVariable *string_targets[MAXVAR];
    char target_types[MAXVAR];
    mbf32_t values[MAXVAR];
    int has_string_target = 0;
    int serial_mode = 0;
    int disk_ch = 0;
    prompt.data = 0; prompt.len = 0;
    skip_ws();
    if (rd() == '#') {
        int ch = parse_io_channel(0, 1, &serial_mode);
        if (ch < 0) return 1;
        if (!serial_mode) disk_ch = ch;
    } else if (rd() == '"') {
        prompt = string_literal();
        skip_ws();
        if (rd() == ';' || rd() == ',') sep = adv();
        else { err = 1; return 1; }
    }
    for (;;) {
        unsigned char __far *saved;
        char a = 0, b = 0, declared_type = '!';
        skip_ws();
        if (count == MAXVAR) { err = 1; return 1; }
        saved = txt;
        if (rd() >= 'A' && rd() <= 'Z') read_name(&a, &b, &declared_type);
        txt = saved;
        if (declared_type == '$') {
            char ignored_a, ignored_b, ignored_type;
            read_name(&ignored_a, &ignored_b, &ignored_type);
            if (rd() == '(') { err = 1; return 1; }
            targets[count] = (mbf32_t __far *)0;
            target_types[count] = '$';
            string_targets[count] = find_string_var(a, b, 1);
            has_string_target = 1;
        } else {
            targets[count] = variable_pointer();
            target_types[count] = variable_type;
            string_targets[count] = (struct BasicStringVariable *)0;
        }
        if (err) return 1;
        count++;
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    if (disk_ch) {
        for (i = 0; i < count; i++) {
            unsigned int flen = 0;
            if (!disk_file_read_field(disk_ch, &flen, target_types[i] == '$')) return 1;
            if (target_types[i] == '$') {
                struct BasicStringVariable *target = string_targets[i];
                target->len = (unsigned char)flen;
                for (j = 0; j < flen; j++) target->data[j] = input_text[j];
            } else {
                if (parse_input_values(flen, &values[i], 1) != 0) return raise_err(2);
                store_numeric(targets[i], target_types[i], values[i]);
                if (err) return 1;
            }
        }
        return 0;
    } else {
    if (has_string_target && count != 1) { err = 1; return 1; }
    for (;;) {
        if (serial_mode) {
            i = read_serial_record();
            input_text[i] = 0;
        } else {
            for (j = 0; j < prompt.len; j++) mdl_putc(prompt.data[j]);
            col = prompt.len;
            if (!prompt.data || sep == ';') { mdl_putc('?'); col++; }
            if (!prompt.data || sep == ';') { mdl_putc(' '); col++; }
            i = edit_read_line(input_text, sizeof(input_text) - 1, 1);
            mdl_putc('\n'); col = 0;
        }
        if (has_string_target) {
            unsigned int start = 0, length = i;
            struct BasicStringVariable *target = string_targets[0];
            if (length >= 2 && input_text[0] == '"' && input_text[length - 1] == '"') {
                start = 1; length -= 2;
            }
            target->len = (unsigned char)length;
            for (j = 0; j < length; j++) target->data[j] = input_text[start + j];
            break;
        }
        if (parse_input_values(i, values, count) == 0) break;
        if (serial_mode) { err = 1; return 1; }
        out_str("?Redo from start\n");
    }
    }
    if (has_string_target) return 0;
    for (i = 0; i < count; i++) {
        store_numeric(targets[i], target_types[i], values[i]);
        if (err) return 1;
    }
    return 0;
}

/* Single-precision elementary functions. The ROM's elementary-function
   ABI is not used here; these bounded series keep the implementation
   freestanding and are refined against numeric regression cases. */
static mbf32_t absf(mbf32_t x) { return mbf32_abs(x); }
static mbf32_t numeric_math_ext(unsigned char operation, mbf32_t left, mbf32_t right)
{
    basic_numeric_math_ext_fn call =
        (basic_numeric_math_ext_fn)mdl_numeric_math_ext;
    return call(operation, left, right,
                (int __far *)basic_near_far(&err));
}
static mbf32_t sqrtf_soft(mbf32_t x) {
    if (mbf32_is_neg(x)) { err = 1; return MBF32_ZERO; }
    if (mbf32_is_zero(x)) return MBF32_ZERO;
    return numeric_math_ext(4, x, MBF32_ZERO);
}
static mbf32_t sinf_soft(mbf32_t x) {
    return numeric_math_ext(1, x, MBF32_ZERO);
}
static mbf32_t cosf_soft(mbf32_t x) {
    return sinf_soft(mbf32_add(x, MBF32_HALF_PI));
}
static mbf32_t atanf_soft(mbf32_t x) {
    return numeric_math_ext(0, x, MBF32_ZERO);
}
static mbf32_t expf_soft(mbf32_t x) {
    return numeric_math_ext(3, x, MBF32_ZERO);
}
static mbf32_t logf_soft(mbf32_t x) {
    return numeric_math_ext(2, x, MBF32_ZERO);
}
static mbf32_t intf_soft(mbf32_t x) {
    long n = mbf32_to_i32(x);
    mbf32_t fn = mbf32_from_i32(n);
    if (mbf32_cmp(fn, x) > 0) { n--; fn = mbf32_from_i32(n); }
    return fn;
}
static mbf32_t powf_soft(mbf32_t x, mbf32_t y) {
    long n = mbf32_to_i32(y);
    if (mbf32_is_zero(x) && mbf32_is_zero(y)) return MBF32_ONE;
    if (mbf32_is_zero(x) && mbf32_cmp(y, 0x81800000UL) == 0) {
        print_putc('/'); print_putc('0'); print_putc('\n');
        return MBF32_MAX;
    }
    if (mbf32_cmp(mbf32_from_i32(n), y) == 0 && n >= -127 && n <= 127) {
        return numeric_math_ext(5, x, y);
    }
    if (mbf32_is_neg(x)) { err=ERR_ILLEGAL_FUNCTION; return MBF32_ZERO; }
    if (mbf32_is_zero(x)) { err=ERR_ILLEGAL_FUNCTION; return MBF32_ZERO; }
    return numeric_math_ext(6, x, y);
}

static struct BasicString alloc_string(unsigned int len) {
    struct BasicString s;
    if (len > sizeof(string_pool) - string_used) {
        err = 1; s.data = string_pool; s.len = 0; return s;
    }
    s.data = string_pool + string_used;
    s.len = len;
    string_used += len;
    return s;
}

static int function_close(void) {
    skip_ws();
    if (rd() != ')') { err = 1; return 0; }
    adv();
    return 1;
}

static int function_comma(void) {
    skip_ws();
    if (rd() != ',') { err = 1; return 0; }
    adv();
    return 1;
}

struct BasicString string_literal(void) {
    struct BasicString s = alloc_string(0);
    unsigned int len = 0;
    unsigned char __far *start;
    int span = 0;
    if (rd() != '"') { err = 1; return s; }
    adv();
    start = txt;
    while (rd() && (span || rd() != '"')) {
        unsigned char c = adv();
        len++;
        if (c == 0x1b && rd() == 'K') span = 1;
        else if (c == 0x1b && rd() == 'H') span = 0;
    }
    s = alloc_string(len);
    if (len) {
        unsigned int i;
        for (i = 0; i < len; i++) s.data[i] = start[i];
    }
    if (rd() == '"') adv();
    return s;
}

static struct BasicString make_number_string(mbf32_t x) {
    struct BasicString s;
    unsigned int i, length;
    basic_numeric_format_ext_fn format =
        (basic_numeric_format_ext_fn)mdl_numeric_format_ext;
    numeric_format_value = x;
    length = format((const mbf32_t __far *)basic_near_far(&numeric_format_value),
        0, 2, (unsigned char __far *)basic_near_far(numeric_format_buffer));
    if (length && numeric_format_buffer[length - 1] == ' ') length--;
    s = alloc_string(length);
    for (i = 0; i < length; i++) s.data[i] = numeric_format_buffer[i];
    return s;
}

typedef mbf32_t (*basic_mbf_ext_fn)(int, mbf32_t, unsigned char __far *);

static void encode_mbf(mbf32_t x, unsigned char *p) {
    basic_mbf_ext_fn fn = (basic_mbf_ext_fn)mdl_mbf_ext;
    fn(0, x, (unsigned char __far *)basic_near_far(p));
}

static mbf32_t decode_mbf(const unsigned char *p) {
    basic_mbf_ext_fn fn = (basic_mbf_ext_fn)mdl_mbf_ext;
    return fn(1, MBF32_ZERO, (unsigned char __far *)basic_near_far(p));
}

static mbf64_t decode_mbf_double(unsigned char *p)
{
    struct BasicColdMbf request;
    request.bytes = p;
    mdl_bank_call(BASIC_NUM_SVC_DECODE,
                  (void __far *)basic_near_far(&request));
    return request.value;
}

static void encode_mbf_double(mbf64_t number, unsigned char *p)
{
    struct BasicColdMbf request;
    int result;
    request.bytes = p;
    request.value = number;
    result = mdl_bank_call(BASIC_NUM_SVC_ENCODE,
                           (void __far *)basic_near_far(&request));
    if (result) err = ERR_OVERFLOW;
}

/* ---- kanji string functions (spec/basic/kanji-strings.md) ----
 * The character scanner and the K-function bodies live in
 * the bank-2 extension module behind the F000:7700 gate
 * (the main bank is full; basic/src/kanji_ext.c carries
 * the model and the readings, the gate in
 * basic/src/gfx_ext.c forwards through the bank pager).
 * The wrappers below marshal the request. */
typedef int (*basic_kanji_data_ext_fn)(int, void __far *);

int __attribute__((noinline)) basic_kanji_ext_call(int svc_no, void *rq)
{
    return ((basic_kanji_data_ext_fn)basic_kanji_data_ext)(
        svc_no, (void __far *)basic_near_far(rq));
}

/* One bank-2 kanji-gate call.  The request's error byte
   carries the interpreter error number itself (0 = ok,
   5 = Illegal function call, 1 = generic); 33 (Feature not
   available) is stored as a plain number and expanded to a
   raised error here.  Only the DISK-resident forwarding in
   the kanji service reports 33, when the resident module is
   not loaded: the genuine machine's default INT C6h vector
   lands on the interpreter error entry with AL = 21h for a
   stubbed DISK-only function.  The kanji service presets
   error to 0 on entry. */
static int kanji_call(struct BasicKanjiRequest *req)
{
    kanji_ext_call(0, req);
    if (!req->error) return 1;
    err = req->error == 33 ? RAISED_ERROR | 33 : req->error;
    return 0;
}

static int kanji_numeric(unsigned char fn, const struct BasicString *s,
                         const struct BasicString *s2, int a1, int a2,
                         int *value)
{
    struct BasicKanjiRequest req;
    req.fn = fn;
    req.s = (const unsigned char __far *)
        basic_near_far((void *)s->data);
    req.slen = s->len;
    req.s2 = req.s;
    req.s2len = s2 ? s2->len : 0;
    if (s2) req.s2 = (const unsigned char __far *)
        basic_near_far((void *)s2->data);
    req.a1 = a1;
    req.a2 = a2;
    if (!kanji_call(&req)) return 0;
    *value = req.value;
    return 1;
}

static struct BasicString string_function(unsigned char fn) {
    struct BasicString in, out;
    mbf32_t x, countf;
    unsigned int count, start, i;
    unsigned long u;
    unsigned char tmp[8];
    int len;
    int serial_input;
    const mbf32_t m255 = 0x887F0000UL;
    if ((unsigned)(fn - 0x45) <= 8 && fn != 0x47 && fn != 0x48 &&
        fn != 0x4b) {
        /* KMID$, KEXT$ and the DISK-mode JIS$, KNJ$, AKCNV$,
           KACNV$ share this marshal: the resident image is
           nearly full, so the four reuse the K-function
           branch's request build.  The DISK-mode four take no
           numeric argument; the bank-2 kanji service
           forwards their request to the DISK-BASIC resident
           extension, and error 33 (resident not loaded) is
           Feature not available.  The output
           allocation covers AKCNV$'s twofold expansion; the
           resident derives its write capacity from fn/slen. */
        struct BasicKanjiRequest req;
        int a1, a2 = -1;
        in = string_value();
        if ((unsigned)(fn - 0x49) <= 1) {
            function_comma();
            x = expr();
            a1 = (int)mbf32_to_i32(x);
            if (fn == 0x49) {
                skip_ws();
                if (rd() == ',') {
                    adv();
                    a2 = expr_int();
                    if (a2 < 0) a2 = 0;
                }
            }
        }
        function_close();
        if (err) return alloc_string(0);
        out = alloc_string(in.len * 2 + 4);
        if (err) return alloc_string(0);
        req.fn = fn;
        req.s = (const unsigned char __far *)
            basic_near_far((void *)in.data);
        req.slen = in.len;
        req.a1 = a1;
        req.a2 = a2;
        req.out = (unsigned char __far *)
            basic_near_far((void *)out.data);
        if (!kanji_call(&req)) return alloc_string(0);
        out.len = req.outlen;
        return out;
    }
    if (fn == 0x1c) {                  /* CHR$ */
        x = expr(); function_close();
        if (mbf32_is_neg(x) || mbf32_cmp(x, m255) > 0) { err = 1; return alloc_string(0); }
        out = alloc_string(1); out.data[0] = (unsigned char)mbf32_to_i32(x); return out;
    }
    if (fn == 0x24 || fn == 0x33) {    /* HEX$, OCT$ */
        typedef unsigned int (*basic_radix_str_ext_fn)(int, mbf32_t, unsigned char __far *);
        basic_radix_str_ext_fn rfn = (basic_radix_str_ext_fn)mdl_radix_str_ext;
        x = expr(); function_close();
        len = (int)rfn(fn == 0x24, x, (unsigned char __far *)basic_near_far(numeric_format_buffer));
        out = alloc_string((unsigned int)len);
        for (i = 0; i < (unsigned int)len; i++) out.data[i] = numeric_format_buffer[i];
        return out;
    }
    if (fn == 0x3c) {                  /* STR$ */
        x = expr(); function_close(); return make_number_string(x);
    }
    if (fn == 0x41) {                  /* DSKI$(drive, cyl, head, sec) */
        int a[4];
        for (i = 0; i < 4; i++) {
            a[i] = expr_int();
            if (i < 3 && !function_comma()) return alloc_string(0);
        }
        if (!function_close() || err) return alloc_string(0);
#ifdef __WATCOMC__
        out = alloc_string(255);
        disk_req.len = (uint16_t)a[0];
        disk_req.cap = (uint16_t)a[1];
        disk_req.fcb = (uint16_t)(((a[2] & 1) << 8) | (a[3] & 0xFF));
        disk_req.is_string = (uint8_t)a[2];
        disk_req.fileno = (uint8_t)a[3];
        disk_req.buf = (unsigned char __far *)out.data;
        if (!disk_req_call(19)) return alloc_string(0);
        return out;
#else
        return alloc_string(0);
#endif
    }
    if (fn == 0x44) {                  /* INPUT$ */
        countf = expr();
        skip_ws();
        serial_input = 0;
        {
            int disk_input_ch = 0;
            if (rd() == ',') {
                int ch;
                adv(); skip_ws();
                if (rd() != '#') { err = 1; return alloc_string(0); }
                ch = parse_io_channel(0, 0, &serial_input);
                if (ch < 0) return alloc_string(0);
                if (!serial_input) disk_input_ch = ch;
            }
            function_close();
            count = mbf32_cmp(countf, MBF32_ZERO) <= 0 ? 0U : (mbf32_cmp(countf, m255) > 0 ? 255U : (unsigned int)mbf32_to_u32(countf));
            out = alloc_string(count);
            for (i = 0; i < count; i++) {
                if (disk_input_ch) {
                    len = disk_file_getc(disk_input_ch);
                    if (len < 0) {
                        if (!err) err = RAISED_ERROR | 55;
                        out.len = i;
                        break;
                    }
                } else {
                    len = serial_input ? mdl_com_getc() : mdl_getkey();
                    if (len < 0) { out.len = i; break; }
                }
                out.data[i] = (unsigned char)len;
            }
            return out;
        }
    }
    if (fn == 0x3e) {                  /* SPACE$ */
        countf = expr(); function_close();
        count = mbf32_cmp(countf, MBF32_ZERO) <= 0 ? 0U : (mbf32_cmp(countf, m255) > 0 ? 255U : (unsigned int)mbf32_to_u32(countf));
        out = alloc_string(count); for (i = 0; i < count; i++) out.data[i] = ' ';
        return out;
    }
    if (fn == 0x3d) {                  /* STRING$ */
        countf = expr(); function_comma();
        skip_ws();
        if (rd() == '"' || (rd() == 0xff &&
            ((txt[1] - 0x80) == 0x1c || (txt[1] - 0x80) == 0x24 ||
             (txt[1] - 0x80) == 0x2d || (txt[1] - 0x80) == 0x01 ||
             (txt[1] - 0x80) == 0x2f || (txt[1] - 0x80) == 0x30 ||
             (txt[1] - 0x80) == 0x31 || (txt[1] - 0x80) == 0x33 ||
             (txt[1] - 0x80) == 0x36 || (txt[1] - 0x80) == 0x3c ||
             (txt[1] - 0x80) == 0x3d || (txt[1] - 0x80) == 0x3e ||
             (txt[1] - 0x80) == 0x49 || (txt[1] - 0x80) == 0x4a))) {
            in = string_value();
            if (!in.len) { err = 1; return alloc_string(0); }
            tmp[0] = in.data[0];
        } else { x = expr(); tmp[0] = (unsigned char)mbf32_to_i32(x); }
        function_close();
        count = mbf32_cmp(countf, MBF32_ZERO) <= 0 ? 0U : (mbf32_cmp(countf, m255) > 0 ? 255U : (unsigned int)mbf32_to_u32(countf));
        out = alloc_string(count); for (i = 0; i < count; i++) out.data[i] = tmp[0];
        return out;
    }
    if (fn == 0x2d || fn == 0x36 || fn == 0x01) { /* LEFT$, RIGHT$, MID$ */
        in = string_value(); function_comma();
        if (fn == 0x01) {
            x = expr();
            skip_ws();
            if (rd() == ',') adv();
            else if (rd() != ')') err = 1;
            skip_ws();
            countf = (rd() == ')') ? mbf32_from_u32(in.len) : expr();
            start = mbf32_cmp(x, MBF32_ONE) <= 0 ? 0U : (unsigned int)mbf32_to_u32(x) - 1U;
            count = mbf32_cmp(countf, MBF32_ZERO) <= 0 ? 0U : (mbf32_cmp(countf, m255) > 0 ? 255U : (unsigned int)mbf32_to_u32(countf));
            if (start >= in.len) count = 0;
            else if (count > in.len - start) count = in.len - start;
        } else {
            countf = expr();
            count = mbf32_cmp(countf, MBF32_ZERO) <= 0 ? 0U : (mbf32_cmp(countf, m255) > 0 ? 255U : (unsigned int)mbf32_to_u32(countf));
            if (count > in.len) count = in.len;
            start = fn == 0x2d ? 0U : in.len - count;
        }
        function_close();
        out = alloc_string(count);
        for (i = 0; i < count; i++) out.data[i] = in.data[start + i];
        return out;
    }
    if (fn == 0x2f) {                  /* MKI$ */
        x = expr(); function_close();
        u = (unsigned int)mbf32_to_i32(x);
        out = alloc_string(2); out.data[0] = (unsigned char)u; out.data[1] = (unsigned char)(u >> 8); return out;
    }
    if (fn == 0x30 || fn == 0x31) {    /* MKS$, MKD$ */
        x = expr(); function_close();
        out = alloc_string(fn == 0x30 ? 4U : 8U);
        if (out.len == 4) encode_mbf(x, out.data);
        else encode_mbf_double(last_expr_is_double ? last_expr_double : mbf64_from_mbf32(x),
                               out.data);
        return out;
    }
    err = 1;
    return alloc_string(0);
}

struct BasicString string_atom(void) {
    unsigned char c = rd();
    if (c == '"') return string_literal();
    if (c >= 'A' && c <= 'Z') {
        char a, b, type;
        struct BasicStringVariable *v;
        struct BasicString s;
        read_name(&a, &b, &type);
        if (type != '$') { err = 1; return alloc_string(0); }
        skip_ws();
        if (rd() == '(') {
            struct BasicString __far *cell = string_array_cell(a, b, last_name_hash);
            if (!cell || err) return alloc_string(0);
            if (cell->len == 0) return alloc_string(0);
            s.data = cell->data; s.len = cell->len;
            return s;
        }
        v = find_string_var(a, b, 1);
        if (err) return alloc_string(0);
        s.data = v->data; s.len = v->len;
        return s;
    }
    if (c == 0xff && txt[1] >= 0x80 && txt[1] <= 0xcf) {
        unsigned char fn;
        adv(); fn = (unsigned char)(adv() - 0x80);
        if (fn == 0x28) {
            int key = mdl_inkey();
            struct BasicString s = alloc_string(key < 0 ? 0 : 1);
            if (key >= 0) s.data[0] = (unsigned char)key;
            return s;
        }
        skip_ws();
        if (rd() != '(') { err = 1; return alloc_string(0); }
        adv();
        return string_function(fn);
    }
    if (c == 0 || c == ':' || c == 0x99) err = RAISED_ERROR | 22;
    else err = 1;
    return alloc_string(0);
}

struct BasicString string_value(void) {
    struct BasicString left;
    skip_ws();
    left = string_atom();
    while (!err) {
        struct BasicString right, joined;
        unsigned int i;
        skip_ws();
        if (rd() != 0xF3) break;
        adv();
        skip_ws();
        right = string_atom();
        if (err) break;
        joined = alloc_string(left.len + right.len);
        if (err) break;
        for (i = 0; i < left.len; i++) joined.data[i] = left.data[i];
        for (i = 0; i < right.len; i++) joined.data[left.len + i] = right.data[i];
        left = joined;
    }
    return left;
}

int is_string_function_token(void) {
    /* Bit fn of this mask marks a secondary token that returns
       a string (bit index = token - 0x80).  A table keeps the
       predicate small: the resident image is nearly full. */
    static const unsigned char mask[10] = {
        0x02, 0x00, 0x00, 0x10, 0x10, 0xa1, 0x4b, 0x70, 0x72, 0x36 };
    unsigned char fn;
    if (rd() != 0xff || txt[1] < 0x80 || txt[1] > 0xcf) return 0;
    fn = (unsigned char)(txt[1] - 0x80);
    return (mask[fn >> 3] >> (fn & 7)) & 1;
}

int is_string_variable_token(void)
{
    unsigned char __far *saved = txt;
    char a, b, type;
    int result = 0;
    if (rd() >= 'A' && rd() <= 'Z') {
        read_name(&a, &b, &type);
        result = type == '$';
    }
    txt = saved;
    return result;
}

static int relation_operator(void) {
    unsigned char first = adv(), second;
    FAST_SKIP_WS();
    second = rd();
    if (first == 0xF1) {
        if (second == 0xF2) { adv(); return 4; }
        if (second == 0xF0) { adv(); return 5; }
        return 1;
    }
    if (first == 0xF2) {
        if (second == 0xF1) { adv(); return 4; }
        if (second == 0xF0) { adv(); return 6; }
        return 2;
    }
    if (first == 0xF0) {
        if (second == 0xF1) { adv(); return 5; }
        if (second == 0xF2) { adv(); return 6; }
        return 3;
    }
    err = 1;
    return 0;
}

static int try_string_relation(mbf32_t *value) {
    unsigned int consumed = 0;
    basic_strrel_ext_fn parse = (basic_strrel_ext_fn)mdl_basic_strrel_ext;
    int result;
    result = parse(txt, &consumed);
    if (!result) return 0;
    if (result < 0) { err = 1; return 1; }
    txt += consumed;
    *value = result == 2 ? 0x81800000UL : MBF32_ZERO;
    return 1;
}

static mbf32_t string_variable_relation(void) {
    struct BasicString left = string_value(), right;
    unsigned int i = 0;
    int op, order;
    skip_ws();
    op = relation_operator();
    if (err) return MBF32_ZERO;
    skip_ws();
    right = string_value();
    if (err) return MBF32_ZERO;
    while (i < left.len && i < right.len && left.data[i] == right.data[i]) i++;
    if (i < left.len && i < right.len)
        order = (int)left.data[i] - (int)right.data[i];
    else
        order = (int)left.len - (int)right.len;
    return ((op == 1 && order == 0) || (op == 2 && order < 0) ||
            (op == 3 && order > 0) || (op == 4 && order <= 0) ||
            (op == 5 && order >= 0) || (op == 6 && order != 0)) ? 0x81800000UL : MBF32_ZERO;
}

static mbf32_t rnd_value(int command, mbf32_t argument)
{
    basic_rnd_ext_fn call = (basic_rnd_ext_fn)mdl_basic_rnd_ext;
    return call((uint16_t __far *)&rnd_state, (mbf32_t __far *)&rnd_last,
                command, argument);
}

static mbf32_t numeric_function(unsigned char fn) {
    mbf32_t x;
    struct BasicString s;
    const mbf32_t neg_one = 0x81800000UL;
    const mbf32_t m255 = 0x887F0000UL;
    if (fn == 0x34) {                  /* POS(dummy) */
        (void)expr(); function_close();
        return mbf32_from_i32(col % screen_cols);
    }
    if (fn == 0x37) {                  /* RND */
        x = rd() == ')' ? MBF32_ONE : expr();
        function_close();
        return err ? MBF32_ZERO : rnd_value(0, x);
    }
    if (fn == 0x35) {                  /* PEEK */
        volatile uint8_t __far *p;
        unsigned int address;
        x = expr(); function_close();
        if (err) return MBF32_ZERO;
        address = (unsigned int)mbf32_to_i32(x);
        p = (volatile uint8_t __far *)(((uint32_t)def_segment << 16) |
                                        address);
        return mbf32_from_u32(*p);
    }
    if (fn == 0x02) {                  /* POINT: LP query or pixel colour */
        int kind;
        x = expr();
        skip_ws();
        if (rd() == ',') {
            mbf32_t y;
            adv(); y = expr(); function_close();
            if (err) return MBF32_ZERO;
            int px = (int)mbf32_to_i32(x), py = (int)mbf32_to_i32(y);
            if (px < view_x1 || px > view_x2 || py < view_y1 || py > view_y2)
                return neg_one;
            int colour = mdl_gfx_read_pixel(px, py);
            return graphics_mode == 1 || graphics_mode == 2
                   ? mbf32_from_i32(colour != 0) : mbf32_from_i32(colour);
        }
        function_close();
        kind = (int)mbf32_to_i32(x);
        if (kind == 0) return mbf32_from_i32(last_point_x);
        if (kind == 1) return mbf32_from_i32(last_point_y);
        if (kind == 2) return mbf32_from_i32(last_point_sx);
        if (kind == 3) return mbf32_from_i32(last_point_sy);
        err = 1;
        return MBF32_ZERO;
    }
    if (fn == 0x05) {                  /* VIEW coordinate query */
        int kind;
        x = expr();
        function_close();
        if (err) return MBF32_ZERO;
        kind = (int)mbf32_to_i32(x);
        if (kind == 0) return mbf32_from_i32(view_x1);
        if (kind == 1) return mbf32_from_i32(view_y1);
        if (kind == 2) return mbf32_from_i32(view_x2);
        if (kind == 3) return mbf32_from_i32(view_y2);
        err = 1;
        return MBF32_ZERO;
    }
    if (fn == 0x06) {                  /* WINDOW coordinate query */
        int kind;
        x = expr();
        function_close();
        if (err) return MBF32_ZERO;
        kind = (int)mbf32_to_i32(x);
        if (!window_active) { err = 1; return MBF32_ZERO; }
        if (kind == 0) return mbf32_from_i32(window_x1);
        if (kind == 1) return mbf32_from_i32(window_y1);
        if (kind == 2) return mbf32_from_i32(window_x2);
        if (kind == 3) return mbf32_from_i32(window_y2);
        err = 1;
        return MBF32_ZERO;
    }
    if (fn == 0x42) {                  /* FRE */
        int kind = expr_int();
        function_close();
        if (err) return MBF32_ZERO;
        if (kind == 0) return mbf32_from_u32(basic_var_free());
        if (kind == 1) return mbf32_from_u32((uint32_t)(basic_prog_cap() - basic_prog_used()));
        if (kind == 2) return mbf32_from_u32(basic_var_free() + (uint32_t)(basic_prog_cap() - basic_prog_used()));
        if (kind == 3) return mbf32_from_u32(basic_array_free());
        err = ERR_ILLEGAL_FUNCTION;
        return MBF32_ZERO;
    }
    if (fn == 0x48) {                  /* KLEN */
        int kind = 0, value;
        s = string_value();
        skip_ws();
        if (rd() == ',') { adv(); kind = expr_int(); }
        function_close();
        if (err) return MBF32_ZERO;
        if (!kanji_numeric(0x48, &s, (const struct BasicString *)0,
                           kind, 0, &value)) return MBF32_ZERO;
        return mbf32_from_i32(value);
    }
    if (fn == 0x47) {                  /* KTYPE */
        mbf32_t posf;
        int value;
        s = string_value();
        function_comma();
        posf = expr();
        function_close();
        if (err) return MBF32_ZERO;
        if (!kanji_numeric(0x47, &s, (const struct BasicString *)0,
                           (int)mbf32_to_i32(posf), 0, &value)) return MBF32_ZERO;
        return mbf32_from_i32(value);
    }
    if (fn == 0x25 || fn == 0x4b) {     /* INSTR, KINSTR */
        struct BasicString s1, s2;
        mbf32_t startf = MBF32_ONE;
        int value;
        skip_ws();
        if (!(rd() == '"' || is_string_function_token() ||
              is_string_variable_token())) {
            startf = expr();
            function_comma();
        }
        s1 = string_value();
        function_comma();
        s2 = string_value();
        function_close();
        if (err) return MBF32_ZERO;
        if (fn == 0x25) {
            unsigned int start, i, j;
            if (mbf32_cmp(startf, MBF32_ONE) < 0 || mbf32_cmp(startf, m255) > 0) {
                err = ERR_ILLEGAL_FUNCTION;
                return MBF32_ZERO;
            }
            if (!s1.len) return MBF32_ZERO;
            start = (unsigned int)mbf32_to_u32(startf);
            if (!s2.len) return mbf32_from_u32(start);
            if (s2.len > s1.len) return MBF32_ZERO;
            for (i = start - 1; i <= s1.len - s2.len; i++) {
                for (j = 0; j < s2.len && s1.data[i + j] == s2.data[j]; j++) {}
                if (j == s2.len) return mbf32_from_u32(i + 1);
            }
            return MBF32_ZERO;
        }
        if (!kanji_numeric(0x4b, &s1, &s2, (int)mbf32_to_i32(startf), 0, &value))
            return MBF32_ZERO;
        return mbf32_from_i32(value);
    }
    if (fn == 0x12 || fn == 0x2c || fn == 0x40 ||
        fn == 0x18 || fn == 0x19 || fn == 0x1a) {
        s = string_value();
        function_close();
        if (err) return MBF32_ZERO;
        if (fn == 0x12) {              /* ASC */
            if (!s.len) { err = 1; return MBF32_ZERO; }
            return mbf32_from_u32(s.data[0]);
        }
        if (fn == 0x2c) return mbf32_from_u32(s.len); /* LEN */
        if (fn == 0x18) {              /* CVI */
            if (s.len < 2) { err = 1; return MBF32_ZERO; }
            return mbf32_from_i32((int)(short)((unsigned int)s.data[0] |
                                              ((unsigned int)s.data[1] << 8)));
        }
        if (fn == 0x19 || fn == 0x1a) { /* CVS / CVD */
            if (s.len < (fn == 0x19 ? 4U : 8U)) { err = 1; return MBF32_ZERO; }
            if (fn == 0x19) return decode_mbf(s.data);
            last_expr_double = decode_mbf_double(s.data);
            skip_ws();
            cvd_end = txt;
            return mbf64_to_mbf32(last_expr_double);
        }
        {
            typedef mbf64_t (*basic_val_dbl_ext_fn)(const unsigned char __far *,
                                                    unsigned int,
                                                    int __far *, int __far *);
            basic_val_dbl_ext_fn val_fn = (basic_val_dbl_ext_fn)mdl_val_double_ext;
            int is_dbl = 0, ovf = 0;
            mbf64_t dv = val_fn((const unsigned char __far *)basic_near_far(s.data),
                                s.len, (int __far *)basic_near_far(&is_dbl),
                                (int __far *)basic_near_far(&ovf));
            if (ovf) { err = ERR_OVERFLOW; return MBF32_ZERO; }
            if (is_dbl) {
                mbf32_t sv;
                last_expr_double = dv;
                skip_ws();
                cvd_end = txt;
                sv = mbf64_to_mbf32(dv);
                mbf_overflow_flag = 0;
                return sv;
            }
            return mbf64_to_mbf32(dv);
        }
    }
    if (fn == 0x32) {                  /* MAP(expr, kind) */
        mbf32_t coord = expr();
        int kind;
        int src_lo, src_hi, dst_lo, dst_hi;
        function_comma();
        kind = expr_int();
        function_close();
        if (err) return MBF32_ZERO;
        if (kind < 0 || kind > 3) { err = ERR_ILLEGAL_FUNCTION; return MBF32_ZERO; }
        if (!window_active) return coord;
        if (kind == 0) { src_lo = window_x1; src_hi = window_x2; dst_lo = view_x1; dst_hi = view_x2; }
        else if (kind == 1) { src_lo = window_y1; src_hi = window_y2; dst_lo = view_y1; dst_hi = view_y2; }
        else if (kind == 2) { src_lo = view_x1; src_hi = view_x2; dst_lo = window_x1; dst_hi = window_x2; }
        else { src_lo = view_y1; src_hi = view_y2; dst_lo = window_y1; dst_hi = window_y2; }
        if (src_hi == src_lo) return mbf32_from_i32(dst_lo);
        return mbf32_add(mbf32_from_i32(dst_lo),
            mbf32_div(mbf32_mul(mbf32_sub(coord, mbf32_from_i32(src_lo)),
                                mbf32_from_i32(dst_hi - dst_lo)),
                      mbf32_from_i32(src_hi - src_lo)));
    }
    x = expr();
    function_close();
    if (err) return MBF32_ZERO;
    switch (fn) {
    case 0x10: return absf(x);                         /* ABS */
    case 0x11: return atanf_soft(x);                   /* ATN */
    case 0x15: { mbf32_t r = mbf32_is_neg(x) ? 0x80800000UL : MBF32_HALF; long n; if (mbf32_cmp(x, 0x90800080UL) < 0 || mbf32_cmp(x, 0x8F7FFF80UL) >= 0) { err=ERR_OVERFLOW; return MBF32_ZERO; } n = mbf32_to_i32(mbf32_add(x, r)); if(n < -32768L || n > 32767L) { err=ERR_OVERFLOW; return MBF32_ZERO; } return mbf32_from_i32(n); } /* CINT */
    case 0x16: return x;                               /* CSNG */
    case 0x17: return x;                               /* CDBL projected to ROM single precision */
    case 0x1B: return cosf_soft(x);                    /* COS */
    case 0x1D: {                                       /* DSKF */
        int drv = (int)mbf32_to_i32(x);
        if (drv < 1 || drv > 9) { err = ERR_ILLEGAL_FUNCTION; return MBF32_ZERO; }
#ifdef __WATCOMC__
        disk_req.len = (uint16_t)drv;
        if (!disk_req_call(20)) return MBF32_ZERO;
        return mbf32_from_i32((long)(disk_req.cap & 0xFFu));
#else
        return MBF32_ZERO;
#endif
    }
    case 0x20: return expf_soft(x);                    /* EXP */
    case 0x21:                                         /* EOF */
    case 0x2B:                                         /* LOC */
    case 0x2E: {                                       /* LOF */
        int ch = (int)mbf32_to_i32(x);
        int b;
        if (ch < 1 || ch >= MAX_DISK_FILES) { raise_err(52); return MBF32_ZERO; }
        if (!disk_file_mode[ch]) { raise_err(60); return MBF32_ZERO; }
        if (fn != 0x21)
            return mbf32_from_i32((int32_t)(fn == 0x2E ? disk_file_len[ch] : ((disk_file_pos[ch] + 127u) >> 7)));
        if (disk_file_pushback[ch] >= 0 ||
            (disk_buf_ch == (uint8_t)ch && disk_buf_pos < disk_buf_len))
            return MBF32_ZERO;
        if (disk_file_eof[ch]) return neg_one;
        b = disk_io_call(ch, 0, 0);
        if (b < 0) return err ? MBF32_ZERO : neg_one;
        disk_file_pushback[ch] = b;
        return MBF32_ZERO;
    }
    case 0x22: return mbf32_from_i32(mbf32_to_i32(x)); /* FIX */
    case 0x26: return intf_soft(x);                    /* INT */
    case 0x2A: return logf_soft(x);                    /* LOG */
    case 0x39: return mbf32_is_zero(x) ? MBF32_ZERO : (mbf32_is_neg(x) ? neg_one : MBF32_ONE); /* SGN */
    case 0x3A: return sqrtf_soft(x);                    /* SQR */
    case 0x3B: return sinf_soft(x);                     /* SIN */
    case 0x3F: { mbf32_t c = cosf_soft(x); if (mbf32_cmp(absf(c), 0x6D0637BDUL) < 0) { err=1; return MBF32_ZERO; } return mbf32_div(sinf_soft(x), c); }
    default: err=1; return MBF32_ZERO;
    }
}

static int user_fn_find(void)
{
    char a, b, type;
    unsigned int name;
    unsigned int i;
    skip_ws();
    if (rd() < 'A' || rd() > 'Z') { err = 1; return 0; }
    read_name(&a, &b, &type);
    name = ((unsigned int)(unsigned char)a << 8) | (unsigned char)b;
    for (i = 0; i < user_function_count; i++)
        if (user_functions[i].name == name) break;
    if (i < MAX_USER_FN) user_functions[i].name = name;
    return i;
}

static mbf32_t user_fn_call(void)
{
    struct {
        mbf32_t __far *cell;
        mbf32_t argument, saved;
    } bindings[MAX_FN_PARAMS];
    unsigned char __far *definition;
    unsigned char __far *caller;
    int index, count = 0, i;
    mbf32_t result;

    index = user_fn_find();
    if (err) return MBF32_ZERO;
    if (index == user_function_count) { err = ERR_UNDEFINED_FN; return MBF32_ZERO; }
    if (user_function_depth == MAX_FN_PARAMS) { err = 1; return MBF32_ZERO; }
    definition = (unsigned char __far *)user_functions[index].parameters;
    skip_ws();
    if (rd() != '(' || *definition++ != '(') { err = 1; return MBF32_ZERO; }
    adv();
    for (;;) {
        char a, b, type;
        caller = txt;
        txt = definition;
        skip_ws();
        if (count == MAX_FN_PARAMS || rd() < 'A' || rd() > 'Z') {
            err = 1; txt = caller; return MBF32_ZERO;
        }
        read_name(&a, &b, &type);
        skip_ws();
        definition = txt;
        txt = caller;
        skip_ws();
        if (type != '!' || rd() == '"' || is_string_function_token() ||
            is_string_variable_token()) { err = ERR_TYPE_MISMATCH; return MBF32_ZERO; }
        user_function_depth++;
        bindings[count].argument = expr();
        user_function_depth--;
        if (err) return MBF32_ZERO;
        bindings[count++].cell = find_var(a, b, type);
        if (err) return MBF32_ZERO;
        skip_ws();
        if (*definition != ',' || rd() != ',') break;
        definition++;
        adv();
    }
    if (*definition++ != ')' || !function_close()) {
        err = 1; return MBF32_ZERO;
    }
    caller = txt;
    txt = definition;
    skip_ws();
    if (rd() != 0xf1) { err = 1; txt = caller; return MBF32_ZERO; }
    adv();
    for (i = 0; i < count; i++) {
        bindings[i].saved = *bindings[i].cell;
        *bindings[i].cell = bindings[i].argument;
    }
    user_function_depth++;
    result = expr();
    user_function_depth--;
    while (count) {
        count--;
        *bindings[count].cell = bindings[count].saved;
    }
    txt = caller;
    return result;
}

/* expression evaluator: operator tokens F3..F6 are + - * / */
static mbf32_t primary(void) {
    unsigned char c;
    mbf32_t v;
    skip_ws();
    c = rd();
    if (c == 0xDD) {
        unsigned int index = 0;
        long integer;
        mbf32_t value;
        unsigned char __far *saved;
        volatile uint8_t __far *kind = (volatile uint8_t __far *)0x00601414UL;
        volatile uint16_t __far *word = (volatile uint16_t __far *)0x0060141AUL;
        volatile mbf32_t __far *single = (volatile mbf32_t __far *)0x0060141AUL;
        adv();
        if (rd() >= 0x10 && rd() <= 0x19) index = adv() - 0x10;
        if (!(usr_defined & (1u << index))) { err = RAISED_ERROR | 18; return MBF32_ZERO; }
        skip_ws();
        if (rd() != '(') { err = RAISED_ERROR | 2; return MBF32_ZERO; }
        adv(); saved = txt;
        if (try_int_expr(&integer) && integer >= -32768L && integer <= 32767L) {
            skip_ws();
            if (rd() == ')') { *kind = 2; *word = (uint16_t)integer; }
            else { txt = saved; value = expr(); *kind = 4; *single = value; }
        } else { txt = saved; value = expr(); *kind = 4; *single = value; }
        if (!function_close() || err) return MBF32_ZERO;
#ifdef __WATCOMC__
        basic_machine_call(def_segment, usr_offsets[index], *kind, 0x141A);
        clear_caches();
        if (*kind == 2) return mbf32_from_i32((int16_t)*word);
        if (*kind == 4) return *single;
#endif
        err = RAISED_ERROR | 2;
        return MBF32_ZERO;
    }
    if (c == 0xa1) { adv(); return user_fn_call(); }
    if (c == 0xFF && txt[1] >= 0x80 && txt[1] <= 0xCF) {
        unsigned char fn; adv(); fn=(unsigned char)(adv()-0x80);
        skip_ws();
        if (fn == 0x1e) return mbf32_from_i32(last_error_line);
        if (fn == 0x1f) return mbf32_from_i32(last_error_code);
        if (fn == 0x37) {
            if (rd() != '(') return rnd_value(0, MBF32_ONE);
            adv();
            return numeric_function(fn);
        }
        if (rd() != '(') { err=1; return MBF32_ZERO; } adv();
        return numeric_function(fn);
    }
    if (c == '(') { adv(); v = expr(); skip_ws(); if (rd() == ')') adv(); return v; }
    if (c == 0x0F) { adv(); return mbf32_from_u32(adv()); }
    if (c >= 0x10 && c <= 0x1A) { adv(); return mbf32_from_i32(c - 0x10); }
    if (c == 0x1C || c == 0x0B || c == 0x0C) { unsigned int lo; adv(); lo = adv(); lo |= (unsigned int)adv() << 8; return mbf32_from_i32((int)(short)lo); }
    if (c == 0x1D || c == 0x1F) {
        basic_mbf_ext_fn fn = (basic_mbf_ext_fn)mdl_mbf_ext;
        unsigned char __far *p = txt + 1;
        txt += (c == 0x1D) ? 5 : 9;
        return single_saturate(fn(c == 0x1D ? 1 : 2, MBF32_ZERO, p));
    }
    if (c >= 'A' && c <= 'Z') {
        mbf32_t __far *vp = variable_pointer();
        return read_numeric_cell(vp, variable_type);
    }
    /* An operand is required here.  If the statement text simply
       ended (end of line, ':' or the line-end marker) the genuine
       display is "Missing operand" (error 22); any other offending
       token is a plain syntax error, reported via the bare err. */
    if (c == 0 || c == ':' || c == 0x99) err = RAISED_ERROR | 22;
    else err = 1;
    return MBF32_ZERO;
}
static mbf32_t power_operand(void) {
    skip_ws();
    if (rd() == 0xF4) { adv(); return mbf32_neg(power_operand()); }
    if (rd() == 0xF3) { adv(); return power_operand(); }
    return primary();
}
static mbf32_t power(void) {
    mbf32_t x=primary();
    for (;;) {
        skip_ws();
        if (rd() != 0xF7) return x;
        adv();
        x = single_saturate(powf_soft(x, power_operand()));
    }
}
static mbf32_t factor(void) {
    skip_ws();
    if (rd() == 0xF4) { adv(); return mbf32_neg(factor()); }
    if (rd() == 0xF3) { adv(); return factor(); }
    return power();
}
static mbf32_t term(void) {
    mbf32_t v = factor();
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0xF5) { mbf32_t r; adv(); r = factor(); v = runtime_binary(v, r, c); }
        else if (c == 0xF6) {
            mbf32_t d;
            adv();
            d = factor();
            if (mbf32_is_zero(d)) {
                if (error_handler) { err = ERR_INT_DIVZERO; return MBF32_ZERO; }
                mdl_putc('/'); mdl_putc('0'); mdl_putc('\n');
                v = mbf32_is_neg(v) ? (MBF32_MAX | MBF32_SIGN_MASK) : MBF32_MAX;
            } else v = runtime_binary(v, d, c);
        }
        else return v;
    }
}
long rounded_integer_operand(mbf32_t value)
{
    long result;
    if (mbf32_cmp(value, 0x90800080UL) <= 0 || mbf32_cmp(value, 0x8F7FFF80UL) >= 0) {
        err = ERR_OVERFLOW;
        return 0;
    }
    result = mbf32_to_i32(mbf32_is_neg(value) ? mbf32_sub(value, MBF32_HALF)
                                              : mbf32_add(value, MBF32_HALF));
    if (result < -32768L || result > 32767L) { err = ERR_OVERFLOW; return 0; }
    return result;
}
static mbf32_t integer_division(void)
{
    mbf32_t v = term();
    for (;;) {
        mbf32_t divisor;
        long a, b;
        skip_ws();
        if (rd() != 0xFE) return v;     /* integer division: \ */
        adv(); divisor = term();
        a = rounded_integer_operand(v);
        b = rounded_integer_operand(divisor);
        if (err) return MBF32_ZERO;
        if (!b) { err = ERR_INT_DIVZERO; return MBF32_ZERO; }
        v = mbf32_from_i32(a / b);
    }
}
static mbf32_t modulo_term(void)
{
    mbf32_t v = integer_division();
    for (;;) {
        mbf32_t divisor;
        long a, b;
        skip_ws();
        if (rd() != 0xFD) return v;     /* MOD */
        adv(); divisor = integer_division();
        a = rounded_integer_operand(v);
        b = rounded_integer_operand(divisor);
        if (err) return MBF32_ZERO;
        if (!b) { err = ERR_INT_DIVZERO; return MBF32_ZERO; }
        v = mbf32_from_i32(a % b);
    }
}
static mbf32_t additive_expr(void) {
    mbf32_t v = modulo_term();
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0xF3) { mbf32_t r; adv(); r = modulo_term(); v = runtime_binary(v, r, c); }
        else if (c == 0xF4) { mbf32_t r; adv(); r = modulo_term(); v = runtime_binary(v, r, c); }
        else return v;
    }
}

static int __attribute__((noinline)) logical_integer(mbf32_t value)
{
    if (mbf32_cmp(value, 0x90800080UL) <= 0 || mbf32_cmp(value, 0x8F7FFF80UL) >= 0) {
        err = ERR_OVERFLOW; return 0;
    }
    return (short)mbf32_to_i32(mbf32_is_neg(value) ? mbf32_sub(value, MBF32_HALF)
                                                   : mbf32_add(value, MBF32_HALF));
}

static const unsigned char rel_mask[7] = { 0, 2, 1, 4, 3, 6, 5 };

static int __attribute__((noinline)) apply_rel(int rel, int sign)
{
    return (rel_mask[rel] & (1 << (sign + 1))) ? -1 : 0;
}

static mbf32_t expr_precedence(int min_precedence)
{
    mbf32_t v;
    unsigned char op;
    int precedence;
    skip_ws();
    if (min_precedence <= 7 && rd() == '"' && try_string_relation(&v)) {
        if (err) return MBF32_ZERO;
    } else if (min_precedence <= 7 &&
               (is_string_variable_token() || is_string_function_token())) {
        v = string_variable_relation();
    } else if (rd() == 0xBA) {
        int n;
        adv(); n = logical_integer(expr_precedence(7));
        v = err ? MBF32_ZERO : mbf32_from_i32((short)~n);
    } else v = additive_expr();
    while (!err) {
        mbf32_t right;
        int left, operand;
        skip_ws(); op = rd();
        if (op == 0xF0 || op == 0xF1 || op == 0xF2) {
            int relation;
            if (7 < min_precedence) return v;
            relation = relation_operator();
            right = additive_expr();
            v = mbf32_from_i32(apply_rel(relation, mbf32_cmp(v, right)));
            continue;
        }
        if (op == 0xF8) precedence = 5;
        else if (op == 0xF9) precedence = 4;
        else if (op == 0xFA) precedence = 3;
        else if (op == 0xFC) precedence = 2;
        else if (op == 0xFB) precedence = 1;
        else return v;
        if (precedence < min_precedence) return v;
        left = logical_integer(v); adv();
        right = expr_precedence(precedence + 1);
        operand = logical_integer(right);
        if (err) return MBF32_ZERO;
        switch (op) {
            case 0xF8: v = mbf32_from_i32((short)(left & operand)); break;
            case 0xF9: v = mbf32_from_i32((short)(left | operand)); break;
            case 0xFA: v = mbf32_from_i32((short)(left ^ operand)); break;
            case 0xFC: v = mbf32_from_i32((short)(~left | operand)); break;
            default: v = mbf32_from_i32((short)~(left ^ operand)); break;
        }
    }
    return MBF32_ZERO;
}

static mbf32_t expr_single(void) { return expr_precedence(1); }

static int try_int_add(long *out, unsigned char *next);

static int __attribute__((noinline)) decode_exact_float_long(mbf32_t v, long *out)
{
    unsigned int exp;
    uint32_t m;
    if (mbf32_is_zero(v)) { *out = 0; return 1; }
    exp = (unsigned int)(v >> 24) & 0xff;
    if (exp < 129 || exp > 152) return 0;
    m = (v & MBF32_MANT_MASK) | MBF32_IMP_BIT;
    if (exp < 152) {
        unsigned int sh = 152 - exp;
        if (m & ((1UL << sh) - 1)) return 0;
        m >>= sh;
    }
    *out = mbf32_is_neg(v) ? -(long)m : (long)m;
    return 1;
}

static struct BasicNumericVariable * __attribute__((noinline)) try_scalar_var(void)
{
    unsigned long location = (unsigned long)txt;
    unsigned int offset = (unsigned int)location;
    struct VarCache *vc = find_var_cache(location);
    if (vc && vc->offset == offset) {
        if (vc->var_idx & 0x80) return 0;
        txt += vc->len;
        return &vars[vc->var_idx];
    }
    {
        char a, b, type;
        read_name(&a, &b, &type);
        if (type != '$' && (type = normalized_type(type)) != '#') {
            skip_ws();
            if (rd() != '(') {
                mbf32_t __far *cell = find_var(a, b, type);
                if (!err) return cache_scalar(location, cell);
            }
        }
        txt = (unsigned char __far *)location;
        return 0;
    }
}

extern int try_int_atom(long *out, unsigned char *next);
extern struct BasicNumericVariable *fast_scalar_cache(void);

int __attribute__((noinline, used)) try_int_atom_slow(long *out, unsigned char *next)
{
    unsigned char c = *txt;
    if (c == 0x0F) {
        adv();
        *out = adv();
    } else if (c >= 'A' && c <= 'Z') {
        struct BasicNumericVariable *slot = try_scalar_var();
        if (slot) {
            if (slot->type == '%') *out = slot->int_value;
            else if (slot->type != '!' || !decode_exact_float_long(slot->v, out)) return 0;
        } else if (txt[2 + txt[1]] == '%') {
            mbf32_t __far *vp = variable_pointer();
            if (err) return 0;
            *out = *(short __far *)vp;
        } else {
            return 0;
        }
    } else if (c == '(') {
        adv();
        if (!try_int_add(out, next) || *next != ')') return 0;
        adv();
    } else if (c == 0xF4) {
        adv();
        if (!try_int_atom(out, next)) return 0;
        *out = -*out;
        return 1;
    } else {
        return 0;
    }
    skip_ws();
    *next = *txt;
    return *next != 0xF7;
}

#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl try_int_atom\n"
    "try_int_atom:\n"
    "    pushw %si\n"
    "    pushw %di\n"
    "    pushw %es\n"
    "    pushw %bp\n"
    "    movw %ax, %si\n"
    "    movw %dx, %bp\n"
    "    lesw txt, %di\n"
    "1:\n"
    "    movb %es:(%di), %al\n"
    "    decb %al\n"
    "    cmpb $9, %al\n"
    "    ja 2f\n"
    "    incw %di\n"
    "    jmp 1b\n"
    "2:\n"
    "    incb %al\n"
    "    cmpb $'A', %al\n"
    "    jb 3f\n"
    "    cmpb $'Z', %al\n"
    "    ja 3f\n"
    "    movw %es, %ax\n"
    "    cmpw g_prog_seg, %ax\n"
    "    jne 9f\n"
    "    movw %di, %ax\n"
    "    movb $5, %cl\n"
    "    shrw %cl, %ax\n"
    "    movw %di, %bx\n"
    "    shlw $1, %bx\n"
    "    shlw $1, %bx\n"
    "    xorw %ax, %bx\n"
    "    andw $0xFC, %bx\n"
    "    cmpw var_cache(%bx), %di\n"
    "    jne 9f\n"
    "    movb var_cache+3(%bx), %al\n"
    "    testb %al, %al\n"
    "    js 9f\n"
    "    movb var_cache+2(%bx), %dl\n"
    "    xorb %ah, %ah\n"
    "    movb $4, %cl\n"
    "    shlw %cl, %ax\n"
    "    movw %ax, %bx\n"
    "    cmpb $'%', vars+2(%bx)\n"
    "    jne 9f\n"
    "    xorb %dh, %dh\n"
    "    addw %dx, %di\n"
    "    movw vars+8(%bx), %ax\n"
    "    jmp 8f\n"
    "3:\n"
    "    subb $0x10, %al\n"
    "    cmpb $0x0A, %al\n"
    "    ja 4f\n"
    "    xorb %ah, %ah\n"
    "    incw %di\n"
    "    jmp 8f\n"
    "4:\n"
    "    cmpb $0x0B, %al\n"
    "    jb 9f\n"
    "    cmpb $0x0C, %al\n"
    "    ja 9f\n"
    "    movw %es:1(%di), %ax\n"
    "    addw $3, %di\n"
    "8:\n"
    "    cwd\n"
    "    movw %ax, (%si)\n"
    "    movw %dx, 2(%si)\n"
    "5:\n"
    "    movb %es:(%di), %al\n"
    "    movb %al, %ah\n"
    "    decb %ah\n"
    "    cmpb $9, %ah\n"
    "    ja 6f\n"
    "    incw %di\n"
    "    jmp 5b\n"
    "6:\n"
    "    movw %di, txt\n"
    "    movb %al, (%bp)\n"
    "    cmpb $0xF7, %al\n"
    "    movw $1, %ax\n"
    "    jne 7f\n"
    "    decw %ax\n"
    "7:\n"
    "    popw %bp\n"
    "    popw %es\n"
    "    popw %di\n"
    "    popw %si\n"
    "    ret\n"
    "9:\n"
    "    movw %di, txt\n"
    "    movw %si, %ax\n"
    "    movw %bp, %dx\n"
    "    popw %bp\n"
    "    popw %es\n"
    "    popw %di\n"
    "    popw %si\n"
    "    jmp try_int_atom_slow\n"
    ".globl fast_scalar_cache\n"
    "fast_scalar_cache:\n"
    "    pushw %es\n"
    "    lesw txt, %bx\n"
    "    movw %es, %ax\n"
    "    cmpw g_prog_seg, %ax\n"
    "    jne 1f\n"
    "    movw %bx, %dx\n"
    "    movw %bx, %ax\n"
    "    movb $5, %cl\n"
    "    shrw %cl, %ax\n"
    "    shlw $1, %bx\n"
    "    shlw $1, %bx\n"
    "    xorw %ax, %bx\n"
    "    andw $0xFC, %bx\n"
    "    cmpw var_cache(%bx), %dx\n"
    "    jne 1f\n"
    "    movb var_cache+3(%bx), %al\n"
    "    testb %al, %al\n"
    "    js 1f\n"
    "    movb var_cache+2(%bx), %cl\n"
    "    xorb %ch, %ch\n"
    "    addw %cx, %dx\n"
    "    movw %dx, txt\n"
    "    xorb %ah, %ah\n"
    "    movb $4, %cl\n"
    "    shlw %cl, %ax\n"
    "    addw $vars, %ax\n"
    "    popw %es\n"
    "    ret\n"
    "1:\n"
    "    xorw %ax, %ax\n"
    "    popw %es\n"
    "    ret\n"
    ".globl adv\n"
    "adv:\n"
    "    pushw %es\n"
    "    lesw txt, %bx\n"
    "    movb %es:(%bx), %al\n"
    "    incw %bx\n"
    "    movw %bx, txt\n"
    "    popw %es\n"
    "    ret\n"
    ".globl skip_ws\n"
    "skip_ws:\n"
    "    pushw %es\n"
    "    lesw txt, %bx\n"
    "1:\n"
    "    movb %es:(%bx), %al\n"
    "    decb %al\n"
    "    cmpb $9, %al\n"
    "    ja 2f\n"
    "    incw %bx\n"
    "    jmp 1b\n"
    "2:\n"
    "    movw %bx, txt\n"
    "    popw %es\n"
    "    ret\n"
);
#endif

static int __attribute__((noinline)) try_int_mul_tail(long *out, unsigned char *next)
{
    long v = *out, r;
    while (*next == 0xF5) {
        FAST_ADV();
        if (!try_int_atom(&r, next)) return 0;
        if (((unsigned long)(v + 4095L) | (unsigned long)(r + 4095L)) > 8190UL) return 0;
        v = (long)(int)v * (int)r;
    }
    *out = v;
    return *next != 0xF6;
}

static int __attribute__((noinline)) try_int_idiv_tail(long *out, unsigned char *next)
{
    long v = *out, r;
    if (*next == 0xF5 || *next == 0xF6) {
        if (!try_int_mul_tail(&v, next)) return 0;
    }
    while (*next == 0xFE) {
        FAST_ADV();
        if (!try_int_atom(&r, next)) return 0;
        if ((*next == 0xF5 || *next == 0xF6) && !try_int_mul_tail(&r, next)) return 0;
        if (!r || (((unsigned long)(v + 32768L) | (unsigned long)(r + 32768L)) > 65535UL))
            return 0;
        v = (int)v / (int)r;
    }
    *out = v;
    return *next != 0xFD;
}

static int __attribute__((noinline)) try_int_add_tail(long *out, unsigned char *next)
{
    long v = *out, r;
    if (*next >= 0xF5 && !try_int_idiv_tail(&v, next)) return 0;
    while (*next == 0xF3 || *next == 0xF4) {
        unsigned char op = *next;
        int hi;
        FAST_ADV();
        if (!try_int_atom(&r, next)) return 0;
        if (*next >= 0xF5 && !try_int_idiv_tail(&r, next)) return 0;
        v = (op == 0xF3) ? (v + r) : (v - r);
        hi = (int)(v >> 16);
        if ((unsigned int)(hi + 255) > 510U) return 0;
    }
    *out = v;
    return 1;
}

static int try_int_add(long *out, unsigned char *next)
{
    if (!try_int_atom(out, next)) return 0;
    if (*next < 0xF3) return 1;
    return try_int_add_tail(out, next);
}

static int __attribute__((noinline)) try_int_expr(long *out)
{
    unsigned char __far *saved = txt;
    unsigned char c;
    if (!try_int_atom(out, &c)) goto fail;
    if (c < 0xF0) return 1;
    if (c == 0xF2 && txt[1] < 0xF0) {
        long r;
        FAST_ADV();
        if (!try_int_atom(&r, &c)) goto fail;
        if (c >= 0xF3 && !try_int_add_tail(&r, &c)) goto fail;
        if (c >= 0xF0 && c <= 0xFE) goto fail;
        *out = (*out < r) ? -1L : 0L;
        return 1;
    }
    if (c >= 0xF3 && !try_int_add_tail(out, &c)) goto fail;
    if (c >= 0xF0 && c <= 0xF2) {
        int rel = relation_operator();
        long r;
        if (!try_int_atom(&r, &c)) goto fail;
        if (c >= 0xF3 && !try_int_add_tail(&r, &c)) goto fail;
        if (c >= 0xF0 && c <= 0xFE) goto fail;
        *out = apply_rel(rel, (*out < r) ? -1 : (*out > r ? 1 : 0));
        return 1;
    }
    if (c >= 0xF8 && c <= 0xFC) goto fail;
    return 1;
fail:
    txt = saved;
    return 0;
}

static int cvd_operand(const unsigned char __far **cursor, mbf64_t *value)
{
    unsigned char __far *saved = txt;
    txt = (unsigned char __far *)*cursor;
    numeric_function(0x1a);
    *cursor = txt;
    *value = last_expr_double;
    txt = saved;
    return !err;
}

mbf32_t expr(void)
{
    basic_numeric_eval_ext_fn evaluate =
        (basic_numeric_eval_ext_fn)mdl_numeric_eval_ext;
    unsigned int consumed = 0;
    int result;
    long iv;
    unsigned long location = (unsigned long)txt;
    unsigned int offset = (unsigned int)location;
    unsigned int *cached =
        ((unsigned int)(location >> 16) == g_prog_seg && offset)
        ? &expr_cache[(offset ^ (offset >> 6)) & (EXPR_CACHE_SLOTS - 1)]
        : 0;
    if (try_int_expr(&iv)) {
        last_expr_is_double = 0;
        return mbf32_from_i32(iv);
    }
    if (cached && *cached == offset) goto single;
    {
        int i;
        for (i = 0; i < MAXVAR && vars[i].n0; i++) sync_int_slot(&vars[i]);
    }
    array_heap_ensure();
    result = evaluate(txt, vars, (mbf64_t __far *)&last_expr_double,
                      (mbf32_t __far *)&last_expr_single, def_type_table,
                      &consumed, cvd_operand,
                      (unsigned char __far *)arrays,
                      (uint16_t __far *)basic_near_far(&array_heap_cur),
                      basic_ram_end_seg(), array_base);
    last_expr_is_double = 0;
    if (result <= -3) {
        err = (result == -3) ? ERR_OVERFLOW : ERR_ILLEGAL_FUNCTION;
        return MBF32_ZERO;
    }
    if (result == -2) {
        if (!err) err = 1;
        return MBF32_ZERO;
    }
    if (result <= 0) {
        if (cached) *cached = offset;
        goto single;
    }
    if (result > 0) {
        txt += consumed;
        last_expr_is_double = 1;
        return single_saturate(last_expr_single);
    }
single:
    {
        int direct_dbl;
        skip_ws();
        direct_dbl = rd() == 0xff && (txt[1] == 0x9a || txt[1] == 0xc0);
        cvd_end = 0;
        last_expr_is_double = 0;
        mbf32_t sv = expr_single();
        /* The double parser handles arithmetic. The string-aware fallback
           can preserve the type of a complete CVD or double VAL atom. */
        last_expr_is_double = direct_dbl && cvd_end == txt && !err;
        return sv;
    }
}

static long __attribute__((noinline)) expr_i32(void)
{
    long iv;
    if (try_int_expr(&iv)) return iv;
    return mbf32_to_i32(expr());
}

static int __attribute__((noinline)) expr_int(void)
{
    return (int)expr_i32();
}

/* PRINT USING.  Field behaviour measured on the reference ROM
   (2026-12-07, spec/basic/statements/print-using.md): '#'/'.' digit
   runs with $$, **, a leading + and trailing +/- signs, ',' groups,
   '^^^^' exponent form and the '%' overflow marker; '!' is the first
   character and '@' the whole string, while '&' and a single '\' print
   literally and '\\' is a numeric backslash field.  The pattern
   repeats for each expression and stops at the first field without a
   value. */
static void using_putc(int c) { print_putc(c); col++; }

/* A numeric field starts at the digit run; prefixes need one to follow. */
static int using_run_starts(const unsigned char *f, unsigned int len,
                            unsigned int p)
{
    return p < len && (f[p] == '#' || f[p] == '.');
}

static unsigned int using_parse_numeric(const struct BasicString *fmt,
                                        unsigned int pos,
                                        struct UsingNum *n)
{
    const unsigned char *f = fmt->data;
    unsigned int len = fmt->len, p = pos;
    n->int_digits = 0; n->frac_digits = 0;
    n->prefix = USING_PREFIX_NONE; n->suffix = USING_SUFFIX_NONE;
    n->comma = 0; n->exponent = 0; n->layout_len = 0;
    if (f[p] == '\\' && p + 1 < len && f[p + 1] == '\\') {
        n->prefix = USING_PREFIX_BACKSLASH;
        n->int_digits = 1;
        n->layout[n->layout_len++] = '#';
        return 2;
    }
    if (f[p] == '$' && p + 1 < len && f[p + 1] == '$' &&
        using_run_starts(f, len, p + 2)) {
        n->prefix = USING_PREFIX_DOLLAR; p += 2;
    } else if (f[p] == '*' && p + 1 < len && f[p + 1] == '*' &&
               using_run_starts(f, len, p + 2)) {
        n->prefix = USING_PREFIX_STAR; p += 2;
    } else if (f[p] == '+' && using_run_starts(f, len, p + 1)) {
        n->prefix = USING_PREFIX_PLUS; p += 1;
    }
    while (p < len) {
        if (f[p] == '#') {
            if (n->layout_len < USING_MAX_REGION) n->layout[n->layout_len++] = '#';
            n->int_digits++;
            p++;
        } else if (f[p] == ',' && p + 1 < len && f[p + 1] == '#') {
            if (n->layout_len < USING_MAX_REGION) n->layout[n->layout_len++] = ',';
            n->comma = 1;
            p++;
        } else break;
    }
    if (p < len && f[p] == '.' && p + 1 < len && f[p + 1] == '#') {
        p++;
        while (p < len && f[p] == '#') { n->frac_digits++; p++; }
    }
    if (p + 3 < len && f[p] == '^' && f[p + 1] == '^' &&
        f[p + 2] == '^' && f[p + 3] == '^') {
        n->exponent = 1; p += 4;
    }
    if (p < len && f[p] == '+') { n->suffix = USING_SUFFIX_PLUS; p++; }
    else if (p < len && f[p] == '-') { n->suffix = USING_SUFFIX_MINUS; p++; }
    if (n->int_digits == 0 && n->frac_digits == 0) return 0;
    return p - pos;
}

/* The render runs in the bank-2 numeric module (mdl_bank_call);
   the stack request travels by far pointer, and the returned
   bytes are emitted through the regular PRINT path. */
static void using_render(const struct UsingNum *number, mbf32_t value)
{
    struct UsingRender request;
    unsigned int i;
    request.number = number;
    request.value = value;
    mdl_bank_call(BASIC_NUM_SVC_USING,
                  (void __far *)basic_near_far(&request));
    for (i = 0; i < request.length; i++) using_putc(request.bytes[i]);
}

/* Fetches the next expression for a field: 1 = value consumed,
   0 = expression list empty (the caller stops), -1 = err set. */
static int using_fetch_value(int want_string, mbf32_t *v, struct BasicString *s)
{
    skip_ws();
    if (rd() == 0 || rd() == ':') return 0;
    if (rd() == '"' || is_string_function_token() || is_string_variable_token()) {
        if (!want_string) { err = ERR_TYPE_MISMATCH; return -1; }
        *s = string_value();
        if (err) return -1;
    } else {
        if (want_string) { err = ERR_TYPE_MISMATCH; return -1; }
        *v = expr();
        if (err) return -1;
    }
    skip_ws();
    if (rd() == ';' || rd() == ',') adv();
    return 1;
}

/* Formats one pass of the pattern.  Returns 1 on error or when a
   field finds no value (output stops there), 0 when it completes. */
static int using_application(const struct BasicString *fmt)
{
    unsigned int pos = 0;
    int saw_field = 0;
    while (pos < fmt->len) {
        unsigned char c = fmt->data[pos];
        struct BasicString s;
        struct UsingNum num;
        mbf32_t v;
        unsigned int used;
        int got;
        if (c == '!' || c == '@') {
            got = using_fetch_value(1, &v, &s);
            if (got != 1) return 1;
            saw_field = 1;
            if (c == '!') {
                if (s.len) using_putc(s.data[0]);
            } else {
                unsigned int i;
                for (i = 0; i < s.len; i++) using_putc(s.data[i]);
            }
            pos++;
            continue;
        }
        used = using_parse_numeric(fmt, pos, &num);
        if (used) {
            got = using_fetch_value(0, &v, &s);
            if (got != 1) return 1;
            saw_field = 1;
            using_render(&num, v);
            pos += used;
            continue;
        }
        if (c == '_' && pos + 1 < fmt->len) {
            using_putc(fmt->data[pos + 1]);
            pos += 2;
            continue;
        }
        using_putc(c);
        pos++;
    }
    if (!saw_field) return raise_fc();
    return 0;
}

static void st_print_using(const struct BasicString *fmt)
{
    unsigned int i;
    struct UsingNum probe;
    int has_field = 0;
    for (i = 0; i < fmt->len && !has_field; ) {
        unsigned int used;
        if (fmt->data[i] == '!' || fmt->data[i] == '@') {
            has_field = 1;
            break;
        }
        used = using_parse_numeric(fmt, i, &probe);
        if (used) has_field = 1;
        i += used ? used : 1;
    }
    if (!has_field) { err = ERR_ILLEGAL_FUNCTION; return; }
    for (;;) {
        skip_ws();
        if (rd() == 0 || rd() == ':') return;
        if (using_application(fmt)) return;
        skip_ws();
        if (rd() == ';' || rd() == ',') adv();
    }
}

/* PRINT: items separated by ';' (no space) or ',' (zone 14). */
static void st_print(void) {
    int tail_sep = 0;
    mbf32_t compared;
    print_com = 0;
    print_disk = 0;
    disk_save_err = 0;
    string_used = 0;
    skip_ws();
    if (rd() == '#') {
        int is_com = 0;
        int ch = parse_io_channel(1, 0, &is_com);
        if (ch < 0) return;
        if (is_com) print_com = 1;
        else { print_disk = 1; disk_save_fcb = disk_file_fcb[ch]; }
        skip_ws();
        if (rd() == ',') { adv(); skip_ws(); }
    }
    if (rd() == 0 || rd() == ':') {
        print_putc('\n');
        col = 0;
        print_com = 0;
        if (print_disk && disk_save_err) err = RAISED_ERROR | (int)disk_save_err;
        print_disk = 0;
        return;
    }
    for (;;) {
        skip_ws();
        if (rd() == 0xDC) {             /* USING */
            struct BasicString fmt;
            adv(); skip_ws();
            if (rd() != '"' && !is_string_function_token() &&
                !is_string_variable_token()) {
                err = ERR_ILLEGAL_FUNCTION; return;
            }
            fmt = string_value();
            if (err) return;
            skip_ws();
            if (rd() != ';') { err = RAISED_ERROR | 2; return; }
            adv();
            st_print_using(&fmt);
            if (err) { print_com = 0; print_disk = 0; return; }
            tail_sep = 0;
            skip_ws();
            if (rd() == 0 || rd() == ':') break;
            continue;
        }
        if (rd() == 0xd4) {             /* SPC is output control, not a value */
            mbf32_t count;
            adv(); skip_ws();
            if (rd() != '(') { err = 1; return; }
            adv(); count = expr(); function_close();
            while (mbf32_cmp(count, MBF32_ZERO) > 0) { print_putc(' '); col++; count = mbf32_sub(count, MBF32_ONE); }
            tail_sep = 0;
        } else if (rd() == 0xd9) {      /* TAB is output-only */
            int target;
            adv(); skip_ws();
            if (rd() != '(') { err = 1; return; }
            adv(); target = expr_int(); function_close();
            if (err) return;
            if (target < 0) target = 0;
            if (target >= screen_cols) target %= screen_cols;
            while (col < target) { print_putc(' '); col++; }
            tail_sep = 0;
        } else if (rd() == '"' && try_string_relation(&compared)) {
            if (err) return;
            out_real(compared);
            tail_sep = 0;
        } else if (rd() == '"' || is_string_function_token() ||
                   is_string_variable_token()) {
            struct BasicString s = string_value();
            unsigned int i;
            if (err) return;
            for (i = 0; i < s.len; i++) { print_putc(s.data[i]); col++; }
            tail_sep = 0;
        } else {
            mbf32_t v = expr(); if (err) return;
            if (last_expr_is_double) out_double(last_expr_double);
            else out_real(v);
            tail_sep = 0;
        }
        skip_ws();
        if (rd() == ';') { adv(); tail_sep = 1; skip_ws(); if (rd() == 0 || rd() == ':') break; continue; }
        if (rd() == ',') {
            adv(); tail_sep = 1;
            do { print_putc(' '); } while ((++col) % 14);
            skip_ws(); if (rd() == 0 || rd() == ':') break; continue;
        }
        break;
    }
    if (!tail_sep) { print_putc('\n'); col = 0; }
    print_com = 0;
    if (print_disk && disk_save_err) err = RAISED_ERROR | (int)disk_save_err;
    print_disk = 0;
}

static int copy_string_arg(char *buf, unsigned int cap)
{
    struct BasicString s = string_value();
    unsigned int i;
    if (err) return 0;
    if (s.len >= cap) { err = RAISED_ERROR | 56; return 0; }
    for (i = 0; i < s.len; i++) buf[i] = (char)s.data[i];
    buf[s.len] = 0;
    return 1;
}

static int copy_str40(char *buf)
{
    skip_ws();
    return copy_string_arg(buf, 40);
}

static int opt_hash_int(void)
{
    skip_ws();
    if (rd() == '#') adv();
    return expr_int();
}

static int end_stmt_check(void)
{
    skip_ws();
    return (rd() && rd() != ':') ? raise_err(2) : 0;
}

static int disk_open_slot(int fileno, char mode, const char *fname)
{
    disk_req.mode = (uint8_t)mode;
    disk_req.fileno = (uint8_t)fileno;
    if (!disk_req_fname(4, fname)) return 1;
    disk_file_mode[fileno] = (uint8_t)mode;
    disk_file_fcb[fileno] = disk_req.fcb;
    disk_file_eof[fileno] = 0;
    disk_file_pushback[fileno] = -1;
    disk_file_len[fileno] = disk_req.len;
    disk_file_pos[fileno] = 0;
    if (disk_buf_ch == (uint8_t)fileno) disk_buf_ch = 0;
    return 0;
}

static int st_open(void) {
    char fname[40];
    char mode = 0;
    int fileno = 0;
    if (!copy_str40(fname)) return 1;

    if (is_com_device(fname)) {
        skip_ws();
        if (rd() != 'A' || txt[1] != 1 || txt[2] != 'S') return raise_err(2);
        txt += 3;
        if (opt_hash_int() != 1 || err) return raise_err(2);
        if (end_stmt_check()) return 1;
        if (mdl_com_open()) return raise_err(2);
        com_open = 1; serial_skip_lf = 0; return 0;
    }

    skip_ws();
    if (fname[0] && !fname[1] && rd() == ',') {
        char mc = (char)(fname[0] | 0x20);
        if (mc != 'i' && mc != 'o' && mc != 'a') return raise_err(2);
        mode = mc;
        adv();
        fileno = opt_hash_int();
        if (err) return 1;
        skip_ws();
        if (rd() != ',') return raise_err(2);
        adv();
        if (!copy_str40(fname)) return 1;
    } else {
        disk_req.is_string = 0;
        disk_req.buf = txt;
        if (!disk_req_call(11)) return 1;
        mode = (char)disk_req.mode;
        txt += disk_req.len;
        fileno = opt_hash_int();
        if (err) return 1;
    }
    if (end_stmt_check()) return 1;

#ifdef __WATCOMC__
    {
        uint8_t max_files = *(volatile uint8_t __far *)0x00600504UL;
        if (fileno < 1 || fileno >= MAX_DISK_FILES || (max_files && fileno > max_files))
            return raise_err(52);
        if (disk_file_mode[fileno]) return raise_err(54);
        return disk_open_slot(fileno, mode, fname);
    }
#else
    (void)mode;
    (void)fileno;
    return raise_err(2);
#endif
}

static int st_close(void) {
    skip_ws();
    if (rd() == 0 || rd() == ':') {
        close_all_files();
        return 0;
    }
    for (;;) {
        int fileno;
        fileno = opt_hash_int();
        if (err) return 1;
        if (fileno < 1 || fileno >= MAX_DISK_FILES) return raise_err(52);
        if (fileno == 1 && com_open) {
            mdl_com_close();
            com_open = 0;
        } else if (disk_file_mode[fileno]) {
            if (disk_file_close_channel(fileno)) return 1;
        }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    return end_stmt_check();
}

/* CLS supports the reference's text, graphics, and combined clear modes.
   Graphics clearing respects the current viewport and preserves its border. */
static int st_cls(void) {
    mbf32_t mode = MBF32_ONE;
    skip_ws();
    if (rd() != 0 && rd() != ':') {
        mode = expr();
        if (err) return 1;
    }
    if (mbf32_cmp(mode, MBF32_ONE) == 0) {
        mdl_cls();
        col = 0;
    } else if (mbf32_cmp(mode, MBF32_TWO) == 0) {
        if (mdl_gfx_clear_rect(view_x1, view_y1, view_x2, view_y2,
                               view_border_enabled) == -2) {
            out_str("?DE\n"); return 1;
        }
    } else if (mbf32_cmp(mode, mbf32_from_i32(3)) == 0) {
        if (mdl_gfx_clear_rect(view_x1, view_y1, view_x2, view_y2,
                               view_border_enabled) == -2) {
            out_str("?DE\n"); return 1;
        }
        mdl_cls();
        col = 0;
    } else {
        return raise_err(2);
    }
    return 0;
}

static int st_screen(void)
{
    int mode = graphics_mode, display_switch = 1;
    int active_page = 0, display_page = -1;
    skip_ws();
    if (rd() != ',' && rd() != 0 && rd() != ':') {
        mode = expr_int();
        if (err) return 1;
    }
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if (rd() != ',' && rd() != 0 && rd() != ':') {
            display_switch = expr_int();
            if (err) return 1;
        }
    }
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if (rd() != ',' && rd() != 0 && rd() != ':') {
            active_page = expr_int();
            if (err) return 1;
        }
        skip_ws();
        if (rd() == ',') {
            adv(); skip_ws();
            if (rd() != 0 && rd() != ':') {
                display_page = expr_int();
                if (err) return 1;
            }
        }
    }
    if ((unsigned)mode > 3) {
        return err_fc();
    }
    if (active_page != 0 || display_page > 1 || display_page < -1)
        return err_fc();
    graphics_mode = mode;
    view_x1 = view_y1 = 0;
    view_x2 = 639;
    view_y2 = (mode & 2) ? 399 : 199;
    view_border_enabled = 0;
    window_active = 0;
    last_point_x = last_point_y = last_point_sx = last_point_sy = 0;
    if (mode == 0 && display_switch == 0 && display_page == 0)
        mdl_gfx_show_existing();
    else
        mdl_gfx_set_mode(mode, display_switch);
    return 0;
}

static int view_pair(int *x, int *y)
{
    skip_ws();
    if (rd() != '(') { err = 1; return 0; }
    adv(); *x = expr_int();
    if (!function_comma()) return 0;
    *y = expr_int();
    skip_ws();
    if (rd() != ')') { err = 1; return 0; }
    adv();
    return !err;
}

static void gfx_view_draw(int x1, int y1, int x2, int y2, int col, int box,
                          uint16_t style)
{
    mdl_gfx_draw(x1, y1, x2, y2, col, box, style,
                 view_x1, view_y1, view_x2, view_y2);
}

static int gfx_view_fill(int x1, int y1, int x2, int y2, int col)
{
    return mdl_gfx_fill_rect(x1, y1, x2, y2, col,
                             view_x1, view_y1, view_x2, view_y2);
}

static int st_view(void)
{
    int x1, y1, x2, y2, fill = -1, border = -1;
    if (!view_pair(&x1, &y1)) return 1;
    skip_ws();
    if (rd() != 0xf4) { err = 1; return 1; }
    adv();
    if (!view_pair(&x2, &y2)) return 1;
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if (rd() != ',') fill = expr_int();
        skip_ws();
        if (rd() == ',') { adv(); border = expr_int(); }
    }
    if (err) return 1;
    if (x1 < 0 || y1 < 0 || x2 > 639 ||
        y2 > (graphics_mode < 2 ? 199 : 399) ||
        x1 >= x2 || y1 >= y2) {
        out_str("?FC\n");
        return 1;
    }
    view_x1 = x1; view_y1 = y1; view_x2 = x2; view_y2 = y2;
    view_border_enabled = border >= 0;
    if (fill >= 0) {
        int fill_result;
        if (border >= 0)
            fill_result = gfx_view_fill(x1, y1, x2, y2, fill);
        else fill_result = mdl_gfx_fill_area(x1, y1, x2, y2, fill);
        if (fill_result == -2) { out_str("?DE\n"); return 1; }
    }
    if (view_border_enabled) {
        gfx_view_draw(x1, y1, x2, y2, border, 1, 0xffff);
    }
    last_point_x = x1; last_point_y = y1;
    last_point_sx = view_x1; last_point_sy = view_y1;
    return 0;
}

/* COLOR's foreground field supplies the default palette used by graphics
   statements; the border field uses the BIOS graphics service. */
static int st_color(void)
{
    int slot;
    skip_ws();
    if (rd() == 0xF1) {
        int index, colour;
        adv(); skip_ws();
        if (rd() != '(') { return raise_err(2); }
        adv(); index = expr_int();
        if (!function_comma()) return 1;
        colour = expr_int();
        if (!function_close() || err) return 1;
        if (index < 0 || index > 7 || colour < 0 || colour > 7) {
            err = ERR_ILLEGAL_FUNCTION; return 1;
        }
        mdl_gfx_set_palette(index, colour);
        return 0;
    }
    for (slot = 0; slot < 5; slot++) {
        mbf32_t value;
        skip_ws();
        if (rd() == 0 || rd() == ':') break;
        if (rd() == ',') { adv(); continue; }
        value = expr();
        if (err) return 1;
        {
            int ival = (int)mbf32_to_i32(value);
            if (slot == 0) mdl_set_text_color(ival);
            else if (slot == 2) mdl_gfx_set_border(ival);
            else if (slot == 3) {
                graphics_foreground = ival;
                mdl_gfx_set_foreground(ival);
            }
        }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    return err != 0;
}

static int st_def_seg(void)
{
    skip_ws();
    if (rd() != 0xE4) { err = 1; return 1; }
    adv(); skip_ws();
    if (rd() != 0xF1) { err = 1; return 1; }
    adv(); def_segment = (uint16_t)expr_int();
    return err != 0;
}

static int st_poke(void)
{
    mbf32_t address, value;
    volatile uint8_t __far *p;
    address = expr();
    if (!function_comma()) return 1;
    value = expr();
    if (err) return 1;
    p = (volatile uint8_t __far *)(((uint32_t)def_segment << 16) |
                                    (unsigned int)mbf32_to_i32(address));
    *p = (uint8_t)mbf32_to_i32(mbf32_add(value, MBF32_HALF));
    clear_caches();
    return 0;
}

static int st_out(void)
{
    int port = expr_int();
    int value;
    if (err || !function_comma()) return 1;
    value = expr_int();
    if (err) return 1;
    if (port < 0 || (unsigned int)value > 255u) return err_fc();
    mdl_port_write((uint16_t)port, (uint8_t)value);
    return 0;
}

struct MachineCallArg { uint16_t offset, segment; };
static struct MachineCallArg machine_call_args[16];

static int st_call(void)
{
    mbf32_t __far *address;
    char a, b, type;
    uint16_t offset, count = 0, i;
    skip_ws();
    if (rd() < 'A' || rd() > 'Z') { return raise_err(2); }
    read_name(&a, &b, &type);
    if (type == '$') { return raise_err(2); }
    address = find_var(a, b, type);
    if (err) return 1;
    offset = (uint16_t)mbf32_to_i32(read_numeric_cell(address, normalized_type(type)));
    skip_ws();
    if (rd() == '(') {
        adv(); skip_ws();
        if (rd() != ')') for (;;) {
            unsigned long ptr;
            unsigned int index;
            if (count == 16 || rd() < 'A' || rd() > 'Z') { return raise_err(2); }
            address = variable_pointer();
            if (err) return 1;
            if (variable_type != '%') { return raise_err(2); }
            ptr = (unsigned long)address;
            index = (unsigned int)ptr - (unsigned int)(unsigned long)vars;
            if (index < sizeof(vars)) {
                struct BasicNumericVariable *slot = &vars[index / sizeof(vars[0])];
                slot->int_value = (short)mbf32_to_i32(read_numeric_cell(address, '%'));
                slot->int_dirty = 1;
                ptr = (unsigned long)basic_near_far(&slot->int_value);
            }
            machine_call_args[count].offset = (uint16_t)ptr;
            machine_call_args[count].segment = (uint16_t)(ptr >> 16);
            count++;
            skip_ws();
            if (rd() != ',') break;
            adv(); skip_ws();
        }
        if (rd() != ')') { return raise_err(2); }
        adv();
    }
    skip_ws();
    if (rd() && rd() != ':') { return raise_err(2); }
    for (i = 0; i < count / 2; i++) {
        struct MachineCallArg tmp = machine_call_args[i];
        machine_call_args[i] = machine_call_args[count - i - 1];
        machine_call_args[count - i - 1] = tmp;
    }
#ifdef __WATCOMC__
    {
        volatile struct MachineCallArg __far *public_args =
            (volatile struct MachineCallArg __far *)0x00601e00UL;
        for (i = 0; i < count; ++i) {
            public_args[i].offset = machine_call_args[i].offset;
            public_args[i].segment = machine_call_args[i].segment;
        }
        basic_machine_call(def_segment, offset, count, 0x1e00);
    }
    clear_caches();
    return 0;
#else
    err = RAISED_ERROR | 2;
    return 1;
#endif
}

static int st_randomize(void)
{
    mbf32_t seed;
    skip_ws();
    if (rd() == 0 || rd() == ':') {
        unsigned int len;
        out_str("Random number seed (-32768 to 32767)? ");
        len = edit_read_line(input_text, sizeof(input_text) - 1, 1);
        mdl_putc('\n'); col = 0;
        if (parse_input_values(len, &seed, 1) != 0) { err = ERR_OVERFLOW; return 1; }
    } else {
        seed = expr();
        if (err) return 1;
    }
    if (mbf32_cmp(seed, 0x90800000UL) < 0 || mbf32_cmp(seed, 0x8F7FFE00UL) > 0) { err = ERR_OVERFLOW; return 1; }
    rnd_value(1, seed);
    return 0;
}

static int st_clear(void)
{
    int arg = 0;
    skip_ws();
    while (rd() != 0 && rd() != ':') {
        if (rd() != ',') {
            (void)expr();
            if (err) return 1;
        }
        skip_ws();
        if (rd() != ',') break;
        if (++arg >= 4) { err = 1; return 1; }
        adv();
        skip_ws();
    }
    if (rd() != 0 && rd() != ':') { err = 1; return 1; }
    basic_clear_vars();
    return 0;
}

static int st_width(void)
{
    int cols, rows;
    skip_ws();
    cols = expr_int();
    if (err) return 1;
    if (cols != 40 && cols != 80) return raise_fc();
    skip_ws();
    if (rd() == ',') {
        adv();
        rows = expr_int();
        if (err) return 1;
        if (rows != 20 && rows != 25) return raise_fc();
        screen_rows = rows;
    }
    screen_cols = cols;
    mdl_text_mode(screen_cols, screen_rows);
    col = 0;
    return 0;
}

static int st_mid_assign(void)
{
    char a, b, type;
    mbf32_t start, length = 0x887F0000UL;
    unsigned int offset, count, i;
    struct BasicStringVariable *target;
    struct BasicString source;
    skip_ws();
    if (rd() != '(') { err = 1; return 1; }
    adv();
    skip_ws();
    if (rd() < 'A' || rd() > 'Z') { err = 1; return 1; }
    read_name(&a, &b, &type);
    if (type != '$' || !function_comma()) { err = 1; return 1; }
    start = expr();
    skip_ws();
    if (rd() == ',') { adv(); length = expr(); }
    if (err || !function_close()) return 1;
    skip_ws();
    if (rd() != 0xF1) { err = 1; return 1; }
    adv();
    skip_ws();
    source = string_value();
    if (err) return 1;
    target = find_string_var(a, b, 0);
    if (err || mbf32_cmp(start, MBF32_ONE) < 0 ||
        mbf32_cmp(start, mbf32_from_u32(target->len)) > 0 ||
        mbf32_is_neg(length) || mbf32_cmp(length, 0x887F0000UL) > 0) {
        err = ERR_ILLEGAL_FUNCTION;
        return 1;
    }
    offset = (unsigned int)mbf32_to_u32(start) - 1;
    count = (unsigned int)mbf32_to_u32(length);
    if (count > source.len) count = source.len;
    if (count > target->len - offset) count = target->len - offset;
    /* A write can feed the next byte when both operands use the same variable. */
    for (i = 0; i < count; i++) target->data[offset + i] = source.data[i];
    return 0;
}

static void st_let(void) {   /* LET token already consumed, or bare assignment */
    mbf32_t __far *vp;
    mbf32_t value;
    char type;
    FAST_SKIP_WS();
    if (rd() >= 'A' && rd() <= 'Z') {
        unsigned char d = (unsigned char)(rd() >= 'a' && rd() <= 'z' ? rd() - 'a' + 'A' : rd());
        if (txt[2 + txt[1]] == '$' ||
            (d >= 'A' && d <= 'Z' && def_type_table[d - 'A'] == '$')) {
        char a, b, source_type;
        struct BasicString s;
        struct BasicStringVariable *target;
        read_name(&a, &b, &source_type);
        skip_ws();
        if (rd() == '(') {
            struct BasicString __far *cell = string_array_cell(a, b, last_name_hash);
            unsigned int k;
            if (!cell || err) { err = 1; return; }
            skip_ws();
            if (rd() == 0xF1 || rd() == '=') adv();
            else { err = 1; return; }
            s = string_value();
            if (err || str_array_used + s.len > sizeof(str_array_pool)) { err = 1; return; }
            for (k = 0; k < s.len; k++)
                str_array_pool[str_array_used + k] = s.data[k];
            cell->data = str_array_pool + str_array_used;
            cell->len = s.len;
            str_array_used += s.len;
            return;
        }
        if (rd() == 0xF1 || rd() == '=') adv();
        else { err = 1; return; }
        s = string_value();
        if (err || s.len > sizeof(string_vars[0].data)) { err = 1; return; }
        target = find_string_var(a, b, 1);
        target->len = (unsigned char)s.len;
        while (s.len) {
            target->data[target->len - s.len] = *s.data++;
            s.len--;
        }
        return;
        }
    }
    {
        struct BasicNumericVariable *slot = fast_scalar_cache();
        if (slot) {
            vp = &slot->v;
            type = slot->type;
        } else {
            vp = variable_pointer();
            type = variable_type;
        }
        FAST_SKIP_WS();
        {
            unsigned char eq = *txt;
            if (eq == 0xF1 || eq == '=') FAST_ADV();
            else { err = 1; return; }
        }
        if (type == '%') {
            long iv;
            if (try_int_expr(&iv)) {
                if ((unsigned long)(iv + 32768L) > 65535UL) { err = ERR_OVERFLOW; return; }
                if (slot) {
                    slot->int_value = (short)iv;
                    slot->int_dirty = 1;
                } else {
                    store_int_cell(vp, (short)iv);
                }
                return;
            }
        }
    }
    value = expr();
    if (!err) {
        if (type == '#' && last_expr_is_double)
            store_double(vp, value);
        else store_numeric(vp, type, value);
    }
}

/* DEFINT/DEFSNG/DEFDBL/DEFSTR set the first-letter default type for
   variables created after the declaration (corpus st15, 2026-12-07). */
static int st_def_type(char type)
{
    unsigned char lo, hi;
    skip_ws();
    for (;;) {
        lo = rd();
        if (lo < 'A' || lo > 'Z') goto sn;
        adv();
        if (rd() != 0) goto sn;
        adv();
        skip_ws();
        if (rd() == 0xF4) {              /* letter range '-' */
            adv(); skip_ws();
            hi = rd();
            if (hi < lo || hi > 'Z') goto sn;
            adv();
            if (rd() != 0) goto sn;
            adv();
        } else {
            hi = lo;
        }
        while (lo <= hi) def_type_table[lo++ - 'A'] = (unsigned char)type;
        skip_ws();
        if (rd() == ',') { adv(); skip_ws(); continue; }
        if (rd() == 0 || rd() == ':') { clear_caches(); return 0; }
    sn:
        err = RAISED_ERROR | 2;
        return 1;
    }
}

static int st_swap(void)
{
    mbf32_t __far *left;
    mbf32_t __far *right;
    mbf32_t value;
    char left_type, right_type;
    unsigned char __far *saved;
    skip_ws();
    saved = txt;
    if (rd() >= 'A' && rd() <= 'Z') {
        char a, b, type;
        struct BasicStringVariable *ls;
        read_name(&a, &b, &type);
        if (type == '$') {
            ls = find_string_var(a, b, 1);
            skip_ws();
            if (rd() != ',') { err = 1; return 1; }
            adv(); skip_ws();
            if (rd() >= 'A' && rd() <= 'Z') {
                char x, y, xtype;
                unsigned char tmpdata[sizeof(ls->data)];
                unsigned char tmplen;
                unsigned int i;
                struct BasicStringVariable *rs;
                read_name(&x, &y, &xtype);
                if (xtype != '$') { err = ERR_TYPE_MISMATCH; return 1; }
                rs = find_string_var(x, y, 1);
                if (err) return 1;
                tmplen = ls->len;
                for (i = 0; i < tmplen; i++) tmpdata[i] = ls->data[i];
                ls->len = rs->len;
                for (i = 0; i < rs->len; i++) ls->data[i] = rs->data[i];
                rs->len = tmplen;
                for (i = 0; i < tmplen; i++) rs->data[i] = tmpdata[i];
                return 0;
            }
            err = ERR_TYPE_MISMATCH;
            return 1;
        }
    }
    txt = saved;
    left = variable_pointer();
    if (err) return 1;
    left_type = variable_type;
    skip_ws();
    if (rd() != ',') { err = 1; return 1; }
    adv(); skip_ws();
    if (is_string_variable_token()) { err = ERR_TYPE_MISMATCH; return 1; }
    right = variable_pointer();
    right_type = variable_type;
    if (err) return 1;
    if (left_type != right_type) { err = ERR_TYPE_MISMATCH; return 1; }
    if (left_type == '#' &&
        left >= &vars[0].v && left <= &vars[MAXVAR - 1].v &&
        right >= &vars[0].v && right <= &vars[MAXVAR - 1].v) {
        struct BasicNumericVariable __far *a =
            (struct BasicNumericVariable __far *)((unsigned char __far *)left -
                offsetof(struct BasicNumericVariable, v));
        struct BasicNumericVariable __far *b =
            (struct BasicNumericVariable __far *)((unsigned char __far *)right -
                offsetof(struct BasicNumericVariable, v));
        mbf64_t exact = a->double_value;
        a->double_value = b->double_value;
        b->double_value = exact;
        value = *left;
        *left = *right;
        *right = value;
        return 0;
    }
    value = read_numeric_cell(left, left_type);
    store_numeric(left, left_type, read_numeric_cell(right, right_type));
    if (!err) store_numeric(right, right_type, value);
    if (err) return 1;
    return 0;
}

const unsigned char __far *basic_prog_base(void) {
    return (const unsigned char __far *)(((unsigned long)g_prog_seg) << 16);
}

/* ---- control flow: GOTO / FOR / NEXT / IF ----
   Legacy short-form markers remain for a few control-flow errors:
   ?UL for a jump to an undefined line, ?NF for NEXT without a
   matching FOR, ?OM when the fixed FOR stack overflows.  All halt
   the program. */

const unsigned char __far *cur_rec;          /* record being executed */
static const unsigned char __far *jump_rec;  /* transfer target record */
static unsigned char __far *jump_txt;        /* resume point in jump_rec
                                                (0 = its body start) */
static unsigned char __far *pend_txt;        /* consumed by core_run */
static const unsigned char __far *data_rec;
static const unsigned char __far *data_pos;
int read_lineref(unsigned int *out);
const unsigned char __far *find_line(unsigned int no);

/* DATA stores its payload as source bytes after the DATA token
   (spec/basic/statements/data.md, read.md).  The item scanner
   lives in the bank-2 extension module behind the F000:7700
   gate (the main bank is full); the (rec, pos) cursor pair
   travels in the request. A datum is a quoted string, a decimal
   number, or an unquoted string; the type rules are
   read.md's: a string datum into a numeric variable is an
   error, a numeric datum into a string variable yields the
   item's text as written. */
static int next_data_item(struct BasicDataRequest *req)
{
    req->rec = data_rec;
    req->pos = data_pos;
    kanji_ext_call(1, req);
    data_rec = req->rec;
    data_pos = req->pos;
    return req->status;
}

static int st_read(void)
{
    for (;;) {
        struct BasicDataRequest req;
        skip_ws();
        if (rd() >= 'A' && rd() <= 'Z') {
            /* Peek the variable's type: a string variable
               takes the string path. */
            unsigned char __far *saved = txt;
            char a, b, type;
            read_name(&a, &b, &type);
            txt = saved;
            if (type == '$') {
                unsigned int n, i;
                read_name(&a, &b, &type);
                if (err) return 1;
                skip_ws();
                if (rd() == '(') {
                    struct BasicString __far *cell = string_array_cell(a, b, last_name_hash);
                    if (!cell || err) { err = 1; return 1; }
                    if (next_data_item(&req) != 1) { err = 1; return 1; }
                    n = req.len;
                    if (str_array_used + n > sizeof(str_array_pool)) { err = 1; return 1; }
                    for (i = 0; i < n; i++) str_array_pool[str_array_used + i] = req.text[i];
                    cell->data = str_array_pool + str_array_used;
                    cell->len = n;
                    str_array_used += n;
                } else {
                    struct BasicStringVariable *target = find_string_var(a, b, 1);
                    if (err) return 1;
                    if (next_data_item(&req) != 1) { err = 1; return 1; }
                    n = req.len;
                    if (n > 79) n = 79;
                    target->len = (unsigned char)n;
                    for (i = 0; i < n; i++) target->data[i] = req.text[i];
                }
                skip_ws();
                if (rd() != ',') break;
                adv();
                continue;
            }
        }
        {
            mbf32_t __far *vp;
            char type;
            vp = variable_pointer();
            type = variable_type;
            if (err) return 1;
            if (next_data_item(&req) != 1) { err = 1; return 1; }
            if (req.is_string) { err = 1; return 1; }
            store_numeric(vp, type, req.number);
            if (err) return 1;
        }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    return 0;
}

static int st_restore(void)
{
    unsigned int no;
    const unsigned char __far *p = basic_prog_base();
    if (read_lineref(&no)) {
        p = find_line(no);
        if (!p) { err = 1; return 1; }
    }
    data_rec = p;
    data_pos = 0;
    return 0;
}

/* FOR loop stack: fixed depth, work-area (BSS) resident. */
#define MAXFOR 10
static struct {
    mbf32_t __far *vp;                  /* loop variable cell */
    struct BasicNumericVariable *slot;
    char type, is_int;
    int ilimit, istep;
    mbf32_t limit, step;
    const unsigned char __far *rec;   /* record holding the FOR */
    unsigned char __far *txt;         /* resume point just after FOR */
} forstk[MAXFOR];
static int for_sp;

/* GOSUB return stack: fixed depth, work-area (BSS) resident.
   Each frame is the resume point (record + token position) just
   after the GOSUB statement, so a RETURN resumes mid-line when
   the call was mid-line. Overflow and returning with an empty stack
   both stop execution. */
#define MAXGOSUB 10
static struct {
    const unsigned char __far *rec;   /* record holding the GOSUB */
    unsigned char __far *txt;         /* resume point just after it */
} gosubstk[MAXGOSUB];
static int gosub_sp;

/* WHILE frames retain the condition entry and its paired WEND.  The
   implementation limit is deliberately bounded like the existing FOR stack. */
#define MAXWHILE 10
static struct {
    const unsigned char __far *cond_rec;
    unsigned char __far *while_txt;
    unsigned char __far *cond_txt;
    const unsigned char __far *wend_rec;
    unsigned char __far *wend_txt;
} whilestk[MAXWHILE];
static int while_sp;

const unsigned char __far *find_line(unsigned int no) {
    const unsigned char __far *p = basic_prog_base();
    unsigned int slot = no & (LINE_CACHE_SLOTS - 1);
    if (line_cache[slot].rec && line_cache[slot].no == no &&
        (unsigned int)((unsigned long)line_cache[slot].rec >> 16) == g_prog_seg) {
        return line_cache[slot].rec;
    }
    if (cur_rec && (unsigned int)((unsigned long)cur_rec >> 16) == g_prog_seg) {
        unsigned int cur_no = (unsigned int)cur_rec[2] | ((unsigned int)cur_rec[3] << 8);
        if (no >= cur_no) p = cur_rec;
    }
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int ln = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if (link == 0) return 0;
        if ((link & 0xFF) == 0x1A && ln == 0) return 0;   /* file EOF */
        if (ln == no) {
            line_cache[slot].no = no;
            line_cache[slot].rec = p;
            return p;
        }
        if (ln > no) return 0;
        p += link;
    }
}

/* line-reference operand (0Eh + u16); returns 1 when present */
int read_lineref(unsigned int *out) {
    FAST_SKIP_WS();
    if (rd() != 0x0E) return 0;
    adv();
    unsigned int lo = (unsigned int)adv();
    *out = lo | ((unsigned int)adv() << 8);
    return 1;
}

static int do_goto(unsigned int no) {   /* 0 = transfer set, 1 = halt */
    const unsigned char __far *r = find_line(no);
    if (!r) return legacy_runtime_error(8, "?UL\n");
    jump_rec = r; jump_txt = 0;
    return 0;
}

/* IF condition: expr [ relop expr ]; relop tokens are F0 '>', F1 '=',
   F2 '<', alone or paired in either order (<=, >=, <>).  A bare
   expression is true when nonzero. */
static int cond(void) {
    long iv;
    if (try_int_expr(&iv)) return iv != 0;
    mbf32_t value = expr();
    return err ? 0 : !mbf32_is_zero(value);
}

/* Statement handlers: 0 = next statement, 1 = halt,
   2 = stop this line (transfer set, or rest of line skipped). */

static int read_label_sig(const unsigned char __far *p, char *pa, char *pb,
                          uint16_t *phash, unsigned int *consumed)
{
    unsigned int pos = 0;
    unsigned char a, cnt;
    char b = 0;
    uint16_t h = 21661U;
    int k;
    while (p[pos] >= 1 && p[pos] <= 10) pos++;
    a = p[pos++];
    if (a >= 'a' && a <= 'z') a -= 'a' - 'A';
    if (a < 'A' || a > 'Z') return 0;
    cnt = p[pos++];
    for (k = 0; k < cnt; k++) {
        unsigned char c = p[pos++];
        if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
        if (k == 0) b = (char)c;
        h = (uint16_t)((h ^ c) * 16777U);
    }
    *pa = (char)a;
    *pb = b;
    *phash = (uint16_t)(h ^ cnt);
    if (consumed) *consumed = pos;
    return 1;
}

static const unsigned char __far *find_label_record(char a, char b, uint16_t h)
{
    const unsigned char __far *p = basic_prog_base();
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int ln = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        unsigned int pos = 4;
        char ca, cb;
        uint16_t ch;
        if (link == 0 || ((link & 0xFF) == 0x1A && ln == 0)) return 0;
        while (p[pos] >= 1 && p[pos] <= 10) pos++;
        if ((p[pos] == 0xF5 || p[pos] == 0x2A) &&
            read_label_sig(p + pos + 1, &ca, &cb, &ch, 0) &&
            ca == a && cb == b && ch == h)
            return p;
        p += link;
    }
}

static int read_jump_target(const unsigned char __far **out_rec)
{
    unsigned int no;
    skip_ws();
    if (rd() == 0x0E) {
        if (!read_lineref(&no)) { return raise_err(2); }
        *out_rec = find_line(no);
    } else if (rd() == 0xF5 || rd() == 0x2A) {
        char a, b;
        uint16_t h;
        unsigned int len = 0;
        adv();
        if (!read_label_sig(txt, &a, &b, &h, &len)) {
            return raise_err(2);
        }
        txt += len;
        *out_rec = find_label_record(a, b, h);
    } else {
        return raise_err(2);
    }
    if (!*out_rec) return legacy_runtime_error(8, "?UL\n");
    return 0;
}

static int st_goto(void) {              /* GOTO token already consumed */
    const unsigned char __far *r;
    if (read_jump_target(&r)) return 1;
    jump_rec = r; jump_txt = 0;
    return 2;
}

static int do_gosub(unsigned int no)
{
    const unsigned char __far *r = find_line(no);
    if (!r) return legacy_runtime_error(8, "?UL\n");
    if (gosub_sp >= MAXGOSUB) return legacy_runtime_error(7, "?OM\n");
    gosubstk[gosub_sp].rec = cur_rec;
    gosubstk[gosub_sp].txt = txt;       /* just past the line reference */
    gosub_sp++;
    jump_rec = r; jump_txt = 0;
    return 2;
}

static int st_gosub(void) {             /* GOSUB token already consumed */
    const unsigned char __far *r;
    if (read_jump_target(&r)) return 1;
    if (gosub_sp >= MAXGOSUB) return legacy_runtime_error(7, "?OM\n");
    gosubstk[gosub_sp].rec = cur_rec;
    gosubstk[gosub_sp].txt = txt;
    gosub_sp++;
    jump_rec = r; jump_txt = 0;
    return 2;
}

static int st_return(void) {            /* RETURN token already consumed */
    if (gosub_sp <= 0) {
        print_com = 0;
        err = ERR_RETURN_WITHOUT_GOSUB;
        return 1;
    }
    gosub_sp--;
    jump_rec = gosubstk[gosub_sp].rec;
    jump_txt = gosubstk[gosub_sp].txt;
    return 2;
}

static int st_resume(void)
{
    unsigned int target = 0;
    if (!trapped_record) return raise_err(20);
    jump_rec = trapped_record;
    jump_txt = trapped_statement;
    skip_ws();
    if (rd() == 0xb7) {
        adv();
        jump_txt = statement_end(trapped_statement);
    } else if (read_lineref(&target) && target) {
        jump_rec = find_line(target);
        jump_txt = 0;
        if (!jump_rec) return raise_err(8);
    } else if (rd() && rd() != ':' && rd() != 0x99) {
        err = RAISED_ERROR | 2;
        return 1;
    }
    trapped_record = 0;
    last_error_code = 0;
    return 0;
}

static int st_on_error(void)
{
    unsigned int target;
    adv(); skip_ws();
    if (rd() != 0xa3) { return raise_err(2); }
    adv();
    if (!read_lineref(&target)) { return raise_err(2); }
    if (target && !find_line(target)) return raise_err(8);
    error_handler = target;
    if (!target && trapped_record) {
        err = RAISED_ERROR | last_error_code;
        return 1;
    }
    return 0;
}

static int st_on(void) {                /* ON token already consumed */
    mbf32_t val;
    int idx, n = 0, found = 0;
    unsigned int chosen = 0;
    unsigned char tok;
    skip_ws();
    if (rd() == 0x9d) return st_on_error();
    if (rd() == 0xD1 || rd() == 0xA6) {
        int is_help = (rd() == 0xA6);
        const unsigned char __far *target;
        adv(); skip_ws();
        if (rd() != 0xA4) { return raise_err(2); }
        adv();
        if (read_jump_target(&target)) return 1;
        if (is_help) help_trap_record = target;
        else stop_trap_record = target;
        return 0;
    }
    val = expr();
    if (err) return 1;
    if (mbf32_is_neg(val) || mbf32_cmp(val, 0x887F0000UL) > 0) {
        err = ERR_ILLEGAL_FUNCTION;
        return 1;
    }
    idx = (int)mbf32_to_i32(mbf32_add(val, MBF32_HALF));
    skip_ws();
    tok = rd();
    if (tok != 0xA3 && tok != 0xA4) { return raise_err(2); }
    adv();
    for (;;) {
        unsigned int target;
        if (!read_lineref(&target)) { return raise_err(2); }
        n++;
        if (n == idx) { chosen = target; found = 1; }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    if (!found) return 0;
    if (tok == 0xA3) {
        if (do_goto(chosen)) return 1;
        return 2;
    }
    return do_gosub(chosen);
}

static unsigned char __far *scan_control(unsigned char __far *from,
                                         const unsigned char __far **end_rec,
                                         int for_loop);

static int st_for(void) {               /* FOR token already consumed */
    mbf32_t __far *vp;
    mbf32_t init, limit, step = MBF32_ONE; int i;
    char type;
    skip_ws();
    vp = variable_pointer();
    type = variable_type;
    if (err) return 1;
    skip_ws();
    if (rd() == 0xF1 || rd() == '=') adv();
    else { return raise_err(2); }
    init = expr(); if (err) return 1;
    skip_ws();
    if (rd() == 0xDA) adv();            /* TO */
    else { return raise_err(2); }
    limit = expr(); if (err) return 1;
    skip_ws();
    if (rd() == 0xD5) { adv(); step = expr(); if (err) return 1; }  /* STEP */
    store_numeric(vp, type, init);
    if (err) return 1;
    /* Re-entering FOR cancels the previous frame and its nested frames. */
    for (i = 0; i < for_sp; i++)
        if (forstk[i].vp == vp) { for_sp = i; break; }
    init = read_numeric_cell(vp, type);
    if ((mbf32_cmp(step, MBF32_ZERO) > 0 && mbf32_cmp(init, limit) > 0) ||
        (mbf32_is_neg(step) && mbf32_cmp(init, limit) < 0)) {
        const unsigned char __far *end_rec;
        unsigned char __far *after = scan_control(txt, &end_rec, 1);
        if (!after) { err = 1; return 1; }
        if (end_rec == cur_rec) { txt = after; return 0; }
        jump_rec = end_rec;
        jump_txt = after;
        return 2;
    }
    if (for_sp >= MAXFOR) return legacy_runtime_error(7, "?OM\n");
    forstk[for_sp].vp = vp;
    forstk[for_sp].type = type;
    forstk[for_sp].limit = limit;
    forstk[for_sp].step = step;
    forstk[for_sp].is_int = 0;
    if (type == '%') {
        unsigned int off = (unsigned int)(unsigned long)vp - (unsigned int)(unsigned long)vars;
        long il, is;
        if (off < sizeof(vars) && decode_exact_float_long(limit, &il) &&
            decode_exact_float_long(step, &is) &&
            (((unsigned long)(il + 32768L) | (unsigned long)(is + 32768L)) <= 65535UL)) {
            forstk[for_sp].slot = &vars[off / sizeof(vars[0])];
            forstk[for_sp].ilimit = (int)il;
            forstk[for_sp].istep = (int)is;
            forstk[for_sp].is_int = 1;
        }
    }
    skip_ws();
    if (!rd()) {
        unsigned int link = (unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8);
        forstk[for_sp].rec = cur_rec + link;
        forstk[for_sp].txt = (unsigned char __far *)(cur_rec + link + 4);
    } else {
        forstk[for_sp].rec = cur_rec;
        forstk[for_sp].txt = txt;
    }
    for_sp++;
    return 0;
}

static int st_next(void) {              /* NEXT token already consumed */
    int idx = -1, i;
    skip_ws();
    if (rd() >= 'A' && rd() <= 'Z') {
        struct BasicNumericVariable *slot = lookup_scalar_cached();
        mbf32_t __far *vp = slot ? &slot->v : variable_pointer();
        if (err) return 1;
        for (i = for_sp - 1; i >= 0; i--)
            if (forstk[i].vp == vp) { idx = i; break; }
    } else if (for_sp > 0) {
        idx = for_sp - 1;
    }
    if (idx < 0) return legacy_runtime_error(1, "?NF\n");
    if (forstk[idx].is_int) {
        struct BasicNumericVariable *slot = forstk[idx].slot;
        long n = (long)slot->int_value + forstk[idx].istep;
        if ((unsigned long)(n + 32768L) > 65535UL) { err = ERR_OVERFLOW; return 1; }
        slot->int_value = (short)n;
        slot->int_dirty = 1;
        if ((forstk[idx].istep >= 0 && (int)n > forstk[idx].ilimit) ||
            (forstk[idx].istep < 0 && (int)n < forstk[idx].ilimit)) {
            for_sp = idx;
            return 0;
        }
    } else {
        if (forstk[idx].type == '%') sync_var_ptr(forstk[idx].vp);
        store_numeric(forstk[idx].vp, forstk[idx].type,
                      mbf32_add(*forstk[idx].vp, forstk[idx].step));
        if (err) return 1;
        if (forstk[idx].type == '%') sync_var_ptr(forstk[idx].vp);
        if ((!mbf32_is_neg(forstk[idx].step) && mbf32_cmp(*forstk[idx].vp, forstk[idx].limit) > 0) ||
            (mbf32_is_neg(forstk[idx].step) && mbf32_cmp(*forstk[idx].vp, forstk[idx].limit) < 0)) {
            for_sp = idx;
            return 0;
        }
    }
    for_sp = idx + 1;
    jump_rec = forstk[idx].rec;
    jump_txt = forstk[idx].txt;
    return 2;
}

typedef unsigned char __far *basic_control_token_ptr;
typedef basic_control_token_ptr (*basic_control_scan_ext_fn)(
    const unsigned char __far *, unsigned char __far *,
    const unsigned char __far **, int);

static unsigned char __far *scan_control(unsigned char __far *from,
                                         const unsigned char __far **end_rec,
                                         int for_loop)
{
    basic_control_scan_ext_fn scan =
        (basic_control_scan_ext_fn)mdl_basic_control_scan;
    return scan(cur_rec, from, end_rec, for_loop);
}

/* WHILE token already consumed.  The false path skips through the WEND paired
   with this condition; WEND re-evaluates the condition directly. */
static int st_while(unsigned char __far *while_txt)
{
    const unsigned char __far *end_rec = 0;
    unsigned char __far *end_txt;
    unsigned char __far *condition_txt = txt;
    int frame = -1, i, truth;
    if (while_sp && whilestk[while_sp - 1].cond_txt == condition_txt) frame = while_sp - 1;
    if (frame >= 0) {
        end_rec = whilestk[frame].wend_rec;
        end_txt = whilestk[frame].wend_txt;
    } else if (while_pair.while_token == while_txt) {
        end_rec = while_pair.wend_rec;
        end_txt = while_pair.wend_txt;
    } else {
        end_txt = scan_control(txt, &end_rec, 0);
        if (!end_txt) { err = 1; return 1; }
        while_pair.while_token = while_txt;
        while_pair.wend_rec = end_rec;
        while_pair.wend_txt = end_txt;
    }
    truth = cond();
    if (err) return 1;
    if (truth) {
        if (frame < 0) {
            if (while_sp >= MAXWHILE) { err = 1; return 1; }
            i = while_sp++;
            skip_ws();
            if (!rd()) {
                unsigned int link = (unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8);
                whilestk[i].cond_rec = cur_rec + link;
                whilestk[i].while_txt = (unsigned char __far *)(cur_rec + link + 4);
            } else {
                whilestk[i].cond_rec = cur_rec;
                whilestk[i].while_txt = txt;
            }
            whilestk[i].cond_txt = condition_txt;
            whilestk[i].wend_rec = end_rec;
            whilestk[i].wend_txt = end_txt;
        }
        return 0;
    }
    if (frame >= 0) while_sp = frame;
    if (end_rec == cur_rec) { txt = end_txt; return 0; }
    jump_rec = end_rec; jump_txt = end_txt;
    return 2;
}

/* WEND token already consumed. */
static int st_wend(void)
{
    unsigned char __far *wend_after = txt;
    int truth;
    if (!while_sp) { err = 1; return 1; }
    if (whilestk[while_sp - 1].wend_rec != cur_rec ||
        whilestk[while_sp - 1].wend_txt != wend_after) { err = 1; return 1; }
    txt = whilestk[while_sp - 1].cond_txt;
    truth = cond();
    if (err) return 1;
    if (!truth) {
        while_sp--;
        txt = wend_after;
        return 0;
    }
    if (whilestk[while_sp - 1].cond_rec == cur_rec) {
        txt = whilestk[while_sp - 1].while_txt;
        return 0;
    }
    jump_rec = whilestk[while_sp - 1].cond_rec;
    jump_txt = whilestk[while_sp - 1].while_txt;
    return 2;
}

static int st_if(void) {                /* IF token already consumed */
    int c = cond();
    unsigned char __far *els;
    int is_goto = 0;
    if (err) return 1;
    FAST_SKIP_WS();
    if (*txt == 0xD6) FAST_ADV();            /* THEN */
    else if (*txt == 0xA3) { FAST_ADV(); is_goto = 1; } /* GOTO */
    else { return raise_err(2); }
    FAST_SKIP_WS();
    if (!c) {
        unsigned long loc = (unsigned long)txt;
        unsigned int off = (unsigned int)loc;
        if ((unsigned int)(loc >> 16) == g_prog_seg && off) {
            unsigned int idx = off & (ELSE_CACHE_SLOTS - 1);
            if (else_cache[idx].if_off == off) {
                els = else_cache[idx].else_off
                    ? (unsigned char __far *)((loc & 0xFFFF0000UL) | else_cache[idx].else_off)
                    : 0;
            } else {
                els = scan_control(txt, 0, 0);
                else_cache[idx].if_off = off;
                else_cache[idx].else_off = els ? (unsigned int)(unsigned long)els : 0;
            }
        } else {
            els = scan_control(txt, 0, 0);
        }
        if (!els) { txt = (unsigned char __far *)(cur_rec + ((unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8)) - 1); return 2; }
        txt = els;
        skip_ws();
        if (rd() == 0x0E || rd() == 0xF5) {
            const unsigned char __far *r;
            if (read_jump_target(&r)) return 1;
            jump_rec = r; jump_txt = 0;
            return 2;
        }
        return 0;
    }
    if (is_goto || rd() == 0x0E || rd() == 0xF5) {
        const unsigned char __far *r;
        if (read_jump_target(&r)) return 1;
        jump_rec = r; jump_txt = 0;
        return 2;
    }
    return 0;                           /* THEN <statements>: fall in */
}

static int gfx_map_coordinate(int value, int low, int high, int screen_low,
                              int screen_high)
{
    typedef int (*basic_gfx_map_ext_fn)(int, int, int, int, int);
    basic_gfx_map_ext_fn mfn = (basic_gfx_map_ext_fn)mdl_gfx_map_coord_ext;
    return mfn(value, low, high, screen_low, screen_high);
}

static int gfx_map_point(int x, int y, int *sx, int *sy)
{
    if (!window_active) { *sx = x; *sy = y; }
    else {
        if (x < window_x1 || x > window_x2 || y < window_y1 || y > window_y2)
            return 0;
        *sx = gfx_map_coordinate(x, window_x1, window_x2, view_x1, view_x2);
        *sy = gfx_map_coordinate(y, window_y1, window_y2, view_y1, view_y2);
    }
    return *sx >= view_x1 && *sx <= view_x2 &&
           *sy >= view_y1 && *sy <= view_y2;
}

static int st_window(void)
{
    mbf32_t fx, fy;
    int x1, y1, x2, y2;
    skip_ws();
    if (rd() != '(') { err = 1; return 1; }
    adv(); fx = expr();
    if (!function_comma()) return 1;
    fy = expr(); x1 = (int)mbf32_to_i32(fx); y1 = (int)mbf32_to_i32(fy);
    skip_ws(); if (rd() != ')') { err = 1; return 1; } adv();
    skip_ws(); if (rd() != 0xF4) { err = 1; return 1; } adv();
    skip_ws(); if (rd() != '(') { err = 1; return 1; } adv();
    fx = expr(); if (!function_comma()) return 1;
    fy = expr(); x2 = (int)mbf32_to_i32(fx); y2 = (int)mbf32_to_i32(fy);
    skip_ws(); if (rd() != ')') { err = 1; return 1; } adv();
    if (err) return 1;
    if (x1 >= x2 || y1 >= y2) return err_fc();
    window_x1 = x1; window_y1 = y1; window_x2 = x2; window_y2 = y2;
    window_active = 1;
    return 0;
}

static int gfx_coordinates(int allow_default, int *x, int *y)
{
    int relative = 0, ix, iy;
    skip_ws();
    if (rd() == 0xd5) { adv(); relative = 1; skip_ws(); } /* STEP */
    if (rd() != '(') {
        if (!allow_default) { err = 1; return 0; }
        *x = last_point_x; *y = last_point_y;
        return 1;
    }
    adv(); ix = expr_int();
    if (!function_comma()) return 0;
    iy = expr_int();
    skip_ws();
    if (rd() != ')') { err = 1; return 0; }
    adv();
    if (err) return 0;
    *x = ix; *y = iy;
    if (relative) { *x += last_point_x; *y += last_point_y; }
    return 1;
}

static void gfx_update_last_point(int x, int y)
{
    last_point_x = x; last_point_y = y;
    if (window_active) {
        last_point_sx = gfx_map_coordinate(x, window_x1, window_x2,
                                            view_x1, view_x2);
        last_point_sy = gfx_map_coordinate(y, window_y1, window_y2,
                                            view_y1, view_y2);
    } else { last_point_sx = x; last_point_sy = y; }
}

static int st_point_statement(void)
{
    int x, y;
    if (!gfx_coordinates(0, &x, &y)) return 1;
    gfx_update_last_point(x, y);
    return 0;
}

static int st_pset(int preset)
{
    int x, y, sx = last_point_sx, sy = last_point_sy;
    int colour = preset ? 0 : graphics_foreground;
    if (!gfx_coordinates(1, &x, &y)) return 1;
    skip_ws();
    if (rd() == ',') { adv(); colour = expr_int(); }
    if (err) return 1;
    if (gfx_map_point(x, y, &sx, &sy)) mdl_gfx_write_pixel(sx, sy, colour);
    last_point_x = x; last_point_y = y;
    last_point_sx = sx; last_point_sy = sy;
    return 0;
}

static int st_line(void)
{
    int x1, y1, x2, y2, sx1, sy1, sx2, sy2, colour = graphics_foreground;
    int fill_colour = graphics_foreground;
    int omitted = 0, rectangle = 0;
    int fill = 0, mode_seen = 0;
    unsigned int pattern = 0xffff;
    skip_ws();
    if (rd() == 0xA7) {                /* LINE INPUT #n, var$ */
        char a, b, type;
        unsigned int length = 0, i;
        int ch, is_com = 0;
        struct BasicStringVariable *target;
        adv(); skip_ws();
        if (rd() != '#') return raise_err(2);
        ch = parse_io_channel(0, 1, &is_com);
        if (ch < 0) return 1;
        if (rd() < 'A' || rd() > 'Z') return raise_err(2);
        read_name(&a, &b, &type);
        if (type != '$' || rd() == '(') return raise_err(2);
        skip_ws();
        if (rd() && rd() != ':') return raise_err(2);
        if (is_com) {
            length = read_serial_record();
        } else if (!disk_file_read_line(ch, &length)) {
            return 1;
        }
        target = find_string_var(a, b, 1);
        target->len = (unsigned char)length;
        for (i = 0; i < length; i++) target->data[i] = input_text[i];
        return 0;
    }
    if (rd() == 0xF4) {
        x1 = last_point_x; y1 = last_point_y;
        omitted = 1;
        adv();
    } else if (!gfx_coordinates(0, &x1, &y1)) return 1;
    skip_ws();
    if (!omitted) {
        if (rd() != 0xF4) { err = 1; return 1; }
        adv();
    }
    if (!gfx_coordinates(0, &x2, &y2)) return 1;
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if (rd() == ',') {
            adv(); skip_ws();
            if (rd() == 'B') {
                rectangle = 1; mode_seen = 1;
                if (txt[1] == 1 && txt[2] == 'F') fill = 1;
                adv(); adv();
                if (fill) adv();
            } else {
                pattern = (unsigned int)(unsigned long)expr();
            }
        } else if (rd() == 'B') {
            rectangle = 1; mode_seen = 1;
            if (txt[1] == 1 && txt[2] == 'F') fill = 1;
            adv(); adv();
            if (fill) adv();
        } else {
            colour = expr_int();
            skip_ws();
            if (rd() == ',') {
                adv(); skip_ws();
                if (rd() == 'B') {
                    rectangle = 1; mode_seen = 1;
                    if (txt[1] == 1 && txt[2] == 'F') fill = 1;
                    adv(); adv();
                    if (fill) adv();
                } else if (rd() == ',') {
                    adv(); pattern = (unsigned int)(unsigned long)mbf32_to_i32(expr());
                } else {
                    pattern = (unsigned int)(unsigned long)mbf32_to_i32(expr());
                }
            }
        }
    }
    skip_ws();
    if (mode_seen && !fill && rd() == ',') {
        adv(); pattern = (unsigned int)(unsigned long)mbf32_to_i32(expr());
    }
    if (fill) {
        fill_colour = colour;
        skip_ws();
        if (rd() == ',') { adv(); fill_colour = expr_int(); }
    }
    if (err) return 1;
    if (!window_active) {
        sx1 = x1; sy1 = y1; sx2 = x2; sy2 = y2;
    }
    if (!window_active || (gfx_map_point(x1, y1, &sx1, &sy1) &&
                           gfx_map_point(x2, y2, &sx2, &sy2))) {
        gfx_view_draw(sx1, sy1, sx2, sy2, colour, rectangle, pattern);
        if (fill && gfx_view_fill(sx1, sy1, sx2, sy2, fill_colour) == -2) {
            out_str("?DE\n"); return 1;
        }
    }
    last_point_x = x2; last_point_y = y2;
    last_point_sx = sx2; last_point_sy = sy2;
    return 0;
}


static int circle_round(mbf32_t value)
{
    return (int)mbf32_to_i32(mbf32_add(value, mbf32_is_neg(value) ? 0x80800000UL : MBF32_HALF));
}

static int circle_scale(int radius, unsigned int ratio)
{
    return (radius >> 8) * ratio + (((radius & 255) * ratio + 128) >> 8);
}

static int st_circle(void)
{
    int cx = last_point_x, cy = last_point_y, radius, rx, ry;
    int colour = graphics_foreground;
    int fill = 0, fill_colour = graphics_foreground, field = 0;
    int relative = 0, flags = 0, sx, sy, ex, ey;
    mbf32_t fradius;
    unsigned int ratio = graphics_mode < 2 ? 128 : 256;
    const mbf32_t two_pi = 0x83490FDBUL;
    mbf32_t start_angle = MBF32_ZERO, end_angle = two_pi;
    struct mdl_gcircle circle;
    skip_ws();
    if (rd() == 0xd5) { adv(); relative = 1; skip_ws(); }
    if (rd() == '(') {
        mbf32_t fx, fy;
        adv(); fx = expr();
        if (!function_comma()) return 1;
        fy = expr();
        skip_ws(); if (rd() != ')') { err = 1; return 1; } adv();
        cx = (int)mbf32_to_i32(fx); cy = (int)mbf32_to_i32(fy);
        if (relative) { cx += last_point_x; cy += last_point_y; }
    }
    skip_ws(); if (rd() != ',') { err = 1; return 1; } adv();
    fradius = expr(); radius = (int)mbf32_to_i32(fradius);
    while (!err) {
        skip_ws();
        mbf32_t value;
        if (rd() != ',' || field > 5) break;
        adv(); skip_ws();
        if (rd() == ',') { field++; continue; }
        if (rd() == 'F') {
            fill = 1; fill_colour = colour; adv();
            if (rd() == 0) adv();
            field = 5;
            skip_ws();
            if (rd() == ',') {
                adv(); skip_ws();
                if (rd() != 0 && rd() != ':' && rd() != ',')
                    fill_colour = expr_int();
            }
            break;
        }
        value = expr();
        if (field == 0) colour = (int)mbf32_to_i32(value);
        else if (field == 1) start_angle = value;
        else if (field == 2) end_angle = value;
        else if (field == 3) {
            if (mbf32_cmp(value, MBF32_ZERO) <= 0 || mbf32_cmp(value, 0x89000000UL) >= 0) { err = 1; break; }
            ratio = (unsigned int)mbf32_to_u32(mbf32_mul(value, 0x89000000UL));
        }
        else { err = 1; break; }
        field++;
    }
    if (err) return 1;
    if (radius < 0) return err_fc();
    rx = ry = radius;
    if (!ratio) return err_fc();
    if (ratio < 256) ry = circle_scale(radius, ratio);
    else if (ratio > 256) rx = circle_scale(radius, (65535U / ratio) + 1);
    if (mbf32_is_neg(start_angle)) { flags |= 0x02; start_angle = mbf32_neg(start_angle); }
    if (mbf32_is_neg(end_angle)) { flags |= 0x08; end_angle = mbf32_neg(end_angle); }
    if (mbf32_cmp(start_angle, two_pi) > 0 || mbf32_cmp(end_angle, two_pi) > 0) {
        return err_fc();
    }
    sx = cx + circle_round(mbf32_mul(mbf32_from_i32(rx), cosf_soft(start_angle)));
    sy = cy - circle_round(mbf32_mul(mbf32_from_i32(ry), sinf_soft(start_angle)));
    ex = cx + circle_round(mbf32_mul(mbf32_from_i32(rx), cosf_soft(end_angle)));
    ey = cy - circle_round(mbf32_mul(mbf32_from_i32(ry), sinf_soft(end_angle)));
    if (!mbf32_is_zero(start_angle) || mbf32_cmp(end_angle, two_pi) != 0 || (flags & 0x0a))
        flags |= 0x05;
    if ((flags & 0x05) && sx == ex && sy == ey) flags |= 0x10;
    if (fill) flags |= 0x20;
    circle.cx = cx; circle.cy = cy; circle.rx = rx; circle.ry = ry;
    circle.colour = (unsigned char)colour;
    circle.flags = (unsigned char)flags;
    circle.sx = sx; circle.sy = sy; circle.ex = ex; circle.ey = ey;
    circle.fill_colour = (unsigned char)fill_colour;
    {
        uint16_t ax = 0, bx = (uint16_t)(unsigned long)&circle;
#ifdef __WATCOMC__
        ow_int_a8(ax, bx);
#else
        __asm__ volatile ("int $0xa8" : "+a" (ax), "+b" (bx)
                          : : "cc", "memory");
#endif
    }
    gfx_update_last_point(cx, cy);
    return 0;
}

static int gfx_paint_fill(int sx, int sy, int fill, int border)
{
    int left, right, top, bottom, result;
    left = view_x1 + (view_border_enabled ? 1 : 0);
    right = view_x2 - (view_border_enabled ? 1 : 0);
    top = view_y1 + (view_border_enabled ? 1 : 0);
    bottom = view_y2 - (view_border_enabled ? 1 : 0);
    result = mdl_gfx_paint_fill(sx, sy, fill, border,
                                left, right, top, bottom);
    if (result == -2) { out_str("?DE\n"); return 1; }
    if (result == 1) return err_fc();
    return 0;
}

static int st_paint(void)
{
    int x = last_point_x, y = last_point_y, sx, sy;
    int fill = graphics_foreground, border;
    int relative = 0;
    mbf32_t fx, fy;
    skip_ws();
    if (rd() == 0xd5) { adv(); relative = 1; skip_ws(); }
    if (rd() == '(') {
        adv(); fx = expr();
        if (!function_comma()) return 1;
        fy = expr();
        skip_ws(); if (rd() != ')') { err = 1; return 1; } adv();
        x = (int)mbf32_to_i32(fx); y = (int)mbf32_to_i32(fy);
        if (relative) { x += last_point_x; y += last_point_y; }
    }
    skip_ws();
    if (rd() == ',') { adv(); fill = expr_int(); }
    border = fill;
    skip_ws();
    if (rd() == ',') { adv(); border = expr_int(); }
    if (err) return 1;
    if (!gfx_map_point(x, y, &sx, &sy)) return err_fc();
    return gfx_paint_fill(sx, sy, fill, border);
}

/* Execute statements of one line body; returns 0 = next line, 1 = halt. */
static int st_def_fn(void)
{
    int index = user_fn_find();
    const unsigned char __far *parameters;
    if (err || index == MAX_USER_FN ||
        (unsigned int)((unsigned long)cur_rec >> 16) != g_prog_seg) {
        err = 1;
        return 1;
    }
    skip_ws();
    if (rd() != '(') { err = 1; return 1; }
    parameters = txt;
    txt = statement_end(txt);
    user_functions[index].parameters = parameters;
    if (index == user_function_count) user_function_count++;
    return 0;
}

static int read_opt_int_args(int *vals, int max_args)
{
    int i;
    for (i = 0; i < max_args; i++) {
        skip_ws();
        if (!rd() || rd() == ':' || rd() == 0x99) return 0;
        if (rd() != ',') {
            vals[i] = expr_int();
            if (err) return 1;
        }
        skip_ws();
        if (rd() == ',') { adv(); continue; }
        break;
    }
    skip_ws();
    if (rd() && rd() != ':' && rd() != 0x99) { return raise_err(2); }
    return 0;
}

static int st_console(void)
{
    int a[5] = {0, 0, -1, 0, 0};
    if (read_opt_int_args(a, 5)) return 1;
    if (a[2] >= 0) {
        if (a[2] > 1) return err_fc();
        mdl_show_function_keys(a[2]);
    }
    return 0;
}

static int st_locate(void)
{
    int a[3] = {0, -1, -1};
    if (read_opt_int_args(a, 3)) return 1;
    if (a[0] < 0 || a[0] > 79 || a[1] > 24 || (a[1] < 0 && a[1] != -1))
        return err_fc();
    col = a[0];
    mdl_set_cursor(a[0], a[1]);
    return 0;
}

static int disk_select_name(const char *name, uint16_t *fcb_out) {
#ifdef __WATCOMC__
    if (!disk_req_fname(7, name)) return 0;
    if (fcb_out) *fcb_out = disk_req.fcb;
    return 1;
#else
    (void)name; (void)fcb_out;
    return 0;
#endif
}

static int st_save(void) {
    char name[40];
    int need_close = 0;
    int ascii_mode = 0;
    uint8_t prev_com = print_com;
    if (!copy_str40(name)) return 1;
    skip_ws();
    if (rd() == ',') {
        unsigned char opt;
        adv();
        skip_ws();
        opt = (unsigned char)(rd() | 0x20);
        if (opt != 'a' && opt != 'p') return raise_err(2);
        ascii_mode = (opt == 'a');
        adv();
    }
    if (end_stmt_check()) return 1;
    if (!is_com_device(name)) {
#ifdef __WATCOMC__
        unsigned int used = basic_prog_used();
        if (used >= 2) used -= 2;
        disk_req.mode = ascii_mode ? 0x00 : 0x80;
        disk_req.len = (uint16_t)used;
        disk_req.buf = (unsigned char __far *)basic_prog_base();
        if (!disk_req_fname(10, name)) return 1;
        if (ascii_mode) {
            disk_save_fcb = disk_req.fcb;
            disk_save_err = 0;
            print_disk = 1;
            core_list();
            print_disk = 0;
            disk_req.fcb = disk_save_fcb;
            (void)disk_req_call(3);
            if (disk_save_err) return raise_err((int)disk_save_err);
        }
        return err ? 1 : 0;
#else
        return raise_err(2);
#endif
    }
    if (!com_open) {
        if (mdl_com_open()) return raise_err(64);
        need_close = 1;
    }
    print_com = 1;
    core_list();
    mdl_com_putc(0x1A);
    print_com = prev_com;
    if (need_close) mdl_com_close();
    return 0;
}

static unsigned char run_file_buffer[256];

static int st_files(void);
static int st_kill(void);
static int st_renum(void) {
    static struct BasicRenumRequest req;
    unsigned int args[3] = {10, 0, 10}, i;
    for (i = 0; i < 3; i++) {
        skip_ws();
        if (rd() && rd() != ':' && rd() != ',') { args[i] = (unsigned int)expr_int(); if (err) return 1; }
        skip_ws();
        if (rd() != ',') break;
        adv();
    }
    req.prog = (unsigned char __far *)basic_prog_base();
    req.new_start = args[0]; req.old_start = args[1]; req.step = args[2];
    kanji_ext_call(2, &req);
    if (req.status) return raise_fc();
    return 0;
}

static int st_draw(void) {
    static struct BasicDrawMacroRequest req;
    struct BasicString s = string_value();
    unsigned int i;
    if (err) return 1;
    req.text = (const unsigned char __far *)basic_near_far(s.data);
    req.len = s.len; req.pos = 0;
    req.x = (int16_t)last_point_x; req.y = (int16_t)last_point_y;
    req.colour = req.fill_colour = (int16_t)graphics_foreground;
    req.scale = 4; req.angle = 0; req.line_style = 0xFFFF;
    for (;;) {
        kanji_ext_call(3, &req);
        if (req.status < 0) return raise_fc();
        for (i = 0; i < req.count; i++) {
            struct BasicDrawCmd *c = &req.cmds[i];
            if (c->op == 3) {
                if (gfx_paint_fill(c->x1, c->y1, c->colour, c->x2)) return 1;
                continue;
            }
            if (c->plot) {
                if (c->op == 2)
                    gfx_view_fill(c->x1, c->y1, c->x2, c->y2, c->colour);
                else
                    gfx_view_draw(c->x1, c->y1, c->x2, c->y2, c->colour,
                                  c->op == 1, c->style);
            }
            last_point_x = last_point_sx = c->x2;
            last_point_y = last_point_sy = c->y2;
        }
        if (!req.status) break;
    }
    graphics_foreground = req.colour;
    return 0;
}

static unsigned char rnd_buf[RND_REC_SIZE];
static unsigned char rnd_store[RND_MAX_RECS][RND_REC_SIZE];
static unsigned int rnd_rec_pos = 1;
static struct RndField rnd_fields[RND_MAX_FIELDS];
static unsigned char rnd_field_cnt;
static struct BasicRndRequest rnd_rq;

static int rnd_call(int op) {
    rnd_rq.op = op; rnd_rq.buf = rnd_buf; rnd_rq.store = &rnd_store[0][0];
    rnd_rq.fields = rnd_fields; rnd_rq.field_cnt = &rnd_field_cnt; rnd_rq.rec_pos = &rnd_rec_pos;
    basic_rnd_ext_call(&rnd_rq);
    if (rnd_rq.status) return raise_fc();
    return 0;
}

#define skip_channel() (opt_hash_int(), err != 0)

static int st_field(void) {
    if (rnd_call(0) || skip_channel()) return 1;
    for (;;) {
        char a, b, type;
        skip_ws(); if (rd() != ',') break;
        adv(); rnd_rq.width = (unsigned int)expr_int(); if (err) return 1;
        skip_ws(); if (rd() == 0xFF) adv();
        if (rd() >= 'A' && rd() <= 'Z') { char ta, tb, tt; read_name(&ta, &tb, &tt); }
        else if (rd() >= 0x80) adv();
        skip_ws(); read_name(&a, &b, &type);
        if (type != '$') return raise_fc();
        rnd_rq.a = a; rnd_rq.b = b;
        if (rnd_call(1)) return 1;
        find_string_var(a, b, 1)->len = (unsigned char)rnd_rq.width;
    }
    return 0;
}

static int st_lrset(int is_right) {
    char a, b, type;
    struct BasicStringVariable *v;
    struct BasicString s;
    skip_ws(); read_name(&a, &b, &type);
    if (type != '$') { err = ERR_TYPE_MISMATCH; return 1; }
    skip_ws(); if (rd() != 0xF1) { err = 1; return 1; }
    adv(); s = string_value(); if (err) return 1;
    v = find_string_var(a, b, 1); if (err || !v) return 1;
    rnd_rq.a = a; rnd_rq.b = b;
    rnd_rq.src = s.data; rnd_rq.src_len = s.len;
    rnd_rq.dst = v->data; rnd_rq.dst_len = v->len;
    return rnd_call(is_right ? 3 : 2);
}

static int st_getput(int is_put) {
    unsigned int i, j;
    rnd_rq.width = 0;
    if (skip_channel()) return 1;
    skip_ws();
    if (rd() == ',') { adv(); rnd_rq.width = (unsigned int)expr_int(); if (err) return 1; }
    if (rnd_call(is_put ? 5 : 4)) return 1;
    if (!is_put) {
        for (i = 0; i < rnd_field_cnt; i++) {
            struct BasicStringVariable *v = find_string_var(rnd_fields[i].a, rnd_fields[i].b, 1);
            v->len = rnd_fields[i].len;
            for (j = 0; j < v->len; j++) v->data[j] = rnd_buf[rnd_fields[i].off + j];
        }
    }
    return 0;
}

static int is_str_arg(void);
static int st_type(void);
static int st_name(void);
static int st_new(void);
static int st_delete(void);
static int st_wait(void);
static int st_merge(void);
static int st_bload_bsave(int is_load);
static int st_chain(void);
static void delete_line_range(unsigned int lo, unsigned int hi);
static uint8_t tron_flag;

static void clear_run_state(void)
{
    for_sp = gosub_sp = while_sp = 0;
    stop_trap_record = 0; stop_trap_enabled = 0; stop_trap_pending = 0;
    help_trap_record = 0; help_trap_enabled = 0; help_trap_pending = 0;
    data_rec = basic_prog_base(); data_pos = 0;
}

static int exec_line(void) {
    for (;;) {
        unsigned char c = *txt;
        if ((unsigned char)(c - 1) < 0x0A) { skip_ws(); c = *txt; }
        if (c == 0) return 0;
        if (c == ':') { FAST_ADV(); continue; }
        {
            int signal = mdl_check_break();
            uint8_t *t_en = (signal == 3 || (!signal && help_trap_pending)) ? &help_trap_enabled : &stop_trap_enabled;
            uint8_t *t_pend = (t_en == &help_trap_enabled) ? &help_trap_pending : &stop_trap_pending;
            const unsigned char __far *t_rec = (t_en == &help_trap_enabled) ? help_trap_record : stop_trap_record;
            int match = (t_en == &help_trap_enabled) ? 3 : 2;
            if (signal == match && *t_en == 2) { *t_pend = 1; signal = 0; }
            if ((signal == match || (!signal && *t_pend)) && *t_en == 1 && t_rec) {
                *t_pend = 0;
                if (gosub_sp >= MAXGOSUB) return legacy_runtime_error(7, "?OM\n");
                gosubstk[gosub_sp].rec = cur_rec;
                gosubstk[gosub_sp].txt = txt;
                gosub_sp++;
                jump_rec = t_rec;
                jump_txt = 0;
                return 0;
            }
            if (signal) { break_flag = 1; return 1; }
        }
        statement_start = txt;
        /* Values retained in variables and arrays have their own storage.
           Temporary expression strings are live only for this statement. */
        string_used = 0;
        if (c == 0xFF) {                                        /* REM, or a */
            if (txt[1] == 0x81) {                               /* MID$ assignment */
                adv(); adv();
                if (st_mid_assign()) return 1;
                continue;
            }
            if (txt[1] == 0x82) {                                /* POINT */
                adv(); adv();
                if (st_point_statement()) return 1;
                continue;
            }
            if (txt[1] == 0x85) {                                /* VIEW */
                adv(); adv();
                if (st_view()) return 1;
                continue;
            }
            if (txt[1] == 0x86) {                                /* WINDOW */
                adv(); adv();
                if (st_window()) return 1;
                continue;
            }
            if (txt[1] >= 0x80 && txt[1] <= 0xCF) {             /* function-led */
                return raise_err(2);                     /* statement: v1 */
            }                                                   /* scope ends */
            while (rd()) adv();
            return 0;                                            /* REM */
        }
        if (c >= 'A' && c <= 'Z') {
            if (c == 'B' && txt[1] == 4) {
                if (txt[2] == 'L' && txt[3] == 'O' && txt[4] == 'A' && txt[5] == 'D') {
                    txt += 6;
                    if (st_bload_bsave(1)) return 1;
                    continue;
                }
                if (txt[2] == 'S' && txt[3] == 'A' && txt[4] == 'V' && txt[5] == 'E') {
                    txt += 6;
                    if (st_bload_bsave(0)) return 1;
                    continue;
                }
            }
            if (c == 'T' && txt[1] == 3 && txt[2] == 'Y' && txt[3] == 'P' &&
                txt[4] == 'E' && txt[5] != 0xF1 && txt[5] != '(') {
                txt += 5;
                if (st_type()) return 1;
                continue;
            }
            st_let();
            if (err) return 1;
            continue;
        } /* bare assign */
        if (c == 0xA8) { int r; FAST_ADV(); r = st_if(); if (r == 1) return 1; if (r == 2) return 0; continue; }      /* IF */
        if (c == 0xE1) { int r; FAST_ADV(); r = st_wend(); if (r == 1) return 1; if (r == 2) return 0; continue; } /* WEND */
        if (c == 0xE0) { int r; unsigned char __far *w = txt; adv(); r = st_while(w); if (r == 1) return 1; if (r == 2) return 0; continue; } /* WHILE */
        if (c == 0x99) { txt = (unsigned char __far *)(cur_rec + ((unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8)) - 1); return 0; }
        if (c == 0xB7) {                  /* NEXT [inner, outer, ...] */
            int r;
            do {
                adv();
                r = st_next();
                if (r == 1) return 1;
                if (r == 2) return 0;
                skip_ws();
            } while (rd() == ',');
            continue;
        }
        if (c == 0xA3) { int r; adv(); r = st_goto(); if (r == 1) return 1; return 0; }  /* GOTO */
        if (c == 0x9E) { int r; adv(); r = st_for(); if (r == 1) return 1; if (r == 2) return 0; continue; } /* FOR */
        if (c >= 0x93 && c <= 0x96) {
            static const char defs[] = "$%!#";
            adv();
            if (st_def_type(defs[c - 0x93])) return 1;
            continue;
        }
        if (c == 0xC0) { adv(); st_print(); if (err) return 1; continue; }  /* PRINT */
        if (c == 0xC3) { adv(); if (st_pset(0)) return 1; continue; } /* PSET */
        if (c == 0xC4) { adv(); if (st_pset(1)) return 1; continue; } /* PRESET */
        if (c == 0xAF) { adv(); st_let(); if (err) return 1; continue; }    /* LET */
        if (c == 0x98) {
            adv(); skip_ws();
            if (rd() == 0xa1) { adv(); if (st_def_fn()) return 1; }
            else if (rd() == 0xDD) {
                unsigned int index = 0;
                adv();
                if (rd() >= 0x10 && rd() <= 0x19) index = adv() - 0x10;
                skip_ws();
                if (rd() != 0xF1) { return raise_err(2); }
                adv();
                usr_offsets[index] = (uint16_t)expr_int();
                if (err) return 1;
                usr_defined |= (uint16_t)(1u << index);
            }
            else if (st_def_seg()) return 1;
            continue;
        }
        if (c == 0x91) { while (rd()) adv(); return 0; }        /* DATA: inert */
        if (c == 0xC8 || c == 0xB1 || c == 0x82) {
            unsigned int n = 0;
            int quote = 0, run_after;
            unsigned char __far *p = txt;
            while (*p && n < sizeof(run_file_buffer) - 1) {
                unsigned char ch = *p++;
                if (!quote && (ch == ':' || ch == 0x99)) { p--; break; }
                if (ch == '"') quote = !quote;
                run_file_buffer[n++] = ch;
            }
            run_file_buffer[n] = 0;
            if (n == sizeof(run_file_buffer) - 1) { return raise_err(2); }
            run_after = c == 0xC8 ? basic_run_file(run_file_buffer) : basic_load(run_file_buffer);
            if (!basic_last_load_ok) return 1;
            if (!run_after) { txt = p; continue; }
            clear_run_state();
            jump_rec = basic_prog_base(); jump_txt = 0;
            return 0;
        }
        {
            static const struct { uint8_t tok; int (*fn)(void); } tbl[] = {
                {0xB0, st_line}, {0x92, st_dim}, {0x9B, st_erase}, {0xBE, st_option},
                {0xA7, st_input}, {0xC7, st_read}, {0xC9, st_restore}, {0x8D, st_circle},
                {0xC5, st_paint}, {0x8E, st_color}, {0xBB, st_open}, {0x86, st_close},
                {0x8F, st_cls}, {0xD0, st_screen}, {0xD2, st_swap}, {0xD3, st_save},
                {0x88, st_clear}, {0xC2, st_poke}, {0xBC, st_out}, {0x89, st_call},
                {0xCE, st_randomize}, {0xDE, st_width}, {0x84, st_console},
                {0xAC, st_locate}, {0xA0, st_files}, {0xB3, st_files},
                {0xAA, st_kill}, {0xB8, st_name}, {0xA2, st_draw},
                {0x9F, st_field}, {0xDF, st_wait}, {0xB5, st_merge}
            };
            unsigned int ti;
            for (ti = 0; ti < sizeof(tbl) / sizeof(tbl[0]); ti++) {
                if (c == tbl[ti].tok) { adv(); if (tbl[ti].fn()) return 1; goto next_stmt; }
            }
        }
        if (c == 0x9A) { return 1; }                                       /* END */
        if (c == 0xD1 || c == 0xA6) {                                      /* STOP / HELP */
            uint8_t *en = (c == 0xD1) ? &stop_trap_enabled : &help_trap_enabled;
            uint8_t *pend = (c == 0xD1) ? &stop_trap_pending : &help_trap_pending;
            adv(); skip_ws();
            if (rd() == 0xB6 || rd() == 0xBD) { adv(); *en = 1; continue; }
            if (rd() == 0xBF) { adv(); *en = 0; *pend = 0; continue; }
            if (rd() == 0xD1) { adv(); *en = 2; continue; }
            if (c == 0xA6 && (rd() == 0 || rd() == ':')) continue;
            if (c == 0xA6) return raise_err(2);
            break_flag = 1; return 1;
        }
        if (c == 0x87) {                                                   /* CONT */
            adv();
            if (end_stmt_check()) return 1;
            if (!cont_rec) return raise_err(17);
            jump_rec = cont_rec;
            jump_txt = cont_txt;
            cont_rec = 0;
            cont_txt = 0;
            return 0;
        }
        if (c == 0xA4) { int r; adv(); r = st_gosub(); if (r == 1) return 1; return 0; }  /* GOSUB */
        if (c == 0xB6 || c == 0xBD) { int r; adv(); r = st_on(); if (r == 1) return 1; if (r == 2) return 0; continue; } /* ON */
        if (c == 0xcb) { adv(); return st_resume(); }
        if (c == 0x9d) {
            long code;
            adv();
            code = rounded_integer_operand(expr());
            if (!err)
                err = (code >= 0 && code <= 255) ? (RAISED_ERROR | (int)code) :
                                                  ERR_ILLEGAL_FUNCTION;
            return 1;
        }
        if (c == 0xF5 || c == 0x2A) {
            char a, b;
            uint16_t h;
            unsigned int len = 0;
            adv();
            if (!read_label_sig(txt, &a, &b, &h, &len)) {
                return raise_err(2);
            }
            txt += len;
            continue;
        }
        if (c == 0xB9) { adv(); return st_new(); } /* NEW */
        if (c == 0x83) { adv(); print_putc('\a'); continue; } /* BEEP */
        if (c == 0x9C) { adv(); skip_ws(); core_list_one((rd() && rd() != ':') ? (unsigned int)expr_int() : 0); return err ? 1 : 0; } /* EDIT */
        if (c == 0xCD) { adv(); return st_renum(); } /* RENUM */
        if (c == 0xB2 || c == 0xCA) { adv(); if (st_lrset(c == 0xCA)) return 1; continue; } /* LSET/RSET */
        if (c == 0xA5 || c == 0xC1) { adv(); if (st_getput(c == 0xC1)) return 1; continue; } /* GET/PUT */
        if (c == 0xD7) { adv(); tron_flag = 1; continue; } /* TRON */
        if (c == 0xD8) { adv(); tron_flag = 0; continue; } /* TROFF */
        if (c == 0x90) { adv(); return st_delete(); } /* DELETE */
        if (c == 0x8B) { adv(); return st_chain(); } /* CHAIN */
        if (c == 0x8A) { /* COMMON var[,var...] */
            adv();
            for (;;) {
                char a = 0, b = 0, t = '!';
                skip_ws();
                if (rd() < 'A' || rd() > 'Z') { return raise_err(2); }
                read_name(&a, &b, &t);
                if (rd() == '(') {
                    adv(); skip_ws();
                    if (rd() != ')') { return raise_err(2); }
                    adv();
                }
                if (common_count < MAX_COMMON) {
                    common_vars[common_count].a = a;
                    common_vars[common_count].b = b;
                    common_vars[common_count].type = t;
                    common_count++;
                }
                skip_ws();
                if (rd() != ',') break;
                adv();
            }
            continue;
        }
        if (c == 0xE2) { /* WRITE [#n,] expr[,expr...] */
            int first = 1;
            adv();
            print_com = 0;
            print_disk = 0;
            disk_save_err = 0;
            skip_ws();
            if (rd() == '#') {
                int is_com = 0;
                int ch = parse_io_channel(1, 1, &is_com);
                if (ch < 0) return 1;
                if (is_com) print_com = 1;
                else { print_disk = 1; disk_save_fcb = disk_file_fcb[ch]; }
            }
            for (;;) {
                skip_ws();
                if (rd() == 0 || rd() == ':') break;
                if (!first) print_putc(',');
                first = 0;
                if (is_str_arg()) {
                    struct BasicString s = string_value();
                    unsigned int si;
                    if (err) goto write_done;
                    print_putc('"');
                    for (si = 0; si < s.len; si++) print_putc((int)s.data[si]);
                    print_putc('"');
                } else {
                    mbf32_t v = expr();
                    if (err) goto write_done;
                    out_real(v);
                }
                skip_ws();
                if (rd() != ',') break;
                adv();
            }
            print_putc('\n');
            if (print_disk && disk_save_err) err = RAISED_ERROR | (int)disk_save_err;
write_done:
            print_com = 0;
            print_disk = 0;
            if (err) return 1;
            continue;
        }
        if (c == 0xC6) { int r; adv(); r = st_return(); if (r == 1) return 1; return 0; }  /* RETURN */
        return raise_err(2);   /* unsupported statement in v1 */
next_stmt:;
    }
}

static int is_str_arg(void)
{
    return rd() == '"' || is_string_function_token() || is_string_variable_token();
}

static int st_type(void) {
    char fname[40];
    int paging = 1, line_cnt = 0, b;
    if (!copy_str40(fname)) return 1;
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if ((rd() | 0x20) == 'n') paging = 0;
        if (rd()) adv();
    }
    if (end_stmt_check()) return 1;
#ifdef __WATCOMC__
    if (disk_open_slot(0, 'i', fname)) return 1;
    while ((b = disk_file_getc(0)) >= 0) {
        if (b == '\r') continue;
        print_putc(b);
        if (b == '\n' && paging && ++line_cnt >= 20) {
            int key = mdl_getkey();
            if (key == 0x1B || key == 'q' || key == 'Q' || key == 0x03) break;
            line_cnt = 0;
        }
    }
    (void)disk_file_close_channel(0);
    return err ? 1 : 0;
#else
    return raise_err(2);
#endif
}

static int st_files(void) {
    char pat[40];
    pat[0] = 0;
    skip_ws();
    if (is_str_arg()) {
        if (!copy_str40(pat)) return 1;
    }
    while (*txt && *txt != ':' && *txt != 0x8F) adv();
#ifdef __WATCOMC__
    {
        volatile uint8_t __far *p = (volatile uint8_t __far *)0x00603D00UL;
        uint16_t i;
        if (!disk_req_fname(8, pat)) return 1;
        for (i = 0; p[i]; i++) print_putc((char)p[i]);
    }
#endif
    return 0;
}

static int disk_cmd_fname(uint8_t op) {
    char name[40];
    if (!copy_str40(name)) return 1;
#ifdef __WATCOMC__
    return disk_req_fname(op, name) ? 0 : 1;
#else
    (void)op;
    return raise_err(2);
#endif
}

static int st_kill(void) {
    return disk_cmd_fname(5);
}

static int st_new(void) {
    *(unsigned int __far *)basic_prog_base() = 0;
    cont_rec = 0;
    cont_txt = 0;
    clear_caches();
    return 0;
}

static int st_name(void) {
    char old_name[40], new_name[40];
    if (!copy_str40(old_name)) return 1;
    skip_ws();
    /* Skip separator/AS token between old and new quoted filenames */
    while (rd() && rd() != '"' && !is_string_function_token() && !is_string_variable_token()) adv();
    if (!copy_str40(new_name)) return 1;
#ifdef __WATCOMC__
    disk_req.fname2 = (const char __far *)basic_near_far(new_name);
    return disk_req_fname(6, old_name) ? 0 : 1;
#else
    (void)old_name;
    (void)new_name;
    return raise_err(2);
#endif
}

static int st_merge(void) {
#ifdef __WATCOMC__
    disk_req.buf = (unsigned char __far *)basic_prog_base();
    disk_req.cap = basic_prog_cap();
#endif
    return disk_cmd_fname(9);
}

static int comma_u16(uint16_t *out) {
    skip_ws();
    if (rd() != ',') return raise_err(2);
    adv();
    *out = (uint16_t)expr_int();
    return err != 0;
}

static int st_bload_bsave(int is_load) {
    char fname[40];
    int has_off = 0, run_after = 0;
    uint16_t off = 0, len = 0;
    if (!copy_str40(fname)) return 1;
    skip_ws();
    if (is_load) {
        if (rd() == ',') {
            adv(); skip_ws();
            if (rd() != ',' && (rd() & 0xDFu) != 'R') {
                off = (uint16_t)expr_int();
                if (err) return 1;
                has_off = 1;
                skip_ws();
            }
            if (rd() == ',') { adv(); skip_ws(); }
            if ((rd() & 0xDFu) == 'R') { adv(); run_after = 1; }
        }
    } else {
        if (comma_u16(&off)) return 1;
        has_off = 1;
        if (comma_u16(&len)) return 1;
    }
    if (end_stmt_check()) return 1;
#ifdef __WATCOMC__
    {
        disk_req.mode = (uint8_t)has_off;
        disk_req.len = def_segment;
        disk_req.cap = off;
        disk_req.fcb = len;
        if (!disk_req_fname(is_load ? 15 : 16, fname)) return 1;
        if (is_load && run_after) {
            void (__far *entry)(void) =
                (void (__far *)(void))(((uint32_t)disk_req.len << 16) | disk_req.cap);
            entry();
        }
        return 0;
    }
#else
    (void)run_after;
    err = RAISED_ERROR | 2;
    return 1;
#endif
}

static int st_chain(void) {
    unsigned char buf[48];
    unsigned int start_line = 0;
    int is_merge = 0, keep_all = 0;
    unsigned int del_lo = 0, del_hi = 0;
    int has_delete = 0;
    const unsigned char __far *target;
    skip_ws();
    if (rd() == 0xB5) { is_merge = 1; adv(); skip_ws(); } /* MERGE */
    buf[0] = 0xC8;
    buf[1] = '"';
    if (!copy_string_arg((char *)(buf + 2), (unsigned int)(sizeof(buf) - 4))) return 1;
    {
        unsigned int l = 2;
        while (buf[l]) l++;
        buf[l++] = '"';
        buf[l] = 0;
    }
    skip_ws();
    if (rd() == ',') {
        adv(); skip_ws();
        if (rd() != ',' && rd() != 0 && rd() != ':') {
            start_line = (unsigned int)expr_int();
            if (err) return 1;
            skip_ws();
        }
        if (rd() == ',') {
            adv(); skip_ws();
            if (rd() == 'A' && txt[1] == 2 && txt[2] == 'L' && txt[3] == 'L') {
                txt += 4;
                keep_all = 1;
                skip_ws();
            }
            if (rd() == ',') { adv(); skip_ws(); }
            if (rd() == 'D' && txt[1] == 5) {
                txt += 7; skip_ws();
                del_lo = (unsigned int)expr_int();
                if (err) return 1;
                skip_ws();
                if (rd() == 0xF4 || rd() == '-') {
                    adv(); skip_ws();
                    del_hi = (unsigned int)expr_int();
                    if (err) return 1;
                } else del_hi = del_lo;
                has_delete = 1;
            }
        }
    }
    if (has_delete) delete_line_range(del_lo, del_hi);
    basic_preserve_vars = keep_all ? 1 : (common_count ? 2 : 0);
    if (is_merge) {
        (void)basic_load(buf);
    } else if (!basic_run_file(buf)) {
        basic_preserve_vars = 0;
        if (!err) err = RAISED_ERROR | 53;
        return 1;
    }
    basic_preserve_vars = 0;
    if (err) return 1;
    common_count = 0;
    clear_run_state();
    target = start_line ? find_line(start_line) : basic_prog_base();
    if (start_line && !target) return raise_err(8);
    jump_rec = target;
    jump_txt = 0;
    return 0;
}

static int wait_val(long maxv, uint16_t *out) {
    long v = rounded_integer_operand(expr());
    if (err) return 1;
    if (v < 0 || v > maxv) return raise_fc();
    *out = (uint16_t)v;
    return 0;
}

static int st_wait(void) {
    uint16_t port, mask, xor_val = 0;
    unsigned int guard;
    if (wait_val(65535L, &port)) return 1;
    skip_ws();
    if (rd() != ',') return raise_err(2);
    adv();
    if (wait_val(255L, &mask)) return 1;
    skip_ws();
    if (rd() == ',') {
        adv();
        if (wait_val(255L, &xor_val)) return 1;
    }
    for (guard = 0; guard < 65535u; guard++) {
        if (((mdl_port_read(port) ^ (uint8_t)xor_val) & (uint8_t)mask) != 0)
            break;
    }
    return 0;
}

static int parse_lineno(unsigned int *out) {
    unsigned char c = rd();
    if (c >= '0' && c <= '9') {
        unsigned int v = 0;
        while (rd() >= '0' && rd() <= '9') v = v * 10u + (unsigned int)(adv() - '0');
        *out = v;
        return 1;
    }
    if (c == 0x0F) { adv(); *out = adv(); return 1; }
    if (c >= 0x10 && c <= 0x1A) { adv(); *out = (unsigned int)(c - 0x10); return 1; }
    if (c == 0x1C || c == 0x0B || c == 0x0C) {
        adv();
        *out = (unsigned int)adv();
        *out |= (unsigned int)adv() << 8;
        return 1;
    }
    return 0;
}

static void delete_line_range(unsigned int lo, unsigned int hi) {
#ifdef __WATCOMC__
    disk_req.buf = (unsigned char __far *)basic_prog_base();
    disk_req.len = lo;
    disk_req.cap = hi;
    (void)disk_req_call(13);
#else
    (void)lo; (void)hi;
#endif
}

static int st_delete(void) {
    unsigned int lo = 0, hi = 65535u;
    skip_ws();
    if (parse_lineno(&lo)) hi = lo;
    skip_ws();
    if (rd() == 0xF4 || rd() == '-') {
        adv();
        skip_ws();
        hi = 65535u;
        parse_lineno(&hi);
    }
    if (lo > hi) return raise_fc();
    delete_line_range(lo, hi);
    return 0;
}

static void break_output(unsigned int line)
{
    print_com = 0;
    print_putc('B'); print_putc('r'); print_putc('e'); print_putc('a'); print_putc('k');
    if (line) {
        print_putc(' '); print_putc('i'); print_putc('n'); print_putc(' ');
        out_unum(line);
    }
    print_putc('\n');
}

/* Execute the record chain starting at the far record pointer p.
   Shared by core_run (the stored program) and the REPL's direct
   mode (a scratch record holding one typed line). */
static void run_records(const unsigned char __far *p) {
    err = 0; col = 0; pend_txt = 0; break_flag = 0;
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if (link == 0) return;
        if ((link & 0xFF) == 0x1A && no == 0) return;  /* file-form EOF */
        cur_rec = p;
        if (tron_flag && no) {
            print_putc('[');
            out_unum(no);
            print_putc(']');
        }
        txt = (unsigned char __far *)(p + 4);
        if (pend_txt) { txt = pend_txt; pend_txt = 0; }
        jump_rec = 0; jump_txt = 0;
        if (exec_line()) {
            if (break_flag) {
                break_flag = 0;
                if (no) {
                    cont_rec = cur_rec;
                    cont_txt = txt;
                } else {
                    cont_rec = 0;
                    cont_txt = 0;
                }
                break_output(no);
                return;
            }
            /* A bare err is the generic parse/eval failure: report
               it as the syntax error it is, through the standard
               error path (message text; "in <line>" in a program). */
            if (err == 1) err = RAISED_ERROR | 2;
            if (!has_runtime_error_message()) return;
            if (trapped_record && !error_handler) no = last_error_line;
            last_error_code = error_number();
            last_error_line = no ? no : 65535;
            if (error_handler && !trapped_record) {
                jump_rec = find_line(error_handler);
                if (jump_rec) {
                    trapped_record = p;
                    trapped_statement = statement_start;
                    jump_txt = 0;
                    print_com = 0;
                    err = 0;
                }
            }
            if (err) { runtime_error_output(no); return; }
        }
        if (jump_rec) { p = jump_rec; pend_txt = jump_txt; }
        else p += link;   /* the link field is the record length: use
                             it, never scan for 00 (a line-ref high
                             byte is 00) */
    }
}

int core_run_from(unsigned int line)
{
    const unsigned char __far *p = basic_prog_base();
    close_all_files();
    basic_clear_vars();
    clear_run_state();
    common_count = 0;
    trapped_record = 0;
    if (line && !(p = find_line(line))) {
        err = RAISED_ERROR | 8;   /* Undefined line number */
        runtime_error_output(0);
        return 1;
    }
    run_records(p);
    return err;
}

int core_run(void) { return core_run_from(0); }

/* LIST: detokenize the resident program through the same output path.
   Decoding is faithful: stored whitespace is printed as stored and no
   spacing is synthesized, so LIST output matches the reference
   detokenizer byte for byte. */
/* ---- interactive REPL (direct mode) ----
   The Ok prompt loop of the no-program cold path.  Typed lines are
   tokenized by an in-ROM mirror of tools/tokenize.py (integer
   literals only: a float-form literal, or an integer above 32767 --
   both promoted to an MBF float by the reference tokenizer -- is
   rejected with a syntax error, matching the evaluator's
   integer-only scope).
   Keyword lookup reuses the packed LIST tables in kwtab.c, searched
   in reverse; duplicate names resolve to the lowest token, as in
   tools/tokens.py, except LOAD/SAVE, whose canonical assignments
   are the later duplicates.  A numbered line is stored in the
   program area in line order (a bare number deletes it); an
   unnumbered line runs through run_records on a scratch record, so
   direct mode shares the stored program's variables and can GOTO
   into it.  Errors return to the prompt: raised errors print
   through the standard error path inside run_records (the genuine
   message text, with the executing line number in a program), and
   a bare err-flag exit is reported as a syntax error -- the two
   never overlap. */

#define LINE_MAX 128
char basic_linebuf[LINE_MAX + 1];
#define linebuf basic_linebuf
static unsigned char tokbuf[2 * LINE_MAX + 16];
static unsigned char drec[2 * LINE_MAX + 24];   /* direct-mode record */

void basic_repl_line(void) {
    const char *s = linebuf;
    unsigned int no = 0;
    int has_no = 0, blen, k;
    while (*s == ' ') s++;
    if (*s >= '0' && *s <= '9') {
        unsigned long v = 0;
        while (*s >= '0' && *s <= '9') {
            v = v * 10 + (unsigned long)(*s - '0'); s++;
        }
        if (v > 65535UL) { error_output(2, 0); return; }
        no = (unsigned int)v; has_no = 1;
        if (*s == ' ') s++;   /* the reference tokenizer splits at the
                                 first space after the number; any
                                 further spaces belong to the body */
    }
    if (has_no) {
        const char *t = s;
        while (*t == ' ' || *t == '\t') t++;
        if (*t == 0) { basic_prog_store(no, tokbuf, 0); cont_rec = 0; cont_txt = 0; user_function_count = 0; clear_caches(); return; }  /* bare
                                                                number */
    }
    blen = basic_tokenize(s, tokbuf, (int)sizeof(tokbuf));
    if (blen < 0) { error_output(2, 0); return; }
    if (has_no) { basic_prog_store(no, tokbuf, blen); cont_rec = 0; cont_txt = 0; user_function_count = 0; clear_caches(); return; }
    k = 0;
    while (tokbuf[k] >= 0x01 && tokbuf[k] <= 0x0A) k++;   /* stored spaces */
    if (tokbuf[k] == 0) return;                           /* empty line */
    if (tokbuf[k] == 0xE3) { extern void core_list_paged(void); core_list_paged(); return; }
    if (tokbuf[k] == 0xB1 || tokbuf[k] == 0xC8) {         /* LOAD / RUN */
        unsigned int line = 0;
        if (tokbuf[k] == 0xB1) {
            if (!basic_load(tokbuf + k)) return;
        } else {
            const unsigned char *p = tokbuf + k + 1;
            while (*p >= 0x01 && *p <= 0x0A) p++;
            if (*p == '"') {
                if (!basic_run_file(tokbuf + k)) return;
            } else {
                txt = tokbuf + k + 1;
                read_lineref(&line);
                skip_ws();
                if (rd()) { error_output(2, 0); return; }
            }
        }
        if (core_run_from(line)) {
            if (!has_runtime_error_message()) error_output(2, 0);
        }
        return;
    }
    drec[0] = (unsigned char)((blen + 4) & 0xFF);
    drec[1] = (unsigned char)((blen + 4) >> 8);
    drec[2] = 0; drec[3] = 0;
    for (k = 0; k < blen; k++) drec[4 + k] = tokbuf[k];
    drec[4 + blen] = 0; drec[5 + blen] = 0;   /* end-of-program link */
    run_records((const unsigned char __far *)basic_near_far(drec));
    if (err && !has_runtime_error_message()) error_output(2, 0);
}

/* Read one console line into linebuf with the REPL's editing
   keys (BS erases; other control keys are ignored).  Returns
   the line length, or -1 when CTRL+C is pressed: the partial
   line is then discarded and nothing is echoed for the break.
   Shared by the Ok loop and the AUTO session below. */
static int is_word_ch(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') || c == '_' || c == '.';
}

static int repl_read_line(void) {
    int n = 0, pos = 0, i;
    for (;;) {
        int c = mdl_getkey();
        if (c == 0x03) return -1;                       /* CTRL+C */
        if (c == 0x0D) {
            while (pos < n) mdl_putc(linebuf[pos++]);
            mdl_putc('\n');
            break;
        }
        if (c == 0x1D) {                                /* LEFT */
            if (pos > 0) { pos--; mdl_putc(0x08); }
            continue;
        }
        if (c == 0x1C) {                                /* RIGHT */
            if (pos < n) mdl_putc(linebuf[pos++]);
            continue;
        }
        if (c == 0x02) {                                /* CTRL+LEFT / CTRL+B: word left */
            while (pos > 0 && !is_word_ch((unsigned char)linebuf[pos - 1])) {
                pos--; mdl_putc(0x08);
            }
            while (pos > 0 && is_word_ch((unsigned char)linebuf[pos - 1])) {
                pos--; mdl_putc(0x08);
            }
            continue;
        }
        if (c == 0x06) {                                /* CTRL+RIGHT / CTRL+F: word right */
            while (pos < n && is_word_ch((unsigned char)linebuf[pos])) mdl_putc(linebuf[pos++]);
            while (pos < n && !is_word_ch((unsigned char)linebuf[pos])) mdl_putc(linebuf[pos++]);
            continue;
        }
        if (c == 0x08) {                                /* BS */
            if (pos > 0) {
                pos--;
                for (i = pos; i < n - 1; i++) linebuf[i] = linebuf[i + 1];
                n--;
                mdl_putc(0x08);
                for (i = pos; i < n; i++) mdl_putc(linebuf[i]);
                mdl_putc(' ');
                for (i = n; i >= pos; i--) mdl_putc(0x08);
            }
            continue;
        }
        if (c == 0x7F) {                                /* DEL */
            if (pos < n) {
                for (i = pos; i < n - 1; i++) linebuf[i] = linebuf[i + 1];
                n--;
                for (i = pos; i < n; i++) mdl_putc(linebuf[i]);
                mdl_putc(' ');
                for (i = n; i >= pos; i--) mdl_putc(0x08);
            }
            continue;
        }
        if ((c >= 0x20 && c < 0x7F) || c == 0x09) {
            if (n < LINE_MAX) {
                for (i = n; i > pos; i--) linebuf[i] = linebuf[i - 1];
                linebuf[pos] = (char)c;
                n++;
                for (i = pos; i < n; i++) mdl_putc(linebuf[i]);
                pos++;
                for (i = n; i > pos; i--) mdl_putc(0x08);
            }
            continue;
        }
        /* other control keys are ignored */
    }
    linebuf[n] = 0;
    return n;
}

/* ---- AUTO: direct-mode auto line numbering ----
   The contract (spec/basic/statements/auto.md) was measured on
   the genuine N88-BASIC(86) with the genuine_diff rig on
   2026-12-10: the prompt is the line number followed by a
   space, or by '*' when the line already exists; typed text
   stores (or replaces) the line and the number advances by
   the increment; an empty entry deletes an existing line and
   is ?UL on a missing one; CTRL+C ends the session without
   storing the pending line and without an Ok; when the next
   number would pass 65529 the session ends silently after
   the store.  AUTO <line> resets the increment to the
   default 10, while AUTO <line>, reuses the previous AUTO's
   increment (auto_prev_inc).  An increment of 0 is ?FC; a
   line number above 65529 is ?SN. */
#define AUTO_LINE_MAX 65529
static unsigned int auto_prev_inc = 10;

static const char *auto_skip_sp(const char *p) {
    while (*p == ' ' || *p == '\t') p++;
    return p;
}

static int auto_parse_num(const char **pp, unsigned int *out) {
    const char *p = *pp;
    unsigned int v = 0;
    if (*p < '0' || *p > '9') return 0;
    while (*p >= '0' && *p <= '9') {
        if (v > 6553) v = 0xFFFF;         /* saturate; the caller
                                             range-checks */
        else v = (unsigned int)(v * 10 + (unsigned int)(*p - '0'));
        p++;
    }
    *pp = p;
    *out = v;
    return 1;
}

/* If the line in linebuf is an AUTO command, run it: returns
   2 when a session ran (the caller suppresses Ok), 1 when an
   argument error was printed (the caller prints Ok as usual),
   or 0 when the line is not an AUTO command. */
static int repl_auto_command(void) {
    const char *p = auto_skip_sp(linebuf);
    unsigned int start = 10, inc = 0, no;
    int have_inc = 0, comma = 0;
    if (!((p[0] == 'A' || p[0] == 'a') && (p[1] == 'U' || p[1] == 'u') &&
          (p[2] == 'T' || p[2] == 't') && (p[3] == 'O' || p[3] == 'o')))
        return 0;
    p += 4;
    if (*p >= '0') return 0;   /* a longer identifier (AUTOx, AUTO100)
                                  or a suffixed form, not the command;
                                  the normal path reports it as ?SN */
    p = auto_skip_sp(p);
    auto_parse_num(&p, &start);
    p = auto_skip_sp(p);
    if (*p == ',') {
        comma = 1;
        p = auto_skip_sp(p + 1);
        have_inc = auto_parse_num(&p, &inc);
        p = auto_skip_sp(p);
    }
    if (*p || start < 1 || start > AUTO_LINE_MAX ||
        (have_inc && inc > AUTO_LINE_MAX)) {
        out_str("?SN\n"); return 1;
    }
    if (!have_inc) inc = comma ? auto_prev_inc : 10;
    if (inc == 0) { err_fc(); return 1; }
    auto_prev_inc = inc;
    no = start;
    for (;;) {
        int exists = find_line(no) ? 1 : 0;
        const char *t = linebuf;
        int n, blen = 0;
        out_unum(no);
        mdl_putc(exists ? '*' : ' ');
        n = repl_read_line();
        if (n < 0) break;                       /* CTRL+C */
        while (*t == ' ' || *t == '\t') t++;
        if (*t == 0 && !exists) { out_str("?UL\n"); break; }
        if (*t) {                               /* text: store it; an
                                                   empty entry on an
                                                   existing line falls
                                                   through as a delete */
            blen = basic_tokenize(linebuf, tokbuf, (int)sizeof(tokbuf));
            if (blen < 0) { out_str("?SN\n"); break; }
        }
        basic_prog_store(no, tokbuf, blen);
        cont_rec = 0; cont_txt = 0;
        user_function_count = 0; clear_caches();
        if (no > (unsigned int)(AUTO_LINE_MAX - (int)inc)) break;
        no += inc;
    }
    return 2;
}

/* The Ok prompt loop; never returns.  The program area starts
   empty: the caller reached the prompt because no resident
   program was found there. */
static void repl_loop(void) {
    for (;;) {
        int n = (int)edit_read_line((unsigned char *)linebuf, LINE_MAX, 0);
        int a;
        /* A program line gathered from a roamed-to screen line
         * and submitted unedited is stored silently: no
         * terminating newline is printed for it, and the cursor
         * moves to the row below the gathered line instead. */
        if (edit_roamed && !edit_edited &&
            linebuf[0] >= '0' && linebuf[0] <= '9') {
            if (edit_next_row > EDIT_ROWS - 1)
                edit_next_row = EDIT_ROWS - 1;
            mdl_set_cursor(0, edit_next_row);
        } else {
            mdl_putc('\n');
        }
        if (n == 0) continue;   /* empty line: no Ok */
        a = repl_auto_command();
        if (a == 2) continue;                   /* an AUTO session ran */
        if (a == 1) { out_str("Ok\n"); continue; }
        basic_repl_line();
        if (linebuf[0] < '0' || linebuf[0] > '9') out_str("Ok\n");
    }
}

void core_repl(void) {
    unsigned char __far *b = (unsigned char __far *)basic_prog_base();
    b[0] = 0; b[1] = 0;
    out_str("Ok\n");
    repl_loop();
}

void core_direct_mode(void) {
    out_str("Ok\n");
    repl_loop();
}

void core_reset_status(void) {
    basic_clear_vars();
    data_rec = basic_prog_base();
    data_pos = 0;
}

void core_boot(void) {
    const unsigned char __far *p = basic_prog_base();
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    if (link == 0) return;             /* no resident program */
    core_list();
    core_run();
}
