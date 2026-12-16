/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Cold-start policy and PC-98 work-area setup. The bank entry and
   segment transition live in entry_boot.S; the measured boot flow is
   expressed here so the machine policy stays in C. */
#include <stdint.h>
#include "basic_internal.h"
#include "mdl.h"

extern unsigned int g_prog_seg;
extern void core_boot(void);
extern void core_repl(void);
extern void c4_default(void);
extern void c6_default(void);
extern void int_default(void);
extern void cold_restack(void) __attribute__((noreturn));

#define SEG0(type) ((volatile type __far *)0)
#define IVT16(off) (SEG0(uint16_t)[(off) >> 1])
#define SYS8(off)  (SEG0(uint8_t)[(off)])
#define SYS16(off) (SEG0(uint16_t)[(off) >> 1])
#define WA8(off)   (FAR_PTR(0x0060, (off), volatile uint8_t)[0])
#define WA16(off)  (FAR_PTR(0x0060, (off), volatile uint16_t)[0])
#define FAR_PTR(seg, off, type) ((type __far *)(((uint32_t)(seg) << 16) | (off)))

static uint16_t segment_read16(uint16_t seg, uint16_t off)
{
    volatile uint16_t __far *p = FAR_PTR(seg, off, volatile uint16_t);
    return *p;
}

static void segment_write16(uint16_t seg, uint16_t off, uint16_t value)
{
    volatile uint16_t __far *p = FAR_PTR(seg, off, volatile uint16_t);
    *p = value;
}

static const char prompt[] = "How many files(0-15)? ";
static const char banner[] =
    "N-88 BASIC(86) compatible interpreter version 0.1.12\n"
    "Copyright (C) 2026 @saitamanistan\n";
static const char free_suffix[] = " Bytes free\n";
static const char ok_text[] = "Ok\n";
static const char frontend_block[] =
    "Disk version\n\0"
    "How many files(0-15)? \0"
    "N-88 BASIC(86) compatible interpreter version 0.1.12\n"
    "Copyright (C) 2026 @saitamanistan\n\0"
    "Bytes free\n\0"
    "Ok\n";

static void out_text(const char *s)
{
    while (*s) mdl_putc((unsigned char)*s++);
}

static void out_dec32(uint32_t v)
{
    char digits[10];
    int n = 0;
    if (!v) {
        mdl_putc('0');
        return;
    }
    while (v) {
        digits[n++] = (char)('0' + (v % 10UL));
        v /= 10UL;
    }
    while (n)
        mdl_putc((unsigned char)digits[--n]);
}

static void out_dec16(uint16_t v)
{
    out_dec32((uint32_t)v);
}

static void out_free_bytes(void)
{
    uint16_t prog_seg = WA16(0x1410);
    uint16_t heap_base = (uint16_t)(prog_seg + 0x2000u);
    uint16_t ram_end = basic_ram_end_seg();
    uint32_t array_free = (ram_end > heap_base) ? ((uint32_t)(ram_end - heap_base) << 4) : 0UL;
    uint32_t total = (uint32_t)WA16(0x1580) + 63488UL + array_free;
    out_dec32(total);
    out_text(free_suffix);
}

static void out_hex16(uint16_t v)
{
    int i;
    for (i = 12; i >= 0; i -= 4) {
        uint8_t d = (uint8_t)((v >> i) & 0xF);
        mdl_putc((unsigned char)(d < 10 ? ('0' + d) : ('A' + d - 10)));
    }
}

/* Verbose cold-start block (kaz's direction 2026-12-09: as
 * much information on screen as possible, for looks and for
 * debugging).  Printed on the plain cold-start path, ahead
 * of the files prompt; every value is read live from the
 * work areas the cold start itself just published - the
 * program segment and area sizes from this bank's cells
 * ([1410]/[1582]/[1580] in segment 0060h), the memory sizes
 * from the BIOS cells (EXPMMSZ at 0401h, BIOS_FLAG1 at
 * 0501h, both in segment 0000h).  This deliberately differs
 * from the genuine BASIC's startup screen. */
static void out_startup_block(uint16_t prog_seg)
{
    out_text("PC-98 Clean-Room BASIC  Ver 0.1.12\n");
    out_text("START: PROG ");
    out_hex16(prog_seg);
    out_text("h  AREA ");
    out_dec16(WA16(0x1582));
    out_text("B  FREE ");
    out_dec16(WA16(0x1580));
    out_text("B\n");
    out_text("MEM: CONV ");
    out_dec16((uint16_t)(((SYS8(0x0501) & 7) + 1) * 128));
    out_text("KB  EXT ");
    out_dec16((uint16_t)(SYS8(0x0401) * 128));
    out_text("KB  FILES MAX 15\n");
}

