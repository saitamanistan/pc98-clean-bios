/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Program-area storage and cassette LOAD/LOAD? implementation. */
#include "mdl.h"
#include "mdl.h"
#include "basic_internal.h"

static uint16_t basic_data_segment(void);
#ifdef __WATCOMC__
#pragma aux basic_data_segment = "mov ax, ds" value [ax] modify exact [ax];
#else
static uint16_t basic_data_segment(void) {
    uint16_t segment;
    __asm__ volatile ("mov %%ds,%0" : "=r" (segment));
    return segment;
}
#endif

unsigned char __far *basic_near_far(void *p) {
    return (unsigned char __far *)(((unsigned long)basic_data_segment() << 16) |
                                   (unsigned int)p);
}



static unsigned int rec_link(const unsigned char __far *p) {
    return (unsigned int)p[0] | ((unsigned int)p[1] << 8);
}
static unsigned int rec_no(const unsigned char __far *p) {
    return (unsigned int)p[2] | ((unsigned int)p[3] << 8);
}

/* Byte capacity of the program area: the cold start publishes the
   usable span, net of its reserve, in the 0060:1580 cell. */
unsigned int basic_prog_cap(void) {
    unsigned int cap = *(unsigned int __far *)
        (((unsigned long)0x0060 << 16) | 0x1580);
    if (cap < 512) cap = 0xF7F0;
    return cap;
}

uint16_t basic_ram_end_seg(void) {
    uint16_t end = *(uint16_t __far *)
        (((unsigned long)0x0060 << 16) | 0x1402);
    if (!end) {
        uint8_t sw = *(volatile uint8_t __far *)0x00000501UL;
        uint8_t k = (uint8_t)(sw & 7u);
        end = k ? (uint16_t)(0x2000u * (1u + k)) : 0x9000u;
    }
    if (end > 0x9000u) end = 0x9000u;
    return end;
}

