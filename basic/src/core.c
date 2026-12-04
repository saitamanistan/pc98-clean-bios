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
   No hardware access here: output goes through the MDL only. */
#include "mdl.h"
#include "tokenizer.h"
#include "basic_internal.h"

extern const unsigned char kwtab[];   /* packed token->name table */
extern const unsigned char functab[]; /* packed function value->name table */
unsigned int g_prog_seg;              /* set by the cold start / trampoline */

#define MAXVAR 32
static struct { char n0, n1; float v; } vars[MAXVAR];
static unsigned char __far *txt;      /* current position in token stream */
static int err;
static int col;
static int print_com;
static int com_open;

void basic_clear_vars(void)
{
    int i;
    for (i = 0; i < MAXVAR; i++) vars[i].n0 = 0;
}
static void print_putc(int c) { if (print_com) mdl_com_putc(c); else mdl_putc(c); }
void out_unum(unsigned int u);

static unsigned char rd(void) { return *txt; }
static unsigned char adv(void) { return *txt++; }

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
static void out_real(float x) {
    unsigned long sig, scale=100000UL;
    char digs[6];
    int neg=x<0.0f, exp10=0, i, n=6, point, width=0;
    if (neg) x=-x;
    if (x==0.0f) { if(neg) print_putc('-'); else print_putc(' '); print_putc('0'); print_putc(' '); col+=3; return; }
    while (x>=10.0f) { x/=10.0f; exp10++; }
    while (x<1.0f) { x*=10.0f; exp10--; }
    sig=(unsigned long)(x*(float)scale+0.5f);
    if (sig>=1000000UL) { sig/=10UL; exp10++; }
    scale=100000UL;
    for(i=0;i<6;i++) { digs[i]=(char)(sig/scale); sig%=scale; scale/=10UL; }
    if (neg) print_putc('-'); else print_putc(' '); width++;
    point=exp10+1;
    if (exp10>=-4 && exp10<6) {
        if (point<=0) {
            print_putc('0'); print_putc('.'); width+=2;
            for(i=0;i < -point;i++) { print_putc('0'); width++; }
            while(n>1 && digs[n-1]==0) n--;
            for(i=0;i<n;i++) { print_putc('0'+digs[i]); width++; }
        } else {
            for(i=0;i<point && i<6;i++) { print_putc('0'+digs[i]); width++; }
            for(i=6;i<point;i++) { print_putc('0'); width++; }
            n=6-point;
            while(n>0 && digs[point+n-1]==0) n--;
            if(n>0) { print_putc('.'); width++; for(i=0;i<n;i++) { print_putc('0'+digs[point+i]); width++; }
            }
        }
    } else {
        print_putc('0'+digs[0]); width++;
        while(n>1 && digs[n-1]==0) n--;
        if(n>1) { print_putc('.'); width++; for(i=1;i<n;i++) { print_putc('0'+digs[i]); width++; }
        }
        print_putc('e'); print_putc(exp10<0?'-':'+'); width+=2;
        if(exp10<0) exp10=-exp10;
        out_unum((unsigned int)exp10); width += exp10>=100?3:(exp10>=10?2:1);
    }
    print_putc(' '); col+=width+1;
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

static float __far *find_var(char a, char b) {
    int i;
    for (i = 0; i < MAXVAR; i++) {
        if (vars[i].n0 == a && vars[i].n1 == b) return &vars[i].v;
        if (vars[i].n0 == 0) { vars[i].n0 = a; vars[i].n1 = b; vars[i].v = 0; return &vars[i].v; }
    }
    err = 1; return &vars[0].v;
}

/* whitespace in the token stream: space runs 01h-08h, TAB 09h,
   space-run-of-10 0Ah */
static void skip_ws(void) { while (rd() >= 0x01 && rd() <= 0x0A) adv(); }

/* counted name: first char, count byte, that many chars, optional
   type suffix; variable identity is the first two chars (v1 scope) */
static void read_name(char *pa, char *pb) {
    char a = (char)adv(), b = 0;
    unsigned char cnt = adv();
    int k;
    for (k = 0; k < cnt; k++) { char c = (char)adv(); if (k == 0) b = c; }
    if (rd() == '$' || rd() == '%' || rd() == '!' || rd() == '#') adv();
    *pa = a; *pb = b;
}
static float expr(void);

/* Single-precision elementary functions. The ROM's elementary-function
   ABI is not used here; these bounded series keep the implementation
   freestanding and are refined against numeric regression cases. */
static float absf(float x) { return x < 0.0f ? -x : x; }
static float sqrtf_soft(float x) {
    float y;
    int i;
    if (x < 0.0f) { err = 1; return 0.0f; }
    if (x == 0.0f) return 0.0f;
    y = x >= 1.0f ? x : 1.0f;
    for (i = 0; i < 14; i++) y = (y + x / y) * 0.5f;
    return y;
}
static float sinf_soft(float x) {
    float x2, t, s;
    while (x > 3.14159265f) x -= 6.28318530f;
    while (x < -3.14159265f) x += 6.28318530f;
    x2 = x*x; t=x; s=x;
    t = -t*x2/6.0f; s += t;
    t = -t*x2/20.0f; s += t;
    t = -t*x2/42.0f; s += t;
    t = -t*x2/72.0f; s += t;
    t = -t*x2/110.0f; s += t;
    return s;
}
static float cosf_soft(float x) { return sinf_soft(x + 1.57079632f); }
static float atanf_soft(float x) {
    float x2, t, s;
    int neg = x < 0.0f;
    if (neg) x = -x;
    if (x > 1.0f) { float a = 1.57079632f - atanf_soft(1.0f/x); return neg ? -a : a; }
    if (x > 0.5f) { float a = 0.78539816f + atanf_soft((x-1.0f)/(x+1.0f)); return neg ? -a : a; }
    x2=x*x; t=x; s=x;
    t *= -x2/3.0f; s += t;
    t *= -x2*3.0f/5.0f; s += t;
    t *= -x2*5.0f/7.0f; s += t;
    t *= -x2*7.0f/9.0f; s += t;
    t *= -x2*9.0f/11.0f; s += t;
    t *= -x2*11.0f/13.0f; s += t;
    return neg ? -s : s;
}
static float expf_soft(float x) {
    float term=1.0f, sum=1.0f, r;
    int i, n;
    if (x > 88.0f) { err=1; return 0.0f; }
    if (x < -87.0f) return 0.0f;
    n=(int)(x/0.69314718f);
    r=x-(float)n*0.69314718f;
    for (i=1; i<=14; i++) { term *= r/(float)i; sum += term; }
    if(n>0) while(n--) sum*=2.0f;
    else while(n++) sum*=0.5f;
    return sum;
}
static float logf_soft(float x) {
    float z, z2, t, sum;
    int e=0, i;
    if (x <= 0.0f) { err=1; return 0.0f; }
    while (x >= 2.0f) { x *= 0.5f; e++; }
    while (x < 1.0f) { x *= 2.0f; e--; }
    z=(x-1.0f)/(x+1.0f); z2=z*z; t=z; sum=z;
    for (i=3; i<=21; i+=2) { t *= z2; sum += t/(float)i; }
    return 2.0f*sum + (float)e*0.69314718f;
}
static float intf_soft(float x) {
    long n=(long)x;
    if ((float)n > x) n--;
    return (float)n;
}
static float powf_soft(float x, float y) {
    long n=(long)y; float r=1.0f; int neg=y<0.0f, k;
    if (x==0.0f && neg) { err=2; return 0.0f; }
    if ((float)n == y && n >= -127 && n <= 127) {
        if (neg) n=-n;
        for (k=0; k<(int)n; k++) r *= x;
        return neg ? 1.0f/r : r;
    }
    if (x <= 0.0f) { err=1; return 0.0f; }
    return expf_soft(y*logf_soft(x));
}
static float numeric_function(unsigned char fn) {
    float x=expr();
    skip_ws(); if (rd() == ')') adv(); else err=1;
    if (err) return 0.0f;
    switch (fn) {
    case 0x10: return absf(x);                         /* ABS */
    case 0x11: return atanf_soft(x);                   /* ATN */
    case 0x15: { float r=x<0.0f ? -0.5f : 0.5f; long n=(long)(x+r); if(n < -32768L || n > 32767L) { err=1; return 0.0f; } return (float)n; } /* CINT */
    case 0x16: return x;                               /* CSNG */
    case 0x17: return x;                               /* CDBL projected to ROM single precision */
    case 0x1B: return cosf_soft(x);                    /* COS */
    case 0x20: return expf_soft(x);                    /* EXP */
    case 0x22: return x < 0.0f ? (float)(long)(x) : (float)(long)x; /* FIX */
    case 0x26: return intf_soft(x);                    /* INT */
    case 0x2A: return logf_soft(x);                    /* LOG */
    case 0x39: return x > 0.0f ? 1.0f : (x < 0.0f ? -1.0f : 0.0f); /* SGN */
    case 0x3A: return sqrtf_soft(x);                    /* SQR */
    case 0x3B: return sinf_soft(x);                     /* SIN */
    case 0x3F: { float c=cosf_soft(x); if (absf(c)<0.000001f) { err=1; return 0.0f; } return sinf_soft(x)/c; }
    default: err=1; return 0.0f;
    }
}

/* expression evaluator: operator tokens F3..F6 are + - * / */
static float primary(void) {
    unsigned char c;
    float v;
    skip_ws();
    c = rd();
    if (c == 0xFF && txt[1] >= 0x90 && txt[1] <= 0xBF) {
        unsigned char fn; adv(); fn=(unsigned char)(adv()-0x80);
        skip_ws(); if (rd() != '(') { err=1; return 0.0f; } adv();
        return numeric_function(fn);
    }
    if (c == '(') { adv(); v = expr(); skip_ws(); if (rd() == ')') adv(); return v; }
    if (c == 0x0F) { adv(); return (float)adv(); }
    if (c >= 0x10 && c <= 0x1A) { adv(); return (float)(c - 0x10); }
    if (c == 0x1C) { unsigned int lo; adv(); lo = adv(); lo |= (unsigned int)adv() << 8; return (float)(int)(short)lo; }
    if (c == 0x0C) { unsigned int lo; adv(); lo = adv(); lo |= (unsigned int)adv() << 8; return (float)lo; }
    if (c == 0x1D) {
        unsigned long m; int k; float x;
        adv(); m = 0x800000UL | (unsigned long)adv();
        m |= (unsigned long)adv() << 8; m |= (unsigned long)adv() << 16;
        k = (int)adv() - 152; x = (float)m;
        while (k > 0) { x *= 2.0f; k--; }
        while (k < 0) { x /= 2.0f; k++; }
        return x;
    }
    if (c == 0x1F) {
        float f, place, x; int i, k;
        adv();
        f=0.0f; place=1.0f/128.0f;
        for (i=6; i>=0; i--) { f+=(float)txt[i]*place; place/=256.0f; }
        txt+=7;
        k=(int)adv()-129; x=1.0f+f;
        while (k>0) { x*=2.0f; k--; }
        while (k<0) { x/=2.0f; k++; }
        return x;
    }
    if (c >= 'A' && c <= 'Z') { char a, b; read_name(&a, &b); return *find_var(a, b); }
    err = 1; return 0;
}
static float factor(void);
static float power(void) {
    float x=primary();
    skip_ws();
    if (rd() == 0xF7) { adv(); x=powf_soft(x,factor()); }
    return x;
}
static float factor(void) {
    skip_ws();
    if (rd() == 0xF4) { adv(); return -factor(); }
    if (rd() == 0xF3) { adv(); return factor(); }
    return power();
}
static float term(void) {
    float v = factor();
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0xF5) { adv(); v = v * factor(); }
        else if (c == 0xF6) { float d; adv(); d = factor(); if (d == 0.0f) { err = 2; return 0; } v = v / d; }
        else return v;
    }
}
static float expr(void) {
    float v = term();
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0xF3) { adv(); v = v + term(); }
        else if (c == 0xF4) { adv(); v = v - term(); }
        else return v;
    }
}

