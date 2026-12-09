/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * INT 1Fh -- the internal-event hook vector and its one
 * data-moving function, AH=90h (spec/bios/spec-1f-90.md; the
 * dispatch contract for every other AH value is
 * spec/bios/spec-1f-cd.md).
 *
 * The AH=90h block move is load-bearing for DOS memory
 * drivers: HIMEM.SYS and EMM386.EXE have the BIOS copy their
 * protected-mode tables (page directory, page tables, GDT,
 * IDT) into extended memory with this call and switch paging
 * on immediately afterwards, so a no-op here leaves zeroed
 * tables and the machine triple-faults at the paging switch
 * (measured on the fork, 2026-12-09).
 */
#include <stdint.h>
#include "bios.h"

/* extmem.S: copy n bytes between two linear addresses
 * through an FS unreal-mode flat segment set up from a
 * private stack GDT. */
extern void int1f_xcopy(uint32_t src, uint32_t dst, uint32_t n);

/* AH=90h: move CX bytes (CX=0 means 65536) from the source
 * descriptor's base + SI to the destination descriptor's
 * base + DI; the descriptors sit at ES:BX+10h and ES:BX+18h.
 * Returns the carry the caller sees: 1 when an entry offset
 * exceeds its descriptor limit (nothing moves, A20
 * untouched) or when a limit stops the copy early (the
 * in-limit prefix moved); 0 when the whole count moved.
 * The copy runs with A20 released and leaves it masked. */
static __attribute__((section(".text.int1f"))) uint16_t int1f_move(struct saved_regs __far *r)
{
    uint8_t __far *t = (uint8_t __far *)(((uint32_t)r->es << 16) | r->bx);
    uint16_t slim = (uint16_t)(t[0x10] | (t[0x11] << 8));
    uint32_t sbase = (uint32_t)t[0x12] | ((uint32_t)t[0x13] << 8) |
                     ((uint32_t)t[0x14] << 16);
    uint16_t dlim = (uint16_t)(t[0x18] | (t[0x19] << 8));
    uint32_t dbase = (uint32_t)t[0x1A] | ((uint32_t)t[0x1B] << 8) |
                     ((uint32_t)t[0x1C] << 16);
    uint16_t soff = r->si, doff = r->di;
    uint32_t count = r->cx ? r->cx : 65536UL;
    uint16_t cf = 0;

    if (soff > slim || doff > dlim)
        return 1;

    outb(0xF6, 0x02);   /* release the A20 gate for the copy */
    while (count) {
        uint32_t srem = (uint32_t)slim + 1 - soff;
        uint32_t drem = (uint32_t)dlim + 1 - doff;
        uint32_t n = count;
        if (n > srem)
            n = srem;
        if (n > drem)
            n = drem;
        if (n == 0) {
            cf = 1;
            break;
        }
        int1f_xcopy(sbase + soff, dbase + doff, n);
        soff = (uint16_t)(soff + n);
        doff = (uint16_t)(doff + n);
        count -= n;
    }
    outb(0xF6, 0x03);   /* the move leaves A20 masked */
    return cf;
}

__attribute__((section(".text.int1f"))) uint16_t int1f_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    if ((uint8_t)(r->ax >> 8) == 0x90)
        return int1f_move(r);
    /* Every other AH -- the event-hook acknowledgements, the
     * provided-but-unmeasured 91h/93h/CEh, and values below
     * 80h -- is a no-op whose whole contract is CF=0
     * (spec/bios/spec-1f-cd.md). */
    return 0;
}

__asm__(
    ".text\n"
    ".globl int1f_entry\n"
    "int1f_entry:\n"
    "  push %ax\n  push %bx\n  push %cx\n  push %dx\n"
    "  push %si\n  push %di\n  push %bp\n  push %ds\n  push %es\n"
    "  mov %sp, %bp\n  push %cs\n  push %ss\n  push %bp\n"
    "  call int1f_dispatch\n  add $6, %sp\n"
    /* The dispatch returns the carry in AX; write it into
     * the stacked FLAGS (frame offset 22) before the pops
     * restore the caller's registers from the frame. */
    "  test %ax, %ax\n  jnz 1f\n"
    "  andw $0xFFFE, 22(%bp)\n  jmp 2f\n"
    "1: orw $1, 22(%bp)\n"
    "2: pop %es\n  pop %ds\n  pop %bp\n  pop %di\n  pop %si\n"
    "  pop %dx\n  pop %cx\n  pop %bx\n  pop %ax\n  iret\n"
);
