/* Minimal N88-BASIC(86) interpreter core -- Phase 2 milestone.
   Statements: PRINT, LIST (via core_list), LET/assignment, END, REM.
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
static void out_unum(unsigned int u) {
    char buf[8]; int i = 0;
    if (u == 0) { mdl_putc('0'); return; }
    while (u) { buf[i++] = (char)('0' + (u % 10)); u /= 10; }
    while (i) mdl_putc(buf[--i]);
}
static void out_hex(unsigned int v) {
    char buf[5]; int i = 0;
    if (v == 0) { mdl_putc('0'); return; }
    while (v) { unsigned int d = v & 0xF; buf[i++] = (char)(d < 10 ? '0' + d : 'A' + d - 10); v >>= 4; }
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

/* expression evaluator: operator tokens F3..F6 are + - * / */
static int expr(void);
static int factor(void) {
    unsigned char c;
    int v;
    skip_ws();
    c = rd();
    if (c == '(') { adv(); v = expr(); skip_ws(); if (rd() == ')') adv(); return v; }
    if (c == 0xF4) { adv(); return -factor(); }          /* unary - */
    if (c == 0x0F) { adv(); return adv(); }              /* byte constant */
    if (c >= 0x10 && c <= 0x1A) { adv(); return c - 0x10; }
    if (c == 0x1C) { unsigned int lo; adv(); lo = adv(); lo |= (unsigned int)adv() << 8; return (int)(short)lo; }
    if (c == 0x0C) { unsigned int lo; adv(); lo = adv(); lo |= (unsigned int)adv() << 8; return (int)lo; }
    if (c >= 'A' && c <= 'Z') { char a, b; read_name(&a, &b); return *find_var(a, b); }
    err = 1; return 0;
}
static int term(void) {
    int v = factor();
    for (;;) {
        unsigned char c;
        skip_ws();
        c = rd();
        if (c == 0xF5) { adv(); v = v * factor(); }
        else if (c == 0xF6) { int d; adv(); d = factor(); if (d == 0) { err = 2; return 0; } v = v / d; }
        else return v;
    }
}
static int expr(void) {
    int v = term();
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
static int col;
static void st_print(void) {
    int tail_sep = 0;
    skip_ws();
    if (rd() == 0 || rd() == ':') { mdl_putc('\n'); return; }
    for (;;) {
        skip_ws();
        if (rd() == '"') {
            int span = 0;   /* inside an ESC K .. ESC H graphic span */
            adv();
            while (rd() && (span || rd() != '"')) {
                unsigned char c = adv();
                mdl_putc(c); col++;
                if (c == 0x1B && rd() == 'K') span = 1;
                else if (c == 0x1B && rd() == 'H') span = 0;
            }
            if (rd() == '"') adv();
            tail_sep = 0;
        } else {
            int v = expr(); if (err) return;
            { int u = v < 0 ? -v : v; if (v < 0) col++; if (u == 0) col++;
              while (u) { col++; u /= 10; } out_num(v); }
            tail_sep = 0;
        }
        skip_ws();
        if (rd() == ';') { adv(); tail_sep = 1; skip_ws(); if (rd() == 0 || rd() == ':') break; continue; }
        if (rd() == ',') {
            adv(); tail_sep = 1;
            do { mdl_putc(' '); } while ((++col) % 14);
            skip_ws(); if (rd() == 0 || rd() == ':') break; continue;
        }
        break;
    }
    if (!tail_sep) { mdl_putc('\n'); col = 0; }
}

static void st_let(void) {   /* LET token already consumed, or bare assignment */
    char a, b; int __far *vp;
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
            while (rd()) adv(); return 0;                       /* REM */
        }
        if (c == 0x91) { while (rd()) adv(); return 0; }        /* DATA: inert */
        if (c == 0xC0) { adv(); st_print(); if (err) return 1; continue; }  /* PRINT */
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
        unsigned int no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if (link == 0) return;
        if ((link & 0xFF) == 0x1A && no == 0) return;  /* file-form EOF */
        txt = (unsigned char __far *)(p + 4);
        if (exec_line()) return;
        p += link;   /* the link field is the record length: use it,
                        never scan for 00 (a line-ref high byte is 00) */
    }
}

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

void core_boot(void) {
    const unsigned char __far *p = prog_base();
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    if (link == 0) return;             /* no resident program */
    core_list();
    core_run();
}