/* PRINT: items separated by ';' (no space) or ',' (zone 14). */
static void st_print(void) {
    int tail_sep = 0;
    print_com = 0;
    skip_ws();
    if (rd() == '#') {
        adv(); skip_ws();
        if (rd() != 0x11) { out_str("?SN\n"); return; }
        adv();
        if (!com_open) { out_str("?SN\n"); return; }
        print_com = 1; skip_ws();
        if (rd() == ',') { adv(); skip_ws(); }
    }
    if (rd() == 0 || rd() == ':') { print_putc('\n'); col=0; print_com=0; return; }
    for (;;) {
        skip_ws();
        if (rd() == '"') {
            int span = 0;   /* inside an ESC K .. ESC H graphic span */
            adv();
            while (rd() && (span || rd() != '"')) {
                unsigned char c = adv();
                print_putc(c); col++;
                if (c == 0x1B && rd() == 'K') span = 1;
                else if (c == 0x1B && rd() == 'H') span = 0;
            }
            if (rd() == '"') adv();
            tail_sep = 0;
        } else {
            float v = expr(); if (err) return;
            out_real(v);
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
}

static int st_open(void) {
    int i; char name[6];
    skip_ws();
    if (rd() != '"') { out_str("?SN\n"); return 1; }
    adv(); for (i=0; i<5 && rd() && rd()!='"'; i++) name[i]=(char)adv();
    name[i]=0;
    if (rd()!='"' || i!=5 || name[0]!='C' || name[1]!='O' || name[2]!='M' || name[3]!='1' || name[4]!=':') { out_str("?SN\n"); return 1; }
    adv(); skip_ws();
    if (rd()!='A' || txt[1]!=1 || txt[2]!='S') { out_str("?SN\n"); return 1; }
    adv(); adv(); adv(); skip_ws();
    if (rd()!='#') { out_str("?SN\n"); return 1; }
    adv(); skip_ws(); if (rd()!=0x11) { out_str("?SN\n"); return 1; }
    adv(); skip_ws(); if (rd()!=0 && rd()!=':') { out_str("?SN\n"); return 1; }
    if (mdl_com_open()) { out_str("?SN\n"); return 1; }
    com_open=1; return 0;
}

static int st_close(void) {
    skip_ws(); if (rd()!='#') { out_str("?SN\n"); return 1; }
    adv(); skip_ws(); if (rd()!=0x11) { out_str("?SN\n"); return 1; }
    adv(); skip_ws(); if (rd()!=0 && rd()!=':') { out_str("?SN\n"); return 1; }
    if (!com_open) { out_str("?SN\n"); return 1; }
    mdl_com_close(); com_open=0; return 0;
}

/* Text-only CLS for this ROM milestone. The optional graphics clear modes
   need graphics viewport state that this interpreter does not implement. */
static int st_cls(void) {
    float mode = 1.0f;
    skip_ws();
    if (rd() != 0 && rd() != ':') {
        mode = expr();
        if (err) return 1;
    }
    if (mode != 1.0f) { out_str("?SN\n"); return 1; }
    mdl_cls();
    col = 0;
    return 0;
}

static void st_let(void) {   /* LET token already consumed, or bare assignment */
    char a, b; float __far *vp;
    skip_ws();
    read_name(&a, &b);
    vp = find_var(a, b);
    skip_ws();
    if (rd() == 0xF1) adv();                     /* '=' token */
    else if (rd() == '=') adv();
    *vp = expr();
}

const unsigned char __far *basic_prog_base(void) {
    return (const unsigned char __far *)(((unsigned long)g_prog_seg) << 16);
}

/* ---- control flow: GOTO / FOR / NEXT / IF ----
   Error markers follow the existing ?SN style: ?UL for a jump to an
   undefined line, ?NF for NEXT without a matching FOR, ?OM when the
   fixed FOR stack overflows.  All halt the program. */

static const unsigned char __far *cur_rec;   /* record being executed */
static const unsigned char __far *jump_rec;  /* transfer target record */
static unsigned char __far *jump_txt;        /* resume point in jump_rec
                                                (0 = its body start) */
static unsigned char __far *pend_txt;        /* consumed by core_run */

/* FOR loop stack: fixed depth, work-area (BSS) resident. */
#define MAXFOR 10
static struct {
    float __far *vp;                  /* loop variable cell */
    float limit, step;
    const unsigned char __far *rec;   /* record holding the FOR */
    unsigned char __far *txt;         /* resume point just after FOR */
} forstk[MAXFOR];
static int for_sp;

/* GOSUB return stack: fixed depth, work-area (BSS) resident.
   Each frame is the resume point (record + token position) just
   after the GOSUB statement, so a RETURN resumes mid-line when
   the call was mid-line.  Overflow prints ?OM, a RETURN with an
   empty stack prints ?RG; both halt, in the ?NF style. */
#define MAXGOSUB 10
static struct {
    const unsigned char __far *rec;   /* record holding the GOSUB */
    unsigned char __far *txt;         /* resume point just after it */
} gosubstk[MAXGOSUB];
static int gosub_sp;

static const unsigned char __far *find_line(unsigned int no) {
    const unsigned char __far *p = basic_prog_base();
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int ln = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if (link == 0) return 0;
        if ((link & 0xFF) == 0x1A && ln == 0) return 0;   /* file EOF */
        if (ln == no) return p;
        p += link;
    }
}

/* line-reference operand (0Eh + u16); returns 1 when present */
static int read_lineref(unsigned int *out) {
    skip_ws();
    if (rd() != 0x0E) return 0;
    adv();
    *out = (unsigned int)adv() | ((unsigned int)adv() << 8);
    return 1;
}

static int do_goto(unsigned int no) {   /* 0 = transfer set, 1 = halt */
    const unsigned char __far *r = find_line(no);
    if (!r) { out_str("?UL\n"); return 1; }
    jump_rec = r; jump_txt = 0;
    return 0;
}

/* IF condition: expr [ relop expr ]; relop tokens are F0 '>', F1 '=',
   F2 '<', alone or paired in either order (<=, >=, <>).  A bare
   expression is true when nonzero. */
static int cond(void) {
    float l = expr(), r; int op = 0; /* op: 1 =  2 <  3 >  4 <=  5 >=  6 <> */
    unsigned char c;
    if (err) return 0;
    skip_ws();
    c = rd();
    if (c != 0xF0 && c != 0xF1 && c != 0xF2) return l != 0;
    adv();
    op = (c == 0xF1) ? 1 : (c == 0xF2) ? 2 : 3;
    skip_ws();
    c = rd();
    if (c == 0xF0 || c == 0xF1 || c == 0xF2) {
        adv();
        if (op == 2 && c == 0xF1) op = 4;        /* <= */
        else if (op == 2 && c == 0xF0) op = 6;   /* <> */
        else if (op == 3 && c == 0xF1) op = 5;   /* >= */
        else if (op == 1 && c == 0xF2) op = 4;   /* =< */
        else if (op == 1 && c == 0xF0) op = 5;   /* => */
        else { err = 1; return 0; }
    }
    r = expr();
    if (err) return 0;
    switch (op) {
        case 1: return l == r;
        case 2: return l < r;
        case 3: return l > r;
        case 4: return l <= r;
        case 5: return l >= r;
        default: return l != r;
    }
}

/* Statement handlers: 0 = next statement, 1 = halt,
   2 = stop this line (transfer set, or rest of line skipped). */

static int st_goto(void) {              /* GOTO token already consumed */
    unsigned int no;
    if (!read_lineref(&no)) { out_str("?SN\n"); return 1; }
    if (do_goto(no)) return 1;
    return 2;
}

static int st_gosub(void) {             /* GOSUB token already consumed */
    unsigned int no;
    const unsigned char __far *r;
    if (!read_lineref(&no)) { out_str("?SN\n"); return 1; }
    r = find_line(no);
    if (!r) { out_str("?UL\n"); return 1; }
    if (gosub_sp >= MAXGOSUB) { out_str("?OM\n"); return 1; }
    gosubstk[gosub_sp].rec = cur_rec;
    gosubstk[gosub_sp].txt = txt;       /* just past the line reference */
    gosub_sp++;
    jump_rec = r; jump_txt = 0;
    return 2;
}

static int st_return(void) {            /* RETURN token already consumed */
    if (gosub_sp <= 0) { out_str("?RG\n"); return 1; }
    gosub_sp--;
    jump_rec = gosubstk[gosub_sp].rec;
    jump_txt = gosubstk[gosub_sp].txt;
    return 2;
}

static int st_for(void) {               /* FOR token already consumed */
    char a, b;
    float __far *vp;
    float init, limit, step = 1.0f; int i;
    skip_ws();
    read_name(&a, &b);
    vp = find_var(a, b);
    if (err) return 1;
    skip_ws();
    if (rd() == 0xF1 || rd() == '=') adv();
    else { out_str("?SN\n"); return 1; }
    init = expr(); if (err) return 1;
    skip_ws();
    if (rd() == 0xDA) adv();            /* TO */
    else { out_str("?SN\n"); return 1; }
    limit = expr(); if (err) return 1;
    skip_ws();
    if (rd() == 0xD5) { adv(); step = expr(); if (err) return 1; }  /* STEP */
    *vp = init;
    /* Re-entering FOR for the same variable cancels its old frame
       (and any frames nested inside it).  The body always runs at
       least once: the limit test lives in NEXT, as in the genuine
       interpreter family. */
    for (i = 0; i < for_sp; i++)
        if (forstk[i].vp == vp) { for_sp = i; break; }
    if (for_sp >= MAXFOR) { out_str("?OM\n"); return 1; }
    forstk[for_sp].vp = vp;
    forstk[for_sp].limit = limit;
    forstk[for_sp].step = step;
    forstk[for_sp].rec = cur_rec;
    forstk[for_sp].txt = txt;
    for_sp++;
    return 0;
}

static int st_next(void) {              /* NEXT token already consumed */
    int idx = -1, i;
    skip_ws();
    if (rd() >= 'A' && rd() <= 'Z') {
        char a, b;
        float __far *vp;
        read_name(&a, &b);
        vp = find_var(a, b);
        if (err) return 1;
        for (i = for_sp - 1; i >= 0; i--)
            if (forstk[i].vp == vp) { idx = i; break; }
    } else if (for_sp > 0) {
        idx = for_sp - 1;
    }
    if (idx < 0) { out_str("?NF\n"); return 1; }
    *forstk[idx].vp += forstk[idx].step;
    /* STEP 0 takes the step >= 0 branch, so the loop repeats until
       the body itself moves the variable past the limit (or control
       leaves by GOTO/IF): the genuine family's behaviour. */
    if ((forstk[idx].step >= 0 && *forstk[idx].vp > forstk[idx].limit) ||
        (forstk[idx].step < 0 && *forstk[idx].vp < forstk[idx].limit)) {
        for_sp = idx;                   /* finished: pop this frame and
                                           any frames nested inside it */
        return 0;
    }
    for_sp = idx + 1;
    jump_rec = forstk[idx].rec;
    jump_txt = forstk[idx].txt;
    return 2;
}

/* Find the ELSE belonging to the current IF. Token operands and quoted/raw
   tails are skipped so payload bytes cannot masquerade as control tokens. */
static unsigned char __far *find_if_else(unsigned char __far *from) {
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
        if (c == 0x0E || c == 0x0C || c == 0x1C) { i += 3; continue; }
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

static int st_if(void) {                /* IF token already consumed */
    int c = cond();
    unsigned int no;
    unsigned char __far *els;
    if (err) return 1;
    skip_ws();
    if (rd() == 0xD6) adv();            /* THEN */
    else { out_str("?SN\n"); return 1; }
    skip_ws();
    if (!c) {
        els = find_if_else(txt);
        if (!els) { txt = (unsigned char __far *)(cur_rec + ((unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8)) - 1); return 2; }
        txt = els;
        skip_ws();
        if (rd() == 0x0E) {
            if (!read_lineref(&no)) { out_str("?SN\n"); return 1; }
            if (do_goto(no)) return 1;
            return 2;
        }
        return 0;
    }
    if (rd() == 0x0E) {                 /* THEN <line> */
        if (!read_lineref(&no)) { out_str("?SN\n"); return 1; }
        if (do_goto(no)) return 1;
        return 2;
    }
    return 0;                           /* THEN <statements>: fall in */
}

/* Execute statements of one line body; returns 0 = next line, 1 = halt. */
static int exec_line(void) {
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0) return 0;
        if (c == ':') { adv(); continue; }
        if (c == 0xFF) {                                        /* REM, or a */
            if (txt[1] >= 0x80 && txt[1] <= 0xCF) {             /* function-led */
                out_str("?SN\n"); return 1;                     /* statement: v1 */
            }                                                   /* scope ends */
            while (rd()) adv();
            return 0;                                            /* REM */
        }
        if (c == 0x91) { while (rd()) adv(); return 0; }        /* DATA: inert */
        if (c == 0xC0) { adv(); st_print(); if (err) return 1; continue; }  /* PRINT */
        if (c == 0xBB) { adv(); if (st_open()) return 1; continue; } /* OPEN */
        if (c == 0x86) { adv(); if (st_close()) return 1; continue; } /* CLOSE */
        if (c == 0x8F) { int r; adv(); r = st_cls(); if (r) return 1; continue; } /* CLS */
        if (c == 0xAF) { adv(); st_let(); if (err) return 1; continue; }    /* LET */
        if (c == 0x9A) { return 1; }                                       /* END */
        if (c == 0xA3) { int r; adv(); r = st_goto(); if (r == 1) return 1; return 0; }  /* GOTO */
        if (c == 0xA4) { int r; adv(); r = st_gosub(); if (r == 1) return 1; return 0; }  /* GOSUB */
        if (c == 0xC6) { int r; adv(); r = st_return(); if (r == 1) return 1; return 0; }  /* RETURN */
        if (c == 0x9E) { int r; adv(); r = st_for(); if (r) return 1; continue; }        /* FOR */
        if (c == 0xB7) { int r; adv(); r = st_next(); if (r == 1) return 1; if (r == 2) return 0; continue; }  /* NEXT */
        if (c == 0xA8) { int r; adv(); r = st_if(); if (r == 1) return 1; if (r == 2) return 0; continue; }      /* IF */
        if (c == 0x99) { txt = (unsigned char __far *)(cur_rec + ((unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8)) - 1); return 0; }
        if (c >= 'A' && c <= 'Z') { st_let(); if (err) return 1; continue; } /* bare assign */
        out_str("?SN\n"); return 1;   /* unsupported statement in v1 */
    }
}