static void zero_area(uint16_t start, uint16_t count)
{
    volatile uint8_t __far *p = FAR_PTR(0x0060, start, volatile uint8_t);
    while (count--) *p++ = 0;
}

static void scan_segment(uint16_t image_seg)
{
    uint16_t count = segment_read16(image_seg, 0), i;
    if (!count || count > 16 || segment_read16(image_seg, 2)) return;
    for (i = 0; i < count; i++) {
        uint16_t intno = (uint8_t)segment_read16(image_seg, 4 + i * 4);
        uint16_t handler = segment_read16(image_seg, 6 + i * 4);
        segment_write16(0, intno * 4, handler);
        segment_write16(0, intno * 4 + 2, image_seg);
    }
}

#ifdef __WATCOMC__
uint8_t ow_int_c6(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t di);
#pragma aux ow_int_c6 = \
    "push bp" "xor bp, bp" "int 0C6h" "pop bp" \
    parm [ax] [bx] [cx] [di] \
    value [al] \
    modify [ax bx cx dx si di];

uint16_t ow_int_b4(uint16_t bp_in);
#pragma aux ow_int_b4 = \
    "push bp" "mov bp, ax" "int 0B4h" "mov ax, bp" "pop bp" \
    parm [ax] \
    value [ax] \
    modify [ax bx cx dx si di];

uint8_t ow_inb_31(void);
#pragma aux ow_inb_31 = "in al, 31h" value [al] modify exact [ax];
#endif

static uint8_t resident_start(void)
{
#ifdef __WATCOMC__
    return ow_int_c6(0, 1, 0, 0x002d);
#else
    uint16_t ax = 0, bx = 1, cx = 0, di = 0x002d;
    __asm__ volatile ("push %%bp\n\txor %%bp, %%bp\n\tint $0xc6\n\tpop %%bp"
                      : "+a" (ax), "+b" (bx), "+c" (cx), "+D" (di)
                      : : "cc", "memory");
    return (uint8_t)ax;
#endif
}

struct BasicC4Regs {
    uint16_t ax, bx, cx, dx, si, di, bp, ds, es;
    uint16_t ip, cs, flags;
};

int basic_disk_present(void)
{
    return IVT16(0x0318) != (uint16_t)c6_default || IVT16(0x031a) != 0x9000;
}

void basic_parse_disk_name(const char *s, unsigned int len)
{
    unsigned int i = 0, j, k;
    uint8_t drive = 1;
    if (len >= 2 && s[1] == ':' && s[0] >= '1' && s[0] <= '9') {
        drive = (uint8_t)(s[0] - '0');
        i = 2;
    }
    WA8(0x152a) = 0;
    WA8(0x152b) = drive;
    for (j = 0; j < 9; j++)
        WA8((uint16_t)(0x152c + j)) = ' ';
    k = 0;
    while (i < len && s[i] != '.' && k < 6) {
        char ch = s[i++];
        if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 'a' + 'A');
        WA8((uint16_t)(0x152c + k++)) = (uint8_t)ch;
    }
    while (i < len && s[i] != '.') i++;
    if (i < len && s[i] == '.') {
        i++;
        k = 6;
        while (i < len && k < 9) {
            char ch = s[i++];
            if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 'a' + 'A');
            WA8((uint16_t)(0x152c + k++)) = (uint8_t)ch;
        }
    }
}

