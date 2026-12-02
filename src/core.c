/* Minimal N88-BASIC(86) interpreter core -- Phase 2 milestone.
   Statements: PRINT, LIST (via core_list), LET/assignment, END, REM.
   Expressions: integer + - * / with parentheses, variables.
   Everything else halts with an error marker (honest v1 scope).
   No hardware access here: output goes through the MDL only. */
#include "mdl.h"

extern const unsigned char kwtab[];   /* packed token->name table */
unsigned int g_prog_seg;              /* set by the cold start / trampoline */

#define MAXVAR 32
static struct { char n0, n1; int v; } vars[MAXVAR];
static unsigned char __far *txt;      /* current position in token stream */
static int err;

static unsigned char rd(void) { return *txt; }
static unsigned char adv(void) { return *txt++; }

static void out_str(const char *s) { while (*s) mdl_putc(*s++); }
static void out_num(int v) {
    char buf[8]; int i = 0; unsigned int u;
    if (v < 0) { mdl_putc('-'); u = (unsigned int)(-v); } else u = (unsigned int)v;
    if (u == 0) { mdl_putc('0'); return; }
    while (u) { buf[i++] = (char)('0' + (u % 10)); u /= 10; }
    while (i) mdl_putc(buf[--i]);
}

static int __far *find_var(char a, char b) {
    int i;
    for (i = 0; i < MAXVAR; i++) {
        if (vars[i].n0 == a && vars[i].n1 == b) return &vars[i].v;
        if (vars[i].n0 == 0) { vars[i].n0 = a; vars[i].n1 = b; vars[i].v = 0; return &vars[i].v; }
    }
    err = 1; return &vars[0].v;
}

/* expression evaluator: tokens F3..F6 are + - * /, digits/variables ASCII */
static int expr(void);
static int factor(void) {
    unsigned char c = rd();
    if (c == '(') { int v; adv(); v = expr(); if (rd() == ')') adv(); return v; }
    if (c == 0xF4) { adv(); return -factor(); }          /* unary - */
    if (c >= '0' && c <= '9') {
        int v = 0; while (rd() >= '0' && rd() <= '9') v = v * 10 + (adv() - '0');
        return v;
    }
    if (c >= 'A' && c <= 'Z') {
        char a = adv(), b = 0;
        if ((rd() >= 'A' && rd() <= 'Z') || (rd() >= '0' && rd() <= '9')) b = adv();
        return *find_var(a, b);
    }
    err = 1; return 0;
}
static int term(void) {
    int v = factor();
    for (;;) {
        unsigned char c = rd();
        if (c == 0xF5) { adv(); v = v * factor(); }
        else if (c == 0xF6) { int d; adv(); d = factor(); if (d == 0) { err = 2; return 0; } v = v / d; }
        else return v;
    }
}
static int expr(void) {
    int v = term();
    for (;;) {
        unsigned char c = rd();
        if (c == 0xF3) { adv(); v = v + term(); }
        else if (c == 0xF4) { adv(); v = v - term(); }
        else return v;
    }
}

static void skip_sp(void) { while (rd() == ' ') adv(); }

/* PRINT: items separated by ';' (no space) or ',' (zone 14). */
static int col;
static void st_print(void) {
    int tail_sep = 0;
    skip_sp();
    if (rd() == 0 || rd() == ':') { mdl_putc('\n'); return; }
    for (;;) {
        skip_sp();
        if (rd() == '"') {
            adv();
            while (rd() && rd() != '"') { mdl_putc(adv()); col++; }
            if (rd() == '"') adv();
            tail_sep = 0;
        } else {
            int v = expr(); if (err) return;
            { int u = v < 0 ? -v : v; if (v < 0) col++; if (u == 0) col++;
              while (u) { col++; u /= 10; } out_num(v); }
            tail_sep = 0;
        }
        skip_sp();
        if (rd() == ';') { adv(); tail_sep = 1; skip_sp(); if (rd() == 0 || rd() == ':') break; continue; }
        if (rd() == ',') {
            adv(); tail_sep = 1;
            do { mdl_putc(' '); } while ((++col) % 14);
            skip_sp(); if (rd() == 0 || rd() == ':') break; continue;
        }
        break;
    }
    if (!tail_sep) { mdl_putc('\n'); col = 0; }
}