/* Execute the record chain starting at the far record pointer p.
   Shared by core_run (the stored program) and the REPL's direct
   mode (a scratch record holding one typed line). */
static void run_records(const unsigned char __far *p) {
    err = 0; col = 0; for_sp = 0; gosub_sp = 0; pend_txt = 0;
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if (link == 0) return;
        if ((link & 0xFF) == 0x1A && no == 0) return;  /* file-form EOF */
        cur_rec = p;
        txt = (unsigned char __far *)(p + 4);
        if (pend_txt) { txt = pend_txt; pend_txt = 0; }
        jump_rec = 0; jump_txt = 0;
        if (exec_line()) return;
        if (jump_rec) { p = jump_rec; pend_txt = jump_txt; }
        else p += link;   /* the link field is the record length: use
                             it, never scan for 00 (a line-ref high
                             byte is 00) */
    }
}

int core_run(void)
{
    run_records(basic_prog_base());
    return err;
}

/* LIST: detokenize the resident program through the same output path.
   Decoding is faithful: stored whitespace is printed as stored and no
   spacing is synthesized, so LIST output matches the reference
   detokenizer byte for byte. */
/* ---- interactive REPL (direct mode) ----
   The Ok prompt loop of the no-program cold path.  Typed lines are
   tokenized by an in-ROM mirror of tools/tokenize.py (integer
   literals only: a float-form literal, or an integer above 32767 --
   both promoted to an MBF float by the reference tokenizer -- is
   rejected with ?SN, matching the evaluator's integer-only scope).
   Keyword lookup reuses the packed LIST tables in kwtab.c, searched
   in reverse; duplicate names resolve to the lowest token, as in
   tools/tokens.py, except LOAD/SAVE, whose canonical assignments
   are the later duplicates.  A numbered line is stored in the
   program area in line order (a bare number deletes it); an
   unnumbered line runs through run_records on a scratch record, so
   direct mode shares the stored program's variables and can GOTO
   into it.  Errors return to the prompt: the ?XX forms print
   themselves inside the handlers, and an err-flag exit (a silent
   expression error, division by zero included) is reported as
   ?SN here -- the two never overlap. */