void basic_c4_dispatch(struct BasicC4Regs *r)
{
    uint16_t fn = r->di;
    r->flags &= (uint16_t)~1u;
    if (fn == 0x00) {
        basic_command_error(r->ax & 0xFFu);
        r->flags |= 1u;
        return;
    }
    if (fn == 0x03) {
        basic_command_error(BASIC_ERR_TYPE_MISMATCH);
        r->flags |= 1u;
        return;
    }
    if (fn == 0x0D) {
        uint16_t ptr = WA16(0x06ea);
        uint8_t ch;
        while ((ch = WA8(ptr)) == ' ' || (ch >= 0x01 && ch <= 0x0A))
            ptr++;
        WA16(0x06ea) = ptr;
        r->ax = (uint16_t)((r->ax & 0xFF00u) | ch);
        if (ch == 0 || ch == ':')
            r->flags |= 1u;
        return;
    }
    if (fn == 0x0E) {
        uint16_t ptr = WA16(0x06ea);
        uint8_t ch;
        while ((ch = WA8(ptr)) == ' ' || (ch >= 0x01 && ch <= 0x0A))
            ptr++;
        if (ch == '"') {
            uint16_t start = (uint16_t)(ptr + 1);
            uint16_t end = start;
            while (WA8(end) != 0 && WA8(end) != '"')
                end++;
            WA8(0x1414) = 3;
            WA16(0x141a) = 0x1544;
            WA8(0x1544) = (uint8_t)(end - start);
            WA8(0x1545) = 0;
            WA16(0x1546) = start;
            WA16(0x06ea) = (WA8(end) == '"') ? (uint16_t)(end + 1) : end;
        } else {
            uint16_t val = 0;
            while (WA8(ptr) >= '0' && WA8(ptr) <= '9') {
                val = (uint16_t)(val * 10u + (uint16_t)(WA8(ptr) - '0'));
                ptr++;
            }
            WA8(0x1414) = 2;
            WA16(0x141a) = val;
            WA16(0x06ea) = ptr;
        }
        return;
    }
    if (fn == 0x13) {
        uint16_t desc = WA16(0x141a);
        uint8_t slen = WA8(desc);
        uint16_t sptr = WA16((uint16_t)(desc + 2));
        char tmp[32];
        unsigned int i;
        if (slen > sizeof(tmp)) slen = (uint8_t)sizeof(tmp);
        for (i = 0; i < slen; i++)
            tmp[i] = (char)WA8((uint16_t)(sptr + i));
        basic_parse_disk_name(tmp, slen);
        return;
    }
}

static void resident_load(void)
{
#ifdef __WATCOMC__
    ow_int_c6(0, 1, 0, 0x002e);
#else
    uint16_t ax = 0, bx = 1, cx = 0, di = 0x002e;
    __asm__ volatile ("push %%bp\n\txor %%bp, %%bp\n\tint $0xc6\n\tpop %%bp"
                      : "+a" (ax), "+b" (bx), "+c" (cx), "+D" (di)
                      : : "cc", "memory");
#endif
}

static void resident_execute(void)
{
#ifdef __WATCOMC__
    ow_int_c6(0, 0, 0, 0);
#else
    uint16_t ax = 0, bx = 0, cx = 0, di = 0;
    __asm__ volatile ("push %%bp\n\txor %%bp, %%bp\n\tint $0xc6\n\tpop %%bp"
                      : "+a" (ax), "+b" (bx), "+c" (cx), "+D" (di)
                      : : "cc", "memory");
#endif
}

static void resident_b4(void)
{
#ifdef __WATCOMC__
    WA16(0x06a4) = ow_int_b4(WA16(0x06a4));
#else
    uint16_t bp = WA16(0x06a4);
    __asm__ volatile ("push %%bp\n\tmov %0, %%bp\n\tint $0xb4\n\tmov %%bp, %0\n\tpop %%bp"
                      : "+m" (bp)
                      : : "ax", "bx", "cx", "dx", "si", "di", "cc", "memory");
    WA16(0x06a4) = bp;
#endif
}

static uint8_t read_file_count(void)
{
    uint8_t value = 0, seen = 0;
    for (;;) {
        int c = mdl_getkey();
        if (c == 0x0d) break;
        if (c < '0' || c > '9') continue;
        if ((unsigned int)value * 10u + (unsigned int)(c - '0') > 15u) continue;
        value = (uint8_t)(value * 10 + c - '0');
        seen = 1;
        mdl_putc(c);
    }
    mdl_putc('\n');
    return seen ? value : 2;
}

