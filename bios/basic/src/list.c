/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Tokenized program listing and numeric literal formatting. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"

extern const unsigned char kwtab[];
extern const unsigned char functab[];

static void list_str(const char *s) { while (*s) basic_putc(*s++); }

extern unsigned int mdl_numeric_format_ext(
    const mbf32_t __far *, const unsigned char __far *, int, unsigned char __far *);

static unsigned int list_record(const unsigned char __far *p, unsigned int only_line) {
    unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
    unsigned int no;
    if (link == 0) return 0;
    no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
    if ((link & 0xFF) == 0x1A && no == 0) return 0;
    if (!only_line || no == only_line) {
        struct BasicListRequest req;
        unsigned int i;
        int rc;
        out_unum(no);
        if (p[4] != 0x01) basic_putc(' ');
        req.p = p + 4;
        req.total = link - 4;
        req.pos = 0;
        req.out = (unsigned char __far *)basic_near_far(basic_linebuf);
        req.cap = 256;
        req.kwtab = (const unsigned char __far *)basic_near_far((void *)kwtab);
        req.functab = (const unsigned char __far *)basic_near_far((void *)functab);
        for (;;) {
            rc = basic_kanji_ext_call(8, &req);
            for (i = 0; i < req.len; i++) basic_putc(basic_linebuf[i]);
            if (rc != 2) break;
            {
                int is_dbl = (req.p[req.pos] == 0x1F);
                unsigned int nlen = mdl_numeric_format_ext(
                    0, req.p + req.pos + 1, is_dbl,
                    (unsigned char __far *)basic_near_far(basic_linebuf));
                for (i = 0; i < nlen; i++) basic_putc(basic_linebuf[i]);
                req.pos += is_dbl ? 9 : 5;
            }
        }
    }
    return link;
}

void core_list(void) {
    const unsigned char __far *p = basic_prog_base();
    unsigned int link;
    while ((link = list_record(p, 0)) != 0) p += link;
}

void core_list_one(unsigned int target) {
    const unsigned char __far *p = basic_prog_base();
    unsigned int link;
    while ((link = list_record(p, target)) != 0) p += link;
}

void core_list_paged(void) {
    const unsigned char __far *pages[32];
    int page_idx = 0;
    const unsigned char __far *p = basic_prog_base();
    pages[0] = p;
    for (;;) {
        int shown = 0;
        p = pages[page_idx];
        for (;;) {
            unsigned int link = list_record(p, 0);
            if (!link) return;
            p += link;
            if (++shown >= 20) {
                unsigned int nlink = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
                unsigned int nno = nlink ? ((unsigned int)p[2] | ((unsigned int)p[3] << 8)) : 0;
                int key;
                if (nlink == 0 || ((nlink & 0xFF) == 0x1A && nno == 0)) return;
                mdl_set_text_color(5);
                list_str("-- [<-] [->] [Q] --");
                mdl_set_text_color(7);
                key = mdl_getkey();
                if (key == 0x1B || key == 'q' || key == 'Q' || key == 0x03) {
                    basic_putc('\n');
                    return;
                }
                if (key == 0x1D) { if (page_idx > 0) page_idx--; }
                else {
                    if (page_idx < 31) page_idx++;
                    pages[page_idx] = p;
                }
                mdl_cls();
                break;
            }
        }
    }
}