static void st_let(void) {   /* LET token already consumed, or bare assignment */
    char a, b = 0; int __far *vp;
    skip_sp();
    a = adv();
    if ((rd() >= 'A' && rd() <= 'Z') || (rd() >= '0' && rd() <= '9')) b = adv();
    vp = find_var(a, b);
    skip_sp();
    if (rd() == 0xF1) adv();                     /* '=' token */
    else if (rd() == '=') adv();
    *vp = expr();
}

static const unsigned char __far *prog_base(void) {
    return (const unsigned char __far *)(((unsigned long)g_prog_seg) << 16);
}

/* Execute statements of one line body; returns 0 = next line, 1 = halt. */
static int exec_line(void) {
    for (;;) {
        unsigned char c;
        skip_sp();
        c = rd();
        if (c == 0) return 0;
        if (c == ':') { adv(); continue; }
        if (c == 0xFF) { while (rd()) adv(); return 0; }        /* REM */
        if (c == 0xAD) { adv(); st_print(); if (err) return 1; continue; }  /* PRINT */
        if (c == 0xAF) { adv(); st_let(); if (err) return 1; continue; }    /* LET */
        if (c == 0x9A) { return 1; }                                       /* END */
        if (c >= 'A' && c <= 'Z') { st_let(); if (err) return 1; continue; } /* bare assign */
        out_str("?SN\n"); return 1;   /* unsupported statement in v1 */
    }
}

void core_run(void) {
    const unsigned char __far *p = prog_base();
    err = 0; col = 0;
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        if (link == 0) return;
        txt = (unsigned char __far *)(p + 4);
        if (exec_line()) return;
        p += link;   /* the link field is the record length: use it,
                        never scan for 00 (a line-ref high byte is 00) */
    }
}

/* LIST: detokenize the resident program through the same output path. */
static const char *kw_name(unsigned char tok, int *len) {
    const unsigned char *k = kwtab;
    while (*k) {
        unsigned char t = *k++; unsigned char n = *k++;
        if (t == tok) { *len = n; return (const char *)k; }
        k += n;
    }
    return 0;
}
enum { C_START, C_KW, C_ID, C_NUM, C_STR, C_OP, C_SEP, C_COLON };
static void list_body(const unsigned char __far *p) {
    int prev = C_START, raw = 0;
    for (;;) {
        unsigned char c = *p++;
        if (c == 0) { mdl_putc('\n'); return; }
        if (raw) { mdl_putc(c); continue; }
        if (c == 0x0E) {   /* line-number reference: 0Eh + LE16 */
            unsigned int no = (unsigned int)p[0] | ((unsigned int)p[1] << 8); p += 2;
            if (prev == C_KW) mdl_putc(' ');
            out_num((int)no); prev = C_NUM; continue;
        }
        if (c == '"') {
            if (prev == C_KW || prev == C_ID || prev == C_NUM || prev == C_STR) mdl_putc(' ');
            mdl_putc('"');
            while (*p && *p != '"') mdl_putc(*p++);
            if (*p == '"') { mdl_putc('"'); p++; }
            prev = C_STR; continue;
        }
        if (c >= 0x80) {
            int nlen = 0; const char *nm = kw_name(c, &nlen);
            int cur = (c >= 0xF0) ? C_OP : C_KW;
            if (((prev == C_KW || prev == C_ID || prev == C_NUM || prev == C_STR) && cur == C_KW) || (prev == C_COLON && cur == C_KW)) mdl_putc(' ');
            if (nm) { int i; for (i = 0; i < nlen; i++) mdl_putc(nm[i]); }
            else { mdl_putc('<'); mdl_putc('?'); mdl_putc('>'); }
            prev = cur;
            if (c == 0xFF || c == 0x91) raw = 1;      /* REM / DATA */
            continue;
        }
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) {
            if (prev == C_KW || prev == C_ID || prev == C_NUM) mdl_putc(' ');
            mdl_putc(c); prev = C_ID; continue;
        }
        if (c >= '0' && c <= '9') {
            if (prev == C_KW) mdl_putc(' ');
            mdl_putc(c); prev = C_NUM; continue;
        }
        mdl_putc(c); prev = (c == ':') ? C_COLON : (c == ';' || c == ',') ? C_SEP : C_OP;
    }
}
void core_list(void) {
    const unsigned char __far *p = prog_base();
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no;
        if (link == 0) return;
        no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        out_num((int)no); mdl_putc(' ');
        list_body(p + 4);
        p += link;
    }
}

void core_boot(void) {
    const unsigned char __far *p = prog_base();
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    if (link == 0) return;             /* no resident program */
    core_list();
    core_run();
}