unsigned int basic_prog_used(void) {   /* bytes incl. the 0000h link word */
    const unsigned char __far *p = basic_prog_base();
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
void basic_prog_store(unsigned int no, const unsigned char *body, int blen) {
    unsigned char __far *base = (unsigned char __far *)basic_prog_base();
    unsigned char __far *p = base;
    unsigned int old = 0, used, tail, newlen;
    while (rec_link(p)) {
        if (rec_no(p) >= no) { if (rec_no(p) == no) old = rec_link(p); break; }
        p += rec_link(p);
    }
    used = basic_prog_used();
    tail = used - (unsigned int)(p - base) - old;   /* bytes past the old
                                                       record, terminator
                                                       word included */
    if (blen == 0) {                                /* delete */
        if (old) far_copy(p, p + old, tail);
        return;
    }
    newlen = (unsigned int)blen + 4;
    if (used - old + newlen > basic_prog_cap()) { out_str("?OM\n"); return; }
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
    far_copy(p + 4, (const unsigned char __far *)basic_near_far((void *)body),
             (unsigned int)blen);
}

/* ---- cassette LOAD / LOAD? (spec/basic/cassette-load.md)
   ----
   Direct-mode statements, dispatched in repl_line like
   LIST and RUN.  The framed stream (leader, name block,
   tokenized image) is consumed through the MDL cassette
   primitives.  The image is staged in the free RAM segment
   at 4000h and replaces the stored program only once it
   has arrived complete, so a failed load installs nothing
   (the spec's staging contract). */

static unsigned char __far *cmt_stage(unsigned int off)
{
    uint16_t end = basic_ram_end_seg();
    uint16_t seg = (end > 0x2000u) ? (uint16_t)(end - 0x1000u) : 0x4000u;
    return (unsigned char __far *)
        (((unsigned long)seg << 16) | off);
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
    const unsigned char __far *base = basic_prog_base();
    unsigned int used = basic_prog_used();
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
extern int mdl_com_load_ext(int op, char *buf);
#define com_call mdl_com_load_ext

static __attribute__((noinline)) const unsigned char *skip_sp(const unsigned char *p)
{
    while (*p >= 0x01 && *p <= 0x0A) p++;
    return p;
}

#ifdef __WATCOMC__
#define disk_resident_call basic_disk_c6
#endif

/* Protected BASIC record files use the resident disk byte service.  This
   path is limited to the file form observed on the local test disk. */
static int disk_load_protected_program(const char *name)
{
#ifdef __WATCOMC__
    volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
    volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
    unsigned char __far *dst = (unsigned char __far *)basic_prog_base();
    unsigned int fcb = words[0x050A / 2], cap = basic_prog_cap();
    unsigned int i, pos = 0, n = 0, k = 0;
    unsigned char drive = 1;
    int protected_file;
    uint16_t result;
    if (!fcb || fcb > 0xFFD0u) return 0;
    wa[0x152A] = 0;
    if (name[0] >= '1' && name[0] <= '9' && name[1] == ':') {
        drive = (unsigned char)(name[0] - '0');
        n = 2;
    }
    wa[0x152B] = drive;
    for (i = 0; i < 9; i++) wa[0x152C + i] = ' ';
    /* Convert a 6+3 filename such as "DEMO .IPL" into the resident
       service's 9-byte "DEMO  IPL" form. */
    while (name[n] && name[n] != '.') {
        unsigned char ch = (unsigned char)name[n++];
        if (ch == ' ') continue;
        ch = (ch >= 'a' && ch <= 'z') ? ch - 'a' + 'A' : ch;
        if (k >= 6) return 0;
        wa[0x152C + k++] = ch;
    }
    if (name[n] == '.') {
        n++;
        k = 6;
        while (name[n]) {
            unsigned char ch = (unsigned char)name[n++];
            if (ch == ' ') continue;
            ch = (ch >= 'a' && ch <= 'z') ? ch - 'a' + 'A' : ch;
            if (k >= 9) return 0;
            wa[0x152C + k++] = ch;
        }
    }
    words[0x1538 / 2] = (uint16_t)fcb;
    wa[fcb + 1] = 0x49;  /* input mode */
    wa[fcb + 0x14] = 0;
    words[(fcb + 0x18) / 2] = 0;
    wa[fcb + 0x1D] = 0;
    wa[fcb + 0x1E] = 0;
    wa[fcb + 0x1F] = 0;
    wa[fcb + 0x22] = 0;
    wa[fcb + 0x23] = 0;
    result = disk_resident_call(0, (uint16_t)fcb, 0, 0);
    if (result & 0xFF00u) return 0;
    if (wa[fcb + 0x0F] == 0x01) {
        uint16_t start = 0, length = 0;
        unsigned char __far *target;
        for (i = 0; i < 4; i++) {
            result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
            if (result & 0xFF00u) return 0;
            if (i < 2) start |= (uint16_t)(uint8_t)result << (8 * i);
            else length |= (uint16_t)(uint8_t)result << (8 * (i - 2));
        }
        if (length < start) return 0;
        length = (uint16_t)(length - start);
        target = (unsigned char __far *)(((uint32_t)basic_get_def_segment() << 16) | start);
        for (i = 0; i < length; i++) {
            result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
            if (result & 0xFF00u) return 0;
            target[i] = (uint8_t)result;
        }
        result = disk_resident_call(0, (uint16_t)fcb, 0, 1);
        return (result & 0xFF00u) ? 0 : 2;
    }
    protected_file = wa[fcb + 0x0F] == 0xA0;
    if (wa[fcb + 0x0F] == 0x00) {
        /* ASCII BASIC file: read lines into basic_linebuf and tokenize via REPL */
        unsigned int li = 0;
        *(unsigned int __far *)basic_prog_base() = 0;
        for (;;) {
            uint8_t ch;
            result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
            ch = (uint8_t)result;
            if ((ch == 0x1A && (result >> 8) == 0x37) || (result & 0xFF00u)) {
                if (li) { basic_linebuf[li] = 0; basic_repl_line(); }
                break;
            }
            if (ch == '\r') continue;
            if (ch == '\n') {
                basic_linebuf[li] = 0;
                if (li) basic_repl_line();
                li = 0;
                continue;
            }
            if (li < 254) basic_linebuf[li++] = (char)ch;
        }
        result = disk_resident_call(0, (uint16_t)fcb, 0, 1);
        return (result & 0xFF00u) ? 0 : 1;
    }
    if (!protected_file && wa[fcb + 0x0F] != 0x80) return 0;
    for (;;) {
        unsigned int length, j;
        uint8_t first;
        result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
        first = (uint8_t)result;
        if (first == 0x1A && (result >> 8) == 0x37) break;
        if (result & 0xFF00u) return 0;
        result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
        if (first == 0x1A && (result >> 8) == 0x37) break;
        if (result & 0xFF00u) return 0;
        if (protected_file) {
            first = (uint8_t)((first << 1) | (first >> 7));
            result = (uint8_t)(((uint8_t)result << 1) | ((uint8_t)result >> 7));
        }
        length = first | ((unsigned int)(uint8_t)result << 8);
        if (length == 0) break;
        if (pos > cap - 2 || length < 5 || length > cap - pos - 2) return 0;
        dst[pos++] = (uint8_t)length;
        dst[pos++] = (uint8_t)(length >> 8);
        for (j = 2; j < length; j++) {
            uint8_t ch;
            result = disk_resident_call(0, (uint16_t)fcb, 0, 6);
            if (result & 0xFF00u) return 0;
            ch = (uint8_t)result;
            dst[pos++] = protected_file ? (uint8_t)((ch << 1) | (ch >> 7)) : ch;
        }
    }
    dst[pos++] = 0;
    dst[pos] = 0;
    result = disk_resident_call(0, (uint16_t)fcb, 0, 1);
    if (result & 0xFF00u) return 0;
    return 1;
#else
    (void)name;
    return 0;
#endif
}

int basic_last_load_ok;

static int basic_load_impl(const unsigned char *t, int force_run)
{
    const unsigned char *p = t + 1;
    char name[40];
    int ni = 0, verify = 0, run_after = force_run, rate, i;
    unsigned char block[6];
    basic_last_load_ok = 0;

    if (*p == 0xC0) { verify = 1; p++; }       /* LOAD? */
    p = skip_sp(p);
    if (*p != '"') goto sn_err;
    p++;
    while (*p && *p != '"') {
        if (ni < (int)sizeof(name) - 1) name[ni++] = (char)*p;
        p++;
    }
    if (*p == '"') p++;
    name[ni] = 0;
    p = skip_sp(p);
    if (*p == ',') {
        p = skip_sp(p + 1);
        if (*p == 'R' && p[1] == 0) run_after = 1;
    }
    if (!verify && (i = com_call(0, name)) >= 0) {
        if (i) goto io_err;
        *(unsigned int __far *)basic_prog_base() = 0;
        while ((i = com_call(1, basic_linebuf)) >= 0)
            if (i) basic_repl_line();
        com_call(2, 0);
        if (i == -2) {
            out_str("Break\n");
            return 0;
        }
        goto loaded;
    }
    /* The device part: CAS1: (1200 bit/s), CAS2: (600). */
    if (!((name[0] | 0x20) == 'c' && (name[1] | 0x20) == 'a' &&
          (name[2] | 0x20) == 's' &&
          (name[3] == '1' || name[3] == '2') && name[4] == ':')) {
        volatile uint16_t __far *ivt = (volatile uint16_t __far *)0x00000318UL;
        if (ivt[1] != 0 && ivt[1] != 0x9000) {
            int disk_kind = disk_load_protected_program(name);
            if (disk_kind == 1) goto loaded;
            if (disk_kind == 2 && !force_run) { basic_last_load_ok = 1; return 0; }
        }
    sn_err:
        basic_command_error(2);
        return 0;
    }
    rate = name[3] - '0';
    if (mdl_cmt_open(rate)) goto io_err;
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
            return 0;
        }
        {
            unsigned int n = 0;
            unsigned char __far *base;
            unsigned int j;
            if (cmt_recv_image(basic_prog_cap(), &n)) break;
            base = (unsigned char __far *)basic_prog_base();
            for (j = 0; j < n; j++) base[j] = *cmt_stage(j);
            mdl_cmt_close();
        loaded:
            basic_clear_vars();
            basic_last_load_ok = 1;
            return run_after;
        }
    }
    mdl_cmt_close();
io_err:
    out_str("?IO\n");
    return 0;
}

int basic_load(const unsigned char *t) { return basic_load_impl(t, 0); }
int basic_run_file(const unsigned char *t) { return basic_load_impl(t, 1); }
