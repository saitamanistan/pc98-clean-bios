/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Text-line tokenization for interactive BASIC input.
 *
 * The tokenizer is cold-path code (bank 7) so the resident bank keeps
 * room for the INT C4h callback dispatcher.  The resident entry at
 * F800:402Ch passes a BasicTokenizeReq in the resident data segment:
 * the source/output buffers and the keyword tables are near pointers
 * in that segment, and the result is returned in req->result. */
#include "basic_internal.h"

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
                if (k[2 + n - 1] == '$' || (n == 2 && k[2] == 'F' && k[3] == 'N') ||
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


/* Tokenize one line body (no line number) into out, 00-terminated;
   returns the byte count including the terminator, or -1 on a
   literal this milestone cannot represent.  Mirrors tokenize_line()
   in tools/tokenize.py. */
int basic_cold_tokenize(struct BasicTokenizeReq *req) {
    /* Dynamically registered DISK-BASIC tables (Issue #284): while
       the disk_ext module (M26D) is loaded at 1400:0000, its header
       words at +0Ch/+0Eh point at its packed keyword/function
       tables; consult them after the ROM tables. */
    const unsigned char __far *disk_kwtab = 0;
    const unsigned char __far *disk_functab = 0;
    if (*(volatile uint32_t __far *)0x14000000UL == 0x4436324DUL) {
        volatile uint16_t __far *hdr = (volatile uint16_t __far *)0x1400000CUL;
        disk_kwtab = (const unsigned char __far *)(0x14000000UL + hdr[0]);
        disk_functab = (const unsigned char __far *)(0x14000000UL + hdr[1]);
    }
    const char *s = req->source;
    unsigned char *out = req->out;
    int cap = req->capacity;
    int n = 0, i = 0, lineref = 0;
#define TOKPUT(b) do { if (n >= cap - 1) { req->result = -1; return -1; } \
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
            ch == '=' || ch == '<' || ch == '>' || ch == '\\') {
            TOKPUT(ch == '+' ? 0xF3 : ch == '-' ? 0xF4 : ch == '*' ? 0xF5 :
                   ch == '/' ? 0xF6 : ch == '^' ? 0xF7 : ch == '=' ? 0xF1 :
                   ch == '<' ? 0xF2 : ch == '>' ? 0xF0 : 0xFE);
            i++; lineref = 0; continue;
        }
        if (ch == '&' && (upcase(s[i + 1]) == 'H' || upcase(s[i + 1]) == 'O' ||
                         (s[i + 1] >= '0' && s[i + 1] <= '7'))) {
            unsigned int v = 0;
            unsigned char prefix = upcase(s[++i]);
            unsigned int base = prefix == 'H' ? 16 : 8;
            if (prefix == 'H' || prefix == 'O') i++;
            for (;;) {
                unsigned char c = upcase(s[i]);
                unsigned int digit;
                if (c >= '0' && c <= '9') digit = c - '0';
                else if (c >= 'A' && c <= 'F') digit = c - 'A' + 10;
                else break;
                if (digit >= base) break;
                v = v * base + digit;
                i++;
            }
            TOKPUT(base == 16 ? 0x0C : 0x0B);
            TOKPUT(v & 0xFF); TOKPUT(v >> 8);
            lineref = 0;
            continue;
        }
        if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || ch == '?') {
            int len = 0, tok;
            if (ch == '?') { TOKPUT(0xC0); i++; lineref = 0; continue; }
            if (upcase(s[i]) == 'U' && upcase(s[i + 1]) == 'S' &&
                upcase(s[i + 2]) == 'R' && s[i + 3] >= '0' && s[i + 3] <= '9' &&
                !((s[i + 4] >= 'A' && s[i + 4] <= 'Z') ||
                  (s[i + 4] >= 'a' && s[i + 4] <= 'z') ||
                  (s[i + 4] >= '0' && s[i + 4] <= '9') || s[i + 4] == '.' ||
                  s[i + 4] == '$' || s[i + 4] == '%' || s[i + 4] == '!' || s[i + 4] == '#')) {
                TOKPUT(0xDD); TOKPUT(0x10 + s[i + 3] - '0');
                i += 4; lineref = 0; continue;
            }
            tok = tab_lookup(req->kwtab, s + i, &len);
            if (tok < 0 && disk_kwtab)
                tok = tab_lookup(disk_kwtab, s + i, &len);
            if (tok >= 0) {
                /* The keyword table has duplicate LOAD/SAVE entries;
                   resolve them to the canonical command tokens. */
                if (tok == 0x82) tok = 0xB1;
                else if (tok == 0x81) tok = 0xD3;
                TOKPUT(tok); i += len;
                if (tok == 0xFF || tok == 0x91) {   /* REM / DATA: raw tail */
                    while (s[i]) { TOKPUT((unsigned char)s[i]); i++; }
                    break;
                }
                lineref = (tok == 0xA3 || tok == 0xA4 || tok == 0xD6 ||
                           tok == 0x99 || tok == 0xC9 || tok == 0xC8 ||
                           tok == 0xCB);
                continue;
            }
            tok = tab_lookup(req->functab, s + i, &len);
            if (tok < 0 && disk_functab)
                tok = tab_lookup(disk_functab, s + i, &len);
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
            if (s[j] == 'e' || s[j] == 'E' || s[j] == 'd' || s[j] == 'D') {
                int k = j + 1;
                if (s[k] == '+' || s[k] == '-') k++;
                if (s[k] >= '0' && s[k] <= '9') isfloat = 1;
            }
            if (s[j] == '#' || s[j] == '!') isfloat = 1;
            if (isfloat || big) { req->result = -1; return -1; }   /* MBF float territory */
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
    req->result = n;
    return n;
#undef TOKPUT
}
