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
static void print_putc(int c) { if (print_com) mdl_com_putc(c); else mdl_putc(c); }
static void out_unum(unsigned int u);

static unsigned char rd(void) { return *txt; }
static unsigned char adv(void) { return *txt++; }

static void out_str(const char *s) { while (*s) mdl_putc(*s++); }
static void out_num(int v) {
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
static void out_unum(unsigned int u) {
    char buf[8]; int i = 0;
    if (u == 0) { print_putc('0'); return; }
    while (u) { buf[i++] = (char)('0' + (u % 10)); u /= 10; }
    while (i) print_putc(buf[--i]);
}
static void out_hex(unsigned int v) {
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

static const unsigned char __far *prog_base(void) {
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
    const unsigned char __far *p = prog_base();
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

void core_run(void) { run_records(prog_base()); }

/* LIST: detokenize the resident program through the same output path.
   Decoding is faithful: stored whitespace is printed as stored and no
   spacing is synthesized, so LIST output matches the reference
   detokenizer byte for byte. */
static const char *tab_name(const unsigned char *tab, unsigned char tok, int *len) {
    const unsigned char *k = tab;
    for (;;) {
        unsigned char t = *k++; unsigned char n = *k++;
        if (n == 0) return 0;          /* terminator entry */
        if (t == tok) { *len = n; return (const char *)k; }
        k += n;
    }
}
static void out_tab(const unsigned char *tab, unsigned char tok) {
    int nlen = 0; const char *nm = tab_name(tab, tok, &nlen);
    if (nm) { int i; for (i = 0; i < nlen; i++) mdl_putc(nm[i]); }
    else { mdl_putc('<'); mdl_putc('?'); mdl_putc('>'); }
}

/* MBF float printing with integer arithmetic only.
   value = N * 2^k with N the mantissa incl. the implicit bit; the exact
   decimal digits come from scaling N by 5^-k (k<0) or 2^k (k>=0).
   Printed with P significant digits (7 single / 15 double), rounding
   half up at the first dropped digit, %g-style notation. */
static unsigned char fdig[280];       /* decimal digits, LSD first */
static int d_from_uint(unsigned int v) {
    int len = 0;
    if (!v) { fdig[0] = 0; return 1; }
    while (v) { fdig[len++] = (unsigned char)(v % 10); v /= 10; }
    return len;
}
static int d_mul_add(int len, unsigned int mul, unsigned int add) {
    unsigned int carry = add;
    int i;
    for (i = 0; i < len; i++) {
        unsigned int cur = (unsigned int)fdig[i] * mul + carry;
        fdig[i] = (unsigned char)(cur % 10);
        carry = cur / 10;
    }
    while (carry) { fdig[len++] = (unsigned char)(carry % 10); carry /= 10; }
    return len;
}
static void list_float(const unsigned char __far *b, int dbl) {
    int P = dbl ? 15 : 7;
    int sign, k, len, pt, eff, exp10, i;
    if (dbl) {
        if (b[7] == 0) { mdl_putc('0'); return; }
        sign = (b[6] & 0x80) != 0;
        len = d_from_uint((b[6] & 0x7F) | 0x80);
        for (i = 5; i >= 0; i--) len = d_mul_add(len, 256, b[i]);
        k = b[7] - 184;
    } else {
        if (b[3] == 0) { mdl_putc('0'); return; }
        sign = (b[2] & 0x80) != 0;
        len = d_from_uint((b[2] & 0x7F) | 0x80);
        len = d_mul_add(len, 256, b[1]);
        len = d_mul_add(len, 256, b[0]);
        k = b[3] - 152;
    }
    if (k >= 0) {
        for (i = 0; i < k; i++) len = d_mul_add(len, 2, 0);
        pt = len;
    } else {
        for (i = 0; i < -k; i++) len = d_mul_add(len, 5, 0);
        pt = len + k;
    }
    /* round to P significant digits; the significant digits stay at
       the top of fdig (indices orig-1 down), eff counts them */
    {
        int orig = len;
        eff = orig > P ? P : orig;
        if (orig > P && fdig[orig - P - 1] >= 5) {
            int carry = 1;
            i = orig - P;
            while (carry && i < orig) {
                int cur = fdig[i] + carry;
                fdig[i] = (unsigned char)(cur % 10);
                carry = cur / 10;
                i++;
            }
            if (carry) {           /* 999..9 -> 1 followed by zeros */
                for (i = 0; i < orig; i++) fdig[i] = 0;
                fdig[orig - 1] = 1;
                pt++;
            }
        }
        while (eff > 1 && fdig[orig - eff] == 0) eff--;  /* trailing zeros */
        exp10 = pt - 1;
        if (sign) mdl_putc('-');
        if (exp10 >= -4 && exp10 < P) {
            if (pt >= eff) {
                for (i = 0; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
                for (i = 0; i < pt - eff; i++) mdl_putc('0');
            } else if (pt > 0) {
                for (i = 0; i < pt; i++) mdl_putc('0' + fdig[orig - 1 - i]);
                mdl_putc('.');
                for (i = pt; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            } else {
                out_str("0.");
                for (i = 0; i < -pt; i++) mdl_putc('0');
                for (i = 0; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            }
        } else {
            mdl_putc('0' + fdig[orig - 1]);
            if (eff > 1) {
                mdl_putc('.');
                for (i = 1; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            }
        }
        /* fall through to the exponent printing below */
        if (exp10 >= -4 && exp10 < P) return;
    }
    mdl_putc('e');
    mdl_putc(exp10 < 0 ? '-' : '+');
    if (exp10 < 0) exp10 = -exp10;
    if (exp10 < 10) mdl_putc('0');
    out_unum((unsigned int)exp10);
}

static void list_body(const unsigned char __far *p, unsigned int len) {
    unsigned int i = 0;
    int raw = 0;                   /* 1 = REM tail, 2 = DATA tail */
    while (i < len) {
        unsigned char c = p[i];
        if (raw) {
            if (i == len - 1) { mdl_putc('\n'); return; }
            if (raw == 2 && c == 0 && p[i + 1] == '\'') {
                /* apostrophe comment after DATA: 00h + stored ' */
                mdl_putc('\'');
                for (i++; i < len - 1; i++) mdl_putc(p[i]);
                mdl_putc('\n');
                return;
            }
            mdl_putc(c); i++; continue;
        }
        if (c == 0) {              /* terminator, or apostrophe + raw tail */
            if (i == len - 1) { mdl_putc('\n'); return; }
            mdl_putc('\'');
            for (i++; i < len - 1; i++) mdl_putc(p[i]);
            mdl_putc('\n');
            return;
        }
        if (c >= 0x01 && c <= 0x08) { int k; for (k = 0; k < c; k++) mdl_putc(' '); i++; continue; }
        if (c == 0x09) { mdl_putc('\t'); i++; continue; }
        if (c == 0x0A) { int k; for (k = 0; k < 10; k++) mdl_putc(' '); i++; continue; }
        if (c == 0x0C) { out_str("&H"); out_hex((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0E) { out_unum((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0F) { out_unum(p[i + 1]); i += 2; continue; }
        if (c >= 0x10 && c <= 0x1A) { out_unum(c - 0x10); i++; continue; }
        if (c == 0x1C) { out_num((int)(short)((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8))); i += 3; continue; }
        if (c == 0x1D) { list_float(p + i + 1, 0); i += 5; continue; }
        if (c == 0x1F) { list_float(p + i + 1, 1); i += 9; continue; }
        if (c == '"') {
            int span = 0;
            mdl_putc('"'); i++;
            while (i < len) {
                unsigned char s = p[i];
                if (s == 0 && !span) break;   /* 00h inside an ESC K
                                                   span is graphic content */
                if (s == '"' && !span) { mdl_putc('"'); i++; break; }
                mdl_putc(s);
                if (s == 0x1B && i + 1 < len && p[i + 1] == 'K') span = 1;
                else if (s == 0x1B && i + 1 < len && p[i + 1] == 'H') span = 0;
                i++;
            }
            continue;
        }
        if (c == 0xFF) {
            unsigned char nx = (i + 1 < len) ? p[i + 1] : 0;
            if (nx >= 0x80 && nx <= 0xCF) { out_tab(functab, nx - 0x80); i += 2; continue; }
            out_str("REM"); raw = 1; i++; continue;   /* REM tail */
        }
        if (c >= 0x80) {
            out_tab(kwtab, c);
            if (c == 0x91) raw = 2;              /* DATA tail */
            i++; continue;
        }
        if (c >= 'A' && c <= 'Z') {
            unsigned char cnt = p[i + 1];
            unsigned int j;
            mdl_putc(c);
            for (j = 0; j < cnt; j++) mdl_putc(p[i + 2 + j]);
            j = i + 2 + cnt;
            if (j < len && (p[j] == '$' || p[j] == '%' || p[j] == '!' || p[j] == '#')) { mdl_putc(p[j]); j++; }
            i = j;
            continue;
        }
        mdl_putc(c); i++;
    }
    mdl_putc('\n');
}
void core_list(void) {
    const unsigned char __far *p = prog_base();
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no;
        if (link == 0) return;
        no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if ((link & 0xFF) == 0x1A && no == 0) return;  /* DISK-BASIC file
                        form: a lone 1Ah byte replaces the 0000h link word */
        out_unum(no); mdl_putc(' ');
        list_body(p + 4, link - 4);
        p += link;
    }
}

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

static int upcase(int c) { return (c >= 'a' && c <= 'z') ? c - 'a' + 'A' : c; }

static unsigned char __far *near_far(void *p) {
    /* C data lives in segment 0060 (the cold start's DS); build the
       matching far pointer arithmetically, like prog_base does. */
    return (unsigned char __far *)(((unsigned long)0x0060 << 16) |
                                   (unsigned int)p);
}

/* Longest keyword/function name in a packed [tok][len][name] table
   matching s case-insensitively under the reference boundary rule
   (the following char must not be alnum, '$' or '.'; a name ending
   in '$' needs no boundary).  Returns the token/value, or -1. */
static int tab_lookup(const unsigned char *tab, const char *s, int *len_out) {
    int best = -1, bestlen = 0;
    const unsigned char *k = tab;
    while (k[1]) {
        int n = k[1], i, ok = 1;
        if (n > bestlen) {
            for (i = 0; i < n; i++)
                if (upcase((unsigned char)s[i]) != k[2 + i]) { ok = 0; break; }
            if (ok) {
                char after = s[n];
                if (k[2 + n - 1] == '$' ||
                    !((after >= 'A' && after <= 'Z') ||
                      (after >= 'a' && after <= 'z') ||
                      (after >= '0' && after <= '9') ||
                      after == '$' || after == '.')) {
                    best = k[0]; bestlen = n;
                }
            }
        }
        k += 2 + n;
    }
    if (best < 0) return -1;
    *len_out = bestlen;
    return best;
}

static int name_is(const char *s, const char *w) {
    while (*w) { if (upcase((unsigned char)*s++) != *w++) return 0; }
    return 1;
}

/* Tokenize one line body (no line number) into out, 00-terminated;
   returns the byte count including the terminator, or -1 on a
   literal this milestone cannot represent.  Mirrors tokenize_line()
   in tools/tokenize.py. */
static int tok_line(const char *s, unsigned char *out, int cap) {
    int n = 0, i = 0, lineref = 0;
#define TOKPUT(b) do { if (n >= cap - 1) return -1; \
                       out[n++] = (unsigned char)(b); } while (0)
    while (s[i]) {
        char ch = s[i];
        if (ch == ' ') {
            int k = 0;
            while (s[i] == ' ') { i++; k++; }
            while (k > 0) { int c = k > 8 ? 8 : k; TOKPUT(c); k -= c; }
            continue;
        }
        if (ch == '\t') { TOKPUT(0x09); i++; continue; }
        if (ch == '"') {
            int span = 0;   /* ESC K .. ESC H graphic span, as in PRINT */
            TOKPUT('"'); i++;
            while (s[i]) {
                unsigned char c = (unsigned char)s[i];
                if (!span && c == '"') { TOKPUT('"'); i++; break; }
                TOKPUT(c);
                if (c == 0x1B && s[i + 1] == 'K') span = 1;
                else if (c == 0x1B && s[i + 1] == 'H') span = 0;
                i++;
            }
            continue;
        }
        if (ch == '\'') {           /* apostrophe: 00 + raw tail */
            TOKPUT(0); i++;
            while (s[i]) { TOKPUT((unsigned char)s[i]); i++; }
            break;
        }
        if (ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^' ||
            ch == '=' || ch == '<' || ch == '>') {
            TOKPUT(ch == '+' ? 0xF3 : ch == '-' ? 0xF4 : ch == '*' ? 0xF5 :
                   ch == '/' ? 0xF6 : ch == '^' ? 0xF7 : ch == '=' ? 0xF1 :
                   ch == '<' ? 0xF2 : 0xF0);
            i++; lineref = 0; continue;
        }
        if (ch == '&' && (s[i + 1] == 'H' || s[i + 1] == 'h')) {
            unsigned int v = 0;
            i += 2;
            while ((s[i] >= '0' && s[i] <= '9') ||
                   (s[i] >= 'A' && s[i] <= 'F') ||
                   (s[i] >= 'a' && s[i] <= 'f')) {
                char c = s[i];
                v = (v << 4) | (unsigned int)(c <= '9' ? c - '0' :
                                              upcase(c) - 'A' + 10);
                i++;
            }
            TOKPUT(0x0C); TOKPUT(v & 0xFF); TOKPUT(v >> 8);
            continue;
        }
        if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || ch == '?') {
            int len = 0, tok;
            if (ch == '?') { TOKPUT(0xC0); i++; lineref = 0; continue; }
            tok = tab_lookup(kwtab, s + i, &len);
            if (tok >= 0) {
                if (len == 4 && name_is(s + i, "LOAD")) tok = 0xB1;
                if (len == 4 && name_is(s + i, "SAVE")) tok = 0xD3;
                TOKPUT(tok); i += len;
                if (tok == 0xFF || tok == 0x91) {   /* REM / DATA: raw tail */
                    while (s[i]) { TOKPUT((unsigned char)s[i]); i++; }
                    break;
                }
                lineref = (tok == 0xA3 || tok == 0xA4 || tok == 0xD6 ||
                           tok == 0x99 || tok == 0xC9 || tok == 0xC8);
                continue;
            }
            tok = tab_lookup(functab, s + i, &len);
            if (tok >= 0) {
                TOKPUT(0xFF); TOKPUT(0x80 + tok); i += len; lineref = 0;
                continue;
            }
            {   /* counted name: first char, count, rest, type suffix */
                int j = i;
                while ((s[j] >= 'A' && s[j] <= 'Z') ||
                       (s[j] >= 'a' && s[j] <= 'z') ||
                       (s[j] >= '0' && s[j] <= '9') || s[j] == '.') j++;
                TOKPUT(upcase((unsigned char)s[i]));
                TOKPUT(j - i - 1);
                { int m; for (m = i + 1; m < j; m++)
                      TOKPUT(upcase((unsigned char)s[m])); }
                i = j;
                if (s[i] == '$' || s[i] == '%' || s[i] == '!' || s[i] == '#') {
                    TOKPUT(s[i]); i++;
                }
                lineref = 0; continue;
            }
        }
        if (ch >= '0' && ch <= '9') {
            unsigned long v = 0;
            int j = i, isfloat = 0, big = 0;
            while (s[j] >= '0' && s[j] <= '9') {
                v = v * 10 + (unsigned long)(s[j] - '0');
                if (v > 32767UL) big = 1;
                j++;
            }
            if (s[j] == '.' && s[j + 1] >= '0' && s[j + 1] <= '9') isfloat = 1;
            if (s[j] == 'e' || s[j] == 'E') {
                int k = j + 1;
                if (s[k] == '+' || s[k] == '-') k++;
                if (s[k] >= '0' && s[k] <= '9') isfloat = 1;
            }
            if (s[j] == '#') isfloat = 1;
            if (isfloat || big) return -1;   /* MBF float territory */
            if (lineref) { TOKPUT(0x0E); TOKPUT(v & 0xFF); TOKPUT(v >> 8); }
            else if (v <= 10) TOKPUT(0x10 + v);
            else if (v <= 255) { TOKPUT(0x0F); TOKPUT(v); }
            else { TOKPUT(0x1C); TOKPUT(v & 0xFF); TOKPUT(v >> 8); }
            i = j; continue;
        }
        if (ch == ':') lineref = 0;
        TOKPUT((unsigned char)ch); i++;
    }
    TOKPUT(0);
    return n;
#undef TOKPUT
}

static unsigned int rec_link(const unsigned char __far *p) {
    return (unsigned int)p[0] | ((unsigned int)p[1] << 8);
}
static unsigned int rec_no(const unsigned char __far *p) {
    return (unsigned int)p[2] | ((unsigned int)p[3] << 8);
}

/* Byte capacity of the program area: the cold start publishes the
   usable span, net of its reserve, in the 0060:1580 cell. */
static unsigned int prog_cap(void) {
    unsigned int cap = *(unsigned int __far *)
        (((unsigned long)0x0060 << 16) | 0x1580);
    if (cap < 512 || cap > 0xE000) cap = 0x2000;
    return cap;
}

static unsigned int prog_used(void) {   /* bytes incl. the 0000h link word */
    const unsigned char __far *p = prog_base();
    unsigned int used = 2;
    while (rec_link(p)) { used += rec_link(p); p += rec_link(p); }
    return used;
}

static void far_copy(unsigned char __far *d, const unsigned char __far *s,
                     unsigned int n) {
    unsigned int i;
    for (i = 0; i < n; i++) d[i] = s[i];
}

/* Insert or replace line `no` with the tokenized body (blen bytes
   including the 00 terminator), keeping ascending line order;
   blen == 0 deletes the line. */
static void prog_store(unsigned int no, const unsigned char *body, int blen) {
    unsigned char __far *base = (unsigned char __far *)prog_base();
    unsigned char __far *p = base;
    unsigned int old = 0, used, tail, newlen;
    while (rec_link(p)) {
        if (rec_no(p) >= no) { if (rec_no(p) == no) old = rec_link(p); break; }
        p += rec_link(p);
    }
    used = prog_used();
    tail = used - (unsigned int)(p - base) - old;   /* bytes past the old
                                                       record, terminator
                                                       word included */
    if (blen == 0) {                                /* delete */
        if (old) far_copy(p, p + old, tail);
        return;
    }
    newlen = (unsigned int)blen + 4;
    if (used - old + newlen > prog_cap()) { out_str("?OM\n"); return; }
    if (newlen > old) {         /* open a gap: move the tail up, backwards */
        unsigned char __far *d = p + newlen;
        unsigned char __far *s = p + old;
        unsigned int i = tail;
        while (i) { i--; d[i] = s[i]; }
    } else if (newlen < old) {
        far_copy(p + newlen, p + old, tail);
    }
    p[0] = (unsigned char)(newlen & 0xFF); p[1] = (unsigned char)(newlen >> 8);
    p[2] = (unsigned char)(no & 0xFF);     p[3] = (unsigned char)(no >> 8);
    far_copy(p + 4, (const unsigned char __far *)near_far((void *)body),
             (unsigned int)blen);
}

/* ---- cassette LOAD / LOAD? (spec/basic/statements/cassette-load.md)
   ----
   Direct-mode statements, dispatched in repl_line like
   LIST and RUN.  The framed stream (leader, name block,
   tokenized image) is consumed through the MDL cassette
   primitives.  The image is staged in the free RAM segment
   at 4000h and replaces the stored program only once it
   has arrived complete, so a failed load installs nothing
   (the spec's staging contract). */

#define CMT_STAGE_SEG 0x4000

static unsigned char __far *cmt_stage(unsigned int off)
{
    return (unsigned char __far *)
        (((unsigned long)CMT_STAGE_SEG << 16) | off);
}

static void clear_vars(void)
{
    int i;
    for (i = 0; i < MAXVAR; i++) vars[i].n0 = 0;
}

/* Scan the stream to the next leader (10 x 0xD3). */
static int cmt_leader(void)
{
    int run = 0, b;
    while (run < 10) {
        b = mdl_cmt_getc();
        if (b < 0) return -1;
        run = (b == 0xD3) ? run + 1 : 0;
    }
    return 0;
}

/* Consume one file's payload without keeping it (the
   name-search skip).  0 = the image's end link was read. */
static int cmt_skip_image(void)
{
    for (;;) {
        int lo = mdl_cmt_getc();
        int hi;
        unsigned int link, i;
        if (lo < 0) return -1;
        hi = mdl_cmt_getc();
        if (hi < 0) return -1;
        link = (unsigned int)lo | ((unsigned int)hi << 8);
        if (link == 0) return 0;
        if (link < 5) return -1;
        for (i = 2; i < link; i++)
            if (mdl_cmt_getc() < 0) return -1;
    }
}

/* Receive one file's payload into the staging segment.
   0 = a complete image staged, *out_n its byte count.
   An image larger than cap is an error, not a
   truncation. */
static int cmt_recv_image(unsigned int cap, unsigned int *out_n)
{
    unsigned int n = 0;
    for (;;) {
        int lo = mdl_cmt_getc();
        int hi, b;
        unsigned int link, i;
        if (lo < 0) return -1;
        hi = mdl_cmt_getc();
        if (hi < 0) return -1;
        link = (unsigned int)lo | ((unsigned int)hi << 8);
        if (n + 2 > cap) return -1;
        *cmt_stage(n++) = (unsigned char)lo;
        *cmt_stage(n++) = (unsigned char)hi;
        if (link == 0) { *out_n = n; return 0; }
        if (link < 5) return -1;
        for (i = 2; i < link; i++) {
            b = mdl_cmt_getc();
            if (b < 0) return -1;
            if (n + 1 > cap) return -1;
            *cmt_stage(n++) = (unsigned char)b;
        }
    }
}

/* Receive one file's payload comparing it byte for byte
   against the stored program (length included).
   0 = identical; 1 = differs or not received whole. */
static int cmt_verify_image(void)
{
    const unsigned char __far *base = prog_base();
    unsigned int used = prog_used();
    unsigned int idx = 0;
    int bad = 0;
    for (;;) {
        int lo = mdl_cmt_getc();
        int hi, b;
        unsigned int link, i;
        if (lo < 0) return 1;
        hi = mdl_cmt_getc();
        if (hi < 0) return 1;
        link = (unsigned int)lo | ((unsigned int)hi << 8);
        if (idx >= used || base[idx] != (unsigned char)lo) bad = 1;
        idx++;
        if (idx >= used || base[idx] != (unsigned char)hi) bad = 1;
        idx++;
        if (link == 0) break;
        if (link < 5) return 1;
        for (i = 2; i < link; i++) {
            b = mdl_cmt_getc();
            if (b < 0) return 1;
            if (idx >= used || base[idx] != (unsigned char)b) bad = 1;
            idx++;
        }
    }
    if (idx != used) bad = 1;
    return bad;
}

/* The 6-byte name block against the requested name
   (00h-padded).  An empty request matches the first
   file.  A request longer than 6 never matches. */
static int cmt_name_match(const unsigned char block[6],
                          const char *name)
{
    int i, j;
    if (!name[0]) return 1;
    for (i = 0; i < 6; i++) {
        unsigned char want = (unsigned char)name[i];
        if (block[i] != want) return 0;
        if (!want) {
            for (j = i + 1; j < 6; j++)
                if (block[j]) return 0;
            return 1;
        }
    }
    return name[6] == 0;
}

/* LOAD / LOAD? in direct mode; t points at the 0xB1
   token.  Any failure prints ?IO and installs nothing;
   a verify mismatch prints Bad. */
static void st_load(const unsigned char *t)
{
    const unsigned char *p = t + 1;
    char name[40];
    int ni = 0, verify = 0, run_after = 0, rate, i;
    unsigned char block[6];

    if (*p == 0xC0) { verify = 1; p++; }       /* LOAD? */
    while (*p >= 0x01 && *p <= 0x0A) p++;
    if (*p != '"') { out_str("?SN\n"); return; }
    p++;
    while (*p && *p != '"') {
        if (ni < (int)sizeof(name) - 1) name[ni++] = (char)*p;
        p++;
    }
    if (*p != '"') { out_str("?SN\n"); return; }
    p++;
    name[ni] = 0;
    while (*p >= 0x01 && *p <= 0x0A) p++;
    if (*p == ',') {
        p++;
        while (*p >= 0x01 && *p <= 0x0A) p++;
        if (*p == 'R' && p[1] == 0) run_after = 1;
    }
    /* The device part: CAS1: (1200 bit/s), CAS2: (600). */
    if (!((name[0] == 'C' || name[0] == 'c') &&
          (name[1] == 'A' || name[1] == 'a') &&
          (name[2] == 'S' || name[2] == 's') &&
          (name[3] == '1' || name[3] == '2') && name[4] == ':')) {
        out_str("?SN\n");
        return;
    }
    rate = name[3] - '0';
    if (mdl_cmt_open(rate)) { out_str("?IO\n"); return; }
    for (;;) {
        if (cmt_leader()) break;
        for (i = 0; i < 6; i++) {
            int b = mdl_cmt_getc();
            if (b < 0) break;
            block[i] = (unsigned char)b;
        }
        if (i < 6) break;
        if (!cmt_name_match(block, name + 5)) {
            if (cmt_skip_image()) break;
            continue;
        }
        if (verify) {
            if (cmt_verify_image()) out_str("Bad\n");
            mdl_cmt_close();
            return;
        }
        {
            unsigned int n = 0;
            unsigned char __far *base;
            unsigned int j;
            if (cmt_recv_image(prog_cap(), &n)) break;
            base = (unsigned char __far *)prog_base();
            for (j = 0; j < n; j++) base[j] = *cmt_stage(j);
            mdl_cmt_close();
            clear_vars();
            if (run_after) {
                core_run();
                if (err) out_str("?SN\n");
            }
            return;
        }
    }
    mdl_cmt_close();
    out_str("?IO\n");
}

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
        if (*t == 0) { prog_store(no, tokbuf, 0); return; }  /* bare
                                                                number */
    }
    blen = tok_line(s, tokbuf, (int)sizeof(tokbuf));
    if (blen < 0) { out_str("?SN\n"); return; }
    if (has_no) { prog_store(no, tokbuf, blen); return; }
    k = 0;
    while (tokbuf[k] >= 0x01 && tokbuf[k] <= 0x0A) k++;   /* stored spaces */
    if (tokbuf[k] == 0) return;                           /* empty line */
    if (tokbuf[k] == 0xE3) { core_list(); return; }
    if (tokbuf[k] == 0xB1) { st_load(tokbuf + k); return; }  /* LOAD */       /* LIST */
    if (tokbuf[k] == 0xC8) {                              /* RUN */
        core_run();
        if (err) out_str("?SN\n");
        return;
    }
    drec[0] = (unsigned char)((blen + 4) & 0xFF);
    drec[1] = (unsigned char)((blen + 4) >> 8);
    drec[2] = 0; drec[3] = 0;
    for (k = 0; k < blen; k++) drec[4 + k] = tokbuf[k];
    drec[4 + blen] = 0; drec[5 + blen] = 0;   /* end-of-program link */
    run_records((const unsigned char __far *)near_far(drec));
    if (err) out_str("?SN\n");
}

/* The Ok prompt loop; never returns.  The program area starts
   empty: the caller reached the prompt because no resident
   program was found there. */
void core_repl(void) {
    unsigned char __far *b = (unsigned char __far *)prog_base();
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
    const unsigned char __far *p = prog_base();
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    if (link == 0) return;             /* no resident program */
    core_list();
    core_run();
}