#define LINE_MAX 128
static char linebuf[LINE_MAX + 1];
static unsigned char tokbuf[2 * LINE_MAX + 16];
static unsigned char drec[2 * LINE_MAX + 24];   /* direct-mode record */

static void repl_line(void) {
    const char *s = linebuf;
    unsigned int no = 0;
    int has_no = 0, blen, k;
    while (*s == ' ') s++;
    if (*s >= '0' && *s <= '9') {
        unsigned long v = 0;
        while (*s >= '0' && *s <= '9') {
            v = v * 10 + (unsigned long)(*s - '0'); s++;
        }
        if (v > 65535UL) { out_str("?SN\n"); return; }
        no = (unsigned int)v; has_no = 1;
        if (*s == ' ') s++;   /* the reference tokenizer splits at the
                                 first space after the number; any
                                 further spaces belong to the body */
    }
    if (has_no) {
        const char *t = s;
        while (*t == ' ' || *t == '\t') t++;
        if (*t == 0) { basic_prog_store(no, tokbuf, 0); return; }  /* bare
                                                                number */
    }
    blen = basic_tokenize(s, tokbuf, (int)sizeof(tokbuf));
    if (blen < 0) { out_str("?SN\n"); return; }
    if (has_no) { basic_prog_store(no, tokbuf, blen); return; }
    k = 0;
    while (tokbuf[k] >= 0x01 && tokbuf[k] <= 0x0A) k++;   /* stored spaces */
    if (tokbuf[k] == 0) return;                           /* empty line */
    if (tokbuf[k] == 0xE3) { core_list(); return; }
    if (tokbuf[k] == 0xB1) { basic_load(tokbuf + k); return; }  /* LOAD */       /* LIST */
    if (tokbuf[k] == 0xC8) {                              /* RUN */
        if (core_run()) out_str("?SN\n");
        return;
    }
    drec[0] = (unsigned char)((blen + 4) & 0xFF);
    drec[1] = (unsigned char)((blen + 4) >> 8);
    drec[2] = 0; drec[3] = 0;
    for (k = 0; k < blen; k++) drec[4 + k] = tokbuf[k];
    drec[4 + blen] = 0; drec[5 + blen] = 0;   /* end-of-program link */
    run_records((const unsigned char __far *)basic_near_far(drec));
    if (err) out_str("?SN\n");
}

/* The Ok prompt loop; never returns.  The program area starts
   empty: the caller reached the prompt because no resident
   program was found there. */
void core_repl(void) {
    unsigned char __far *b = (unsigned char __far *)basic_prog_base();
    b[0] = 0; b[1] = 0;
    for (;;) {
        int n = 0;
        out_str("Ok\n");
        for (;;) {
            int c = mdl_getkey();
            if (c == 0x0D) { mdl_putc('\n'); break; }
            if (c == 0x08 || c == 0x7F) {
                if (n > 0) {
                    n--;
                    mdl_putc(0x08); mdl_putc(' '); mdl_putc(0x08);
                }
                continue;
            }
            if ((c >= 0x20 && c < 0x7F) || c == 0x09) {
                if (n < LINE_MAX) { linebuf[n++] = (char)c; mdl_putc(c); }
                continue;
            }
            /* other control keys are ignored */
        }
        linebuf[n] = 0;
        repl_line();
    }
}

void core_boot(void) {
    const unsigned char __far *p = basic_prog_base();
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    if (link == 0) return;             /* no resident program */
    core_list();
    core_run();
}