void basic_cold_main(void)
{
    uint8_t flags, switches, mask;
    uint16_t prog_seg, buffer_end, top, stack;
    volatile uint8_t __far *vram = FAR_PTR(0xa000, 0, volatile uint8_t);

    SYS8(0x0500) |= 0x20;
    if (WA8(0x1594) == 0) {
#ifdef __WATCOMC__
        SYS8(0x05c0) = ow_inb_31();
#else
        uint8_t dips;
        __asm__ volatile ("inb $0x31, %0" : "=a" (dips));
        SYS8(0x05c0) = dips;
#endif
    }
    WA8(0x0451) &= 0x7f;
    IVT16(0x0078) = 0x000a;
    IVT16(0x007a) = 0xe800;
    zero_area(0x06a0, 0x00c8);
    zero_area(0x1400, 0x01b2);

    flags = SYS8(0x0500);
    switches = SYS8(0x0501);
    prog_seg = 0x1000;
    if (flags & 0x40) {
        WA16(0x1400) = 0x1000;
        prog_seg = 0x1600;
    }
    WA16(0x1410) = prog_seg;
    mask = ((switches & 0x40) ? ((flags & 0x10) != 0) : ((flags & 0x08) != 0));
    WA8(0x1429) = mask;

    buffer_end = (uint16_t)(0x2000u * (1u + (switches & 7u)));
    WA16(0x1402) = buffer_end;
    WA16(0x1404) = buffer_end;
    WA16(0x140e) = 0x0060;
    top = (uint16_t)((buffer_end - prog_seg) >> 1);
    if ((top >> 8) >= 0x10) top = 0x0fff;
    WA16(0x06a2) = (uint16_t)(prog_seg + top);
    WA16(0x06ac) = 0xf9fe;

    {
        const unsigned char *src = (const unsigned char *)frontend_block;
        volatile uint8_t __far *dst = FAR_PTR(0x0060, 0x0ab4, volatile uint8_t);
        uint16_t n = sizeof(frontend_block);
        while (n--) *dst++ = *src++;
    }
    WA16(0x1412) = 0xa000;
    {
        /* Writability probe of the text-VRAM segment.  The
         * byte under test is the high half of the first
         * banner cell, so save and restore it: the renderer
         * reads the whole cell word, and a leftover test
         * pattern there corrupts the displayed character. */
        const uint8_t saved = vram[1];
        vram[1] = 0x12;
        if (vram[1] != 0x12) WA8(0x157e) = 1;
        vram[1] = saved;
    }

    WA16(0x1406) = 0x0202;
    WA16(0x1408) = 0x1b00;
    WA16(0x15ae) = 0x1b00;
    WA16(0x06a4) = 0x1d00;
    stack = (uint16_t)(WA16(0x06ac) - 0x0200);
    WA16(0x06aa) = stack;
    WA16(0x06a8) = (uint16_t)(stack - 0x0400);
    top = (uint16_t)((WA16(0x06a2) - prog_seg) << 4);
    WA16(0x1582) = top;
    top -= 0x0800;
    WA16(0x1580) = top;
    WA16(0x06b2) = top;

    WA16(0x140a) = (uint16_t)int_default;
    WA16(0x140c) = 0x9000;
    WA16(0x14ac) = 0x2471;
    WA16(0x1574) = 0x0f00;
    WA16(0x1576) = 0x1000;
    WA16(0x153a) = 0x00ff;
    WA16(0x153c) = 0x00ff;
    WA16(0x153e) = 0x00ff;
    WA16(0x1540) = 0x00ff;
    WA8(0x152b) = 1;

    SYS16(0x05fe) = 0x0060;
    IVT16(0x0310) = (uint16_t)c4_default;
    IVT16(0x0312) = 0x9000;
    IVT16(0x0318) = (uint16_t)c6_default;
    IVT16(0x031a) = 0x9000;
    IVT16(0x02d0) = (uint16_t)int_default;
    IVT16(0x02d2) = 0x9000;
    scan_segment(0x1000);
    scan_segment(0x1200);
    scan_segment(0x1400);
    cold_restack();
}

void basic_cold_continue(void)
{
    uint16_t prog_seg;
    mdl_init();

    WA16(0x0436) = 0;
    WA16(0x0438) = 0;
    if (IVT16(0x0318) != (uint16_t)c6_default || IVT16(0x031a) != 0x9000) {
        uint8_t count = resident_start();
        if (count != 0xff) {
            WA8(0x0504) = count;
            if (IVT16(0x02d0) != (uint16_t)int_default || IVT16(0x02d2) != 0x9000)
                resident_b4();
            else {
                out_text(banner);
                out_free_bytes();
                out_text(ok_text);
                mdl_halt();
            }
            resident_load();
            {
                uint16_t off = WA16(0x1406);
                int i = 0;
                while (i < 254 && WA8((uint16_t)(off + i)) != 0) {
                    basic_linebuf[i] = (char)WA8((uint16_t)(off + i));
                    i++;
                }
                basic_linebuf[i] = 0;
                if (i > 0) {
                    basic_repl_line();
                    out_text(banner);
                    out_free_bytes();
                    out_text(ok_text);
                    core_repl();
                } else {
                    resident_execute();
                    out_text(banner);
                    out_free_bytes();
                    out_text(ok_text);
                }
            }
            mdl_halt();
        }
    }

    prog_seg = WA16(0x1410);
    g_prog_seg = prog_seg;
    if (FAR_PTR(prog_seg, 0, const volatile uint16_t)[0] == 0) {
        if (prog_seg == 0x1000 || FAR_PTR(0x1000, 0, const volatile uint16_t)[0] == 0) {
            out_startup_block(prog_seg);
            out_text(prompt);
            WA8(0x0504) = read_file_count();
            out_text(banner);
            out_free_bytes();
            core_repl();
            mdl_halt();
        }
        g_prog_seg = 0x1000;
    }
    core_boot();
    mdl_halt();
}
