/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Text-line tokenization for interactive BASIC input. */
#include "tokenizer.h"

/* Keep these BIOS-bank-6 far ROM addresses in sync with gfx_ext.ld. */
#define kwtab ((const unsigned char __far *)0xf0001a00UL)
#define functab ((const unsigned char __far *)0xf0001d00UL)

static int upcase(int c) { return (c >= 'a' && c <= 'z') ? c - 'a' + 'A' : c; }


/* Longest keyword/function name in a packed [tok][len][name] table
   matching s case-insensitively under the reference boundary rule
   (the following char must not be alnum, '$' or '.'; a name ending
   in '$' needs no boundary).  Returns the token/value, or -1. */
static int tab_lookup(const unsigned char __far *tab, const char *s, int *len_out) {
    int best = -1, bestlen = 0;
    const unsigned char __far *k = tab;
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
int basic_tokenize(const char *s, unsigned char *out, int cap) {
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
