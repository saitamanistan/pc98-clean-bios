/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * keyboard.c -- INT 18h keyboard subset and the keyboard
 * interrupt path (spec/bios/minimal-boot.md section 5).
 *
 * The controller is the 8251-style serial interface at
 * ports 41h (data) / 43h (status/command); the interrupt
 * is IRQ1 (INT 09h).  Received make/break codes are
 * translated by the interrupt handler into key codes and
 * queued in the work-area ring buffer: 16 slots of
 * (ASCII, make) pairs at 0502h-0521h, head/tail offset
 * words at [0524h]/[0526h], count byte at [0528h].  (The
 * pair format is this implementation's choice; the spec
 * fixes the cells and the FIFO behaviour, not the entry
 * size.)
 *
 *   AH=00h  read (wait): blocks until a key is queued;
 *           returns AX = key code (AL = ASCII, AH = make).
 *           The one call the in-tree BASIC makes.
 *   AH=01h  sense: the AH=05h result without dequeuing
 *           (implementation choice; the spec records the
 *           function as provided without a register sheet).
 *   AH=02h  shift sense: AL returns the [053Ah] byte.
 *   AH=03h  initialise: the 8251 sequence + buffer clear.
 *   AH=04h  group state: in AL = group, out AH = the byte
 *           at [052Ah] + group.
 *   AH=05h  dequeue: AX = key code, BH = 1 if a key was
 *           taken, 0 if the buffer was empty.
 *
 * AH=06h/09h are NOT implemented: the genuine ROM does not
 * provide them (bare RET targets), and a conforming BIOS
 * must not invent them (census class (c)).
 *
 * Translation: the PC-98 make codes of the printable keys
 * (the JIS arrangement) map to their unshifted / shifted
 * ASCII; CTRL + a letter yields the control code.
 *
 * Two state surfaces are maintained for every received
 * code (spec section 5).  The key-state group table at
 * [052Ah]-[0539h] -- the byte AH=04h returns -- sets bit
 * (code AND 7) of byte [052Ah] + (code SHR 3) on a make
 * and clears it on a break, so software polling a held
 * key sees it for exactly the press duration.  The
 * [053Ah] shift-state byte carries the genuine bit map:
 * bit 0 SHIFT (70h, and the right-hand 7Dh), bit 1 CAPS
 * (71h), bit 2 KANA (72h), bit 3 GRPH (73h), bit 4 CTRL
 * (74h); a make sets the key's bit, its break clears it.
 */

#include <stdint.h>
#include "bios.h"

#define PORT_KBD_DATA   0x41
#define PORT_KBD_CMD    0x43
#define KST_RXRDY       0x02

#define PORT_PIC_CMD    0x00
#define PIC_EOI         0x20

#define KB_BUF_BASE     0x0502
#define KB_BUF_END      0x0522  /* one past the last pair slot */
#define KB_SLOTS        16

#define MAKE_SHIFT      0x70
#define MAKE_GRPH       0x73
#define MAKE_KANA       0x72
#define MAKE_CAPS       0x71
#define MAKE_CTRL       0x74
#define MAKE_RSHIFT     0x7D

/* [053Ah] bit for a modifier make code: the five
 * modifiers 70h-74h sit at bits 0-4 in code order. */
#define SHIFT_BIT(m)    ((uint8_t)(1u << ((m) & 7)))
#define STS_SHIFT       0x01
#define STS_CTRL        0x10

/* Unshifted / shifted ASCII for make codes 00h-34h;
 * 0 = no code.  Rows: 00-0Dh digits row, 0Eh BS, 0Fh TAB,
 * 10-1Bh Q row, 1Ch CR, 1D-28h A row, 29-33h Z row,
 * 34h space. */
static const uint8_t keymap_lo[0x35] = {
    0x1B, '1', '2', '3', '4', '5', '6', '7',
    '8', '9', '0', '-', '^', '\\', 0x08, 0x09,
    'q', 'w', 'e', 'r', 't', 'y', 'u', 'i',
    'o', 'p', '@', '[', 0x0D, 'a', 's', 'd',
    'f', 'g', 'h', 'j', 'k', 'l', ';', ':',
    ']', 'z', 'x', 'c', 'v', 'b', 'n', 'm',
    ',', '.', '/', '\\', ' '
};
static const uint8_t keymap_hi[0x35] = {
    0x1B, '!', '"', '#', '$', '%', '&', '\'',
    '(', ')', 0, '=', '~', '|', 0x08, 0x09,
    'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I',
    'O', 'P', '`', '{', 0x0D, 'A', 'S', 'D',
    'F', 'G', 'H', 'J', 'K', 'L', '+', '*',
    '}', 'Z', 'X', 'C', 'V', 'B', 'N', 'M',
    '<', '>', '?', '_', ' '
};
/* ASCII for PC-98 numeric keypad make codes 40h-50h. */
static const uint8_t keymap_num[0x11] = {
    '-', '/', '7', '8', '9', '*', '4', '5',
    '6', '+', '1', '2', '3', '=', '0', ',',
    '.'
};

/* ---- the ring buffer ---- */

static void kbd_enqueue(uint8_t ascii, uint8_t make)
{
    uint16_t tail;
    if (wa_rd8(WA_KB_COUNT) >= KB_SLOTS)
        return;                     /* full: drop the key */
    tail = wa_rd16(WA_KB_TAIL);
    wa_wr8(tail, ascii);
    wa_wr8((uint16_t)(tail + 1), make);
    tail = (uint16_t)(tail + 2);
    if (tail >= KB_BUF_END)
        tail = KB_BUF_BASE;
    wa_wr16(WA_KB_TAIL, tail);
    wa_wr8(WA_KB_COUNT, (uint8_t)(wa_rd8(WA_KB_COUNT) + 1));
}

/* Take the oldest pair; returns 1, or 0 when empty. */
static int kbd_take(uint8_t *ascii, uint8_t *make, int remove)
{
    uint16_t head;
    if (wa_rd8(WA_KB_COUNT) == 0)
        return 0;
    head = wa_rd16(WA_KB_HEAD);
    *ascii = wa_rd8(head);
    *make = wa_rd8((uint16_t)(head + 1));
    if (remove) {
        head = (uint16_t)(head + 2);
        if (head >= KB_BUF_END)
            head = KB_BUF_BASE;
        wa_wr16(WA_KB_HEAD, head);
        wa_wr8(WA_KB_COUNT, (uint8_t)(wa_rd8(WA_KB_COUNT) - 1));
    }
    return 1;
}

/* ---- initialisation (AH=03h core; POST calls it too) ---- */

void kbd_init(void)
{
    /* The 8251 reset dance (three mode-phase bytes and the
     * internal-reset command reach the reset state from any
     * phase), then the asynchronous mode byte (x16, 8-bit,
     * no parity, 1 stop) and the run command: transmit and
     * receive enabled, error flags cleared, RTS released
     * (the receive line must not be held off). */
    outb(PORT_KBD_CMD, 0x00);
    outb(PORT_KBD_CMD, 0x00);
    outb(PORT_KBD_CMD, 0x00);
    outb(PORT_KBD_CMD, 0x40);
    outb(PORT_KBD_CMD, 0x6E);
    outb(PORT_KBD_CMD, 0x15);
    wa_wr16(WA_KB_HEAD, KB_BUF_BASE);
    wa_wr16(WA_KB_TAIL, KB_BUF_BASE);
    wa_wr8(WA_KB_COUNT, 0);
    wa_wr8(WA_KB_XFERQ, 0);
    wa_wr8(WA_SHIFT_STS, 0);
    {
        uint16_t a;
        for (a = WA_KB_GROUP; a < WA_SHIFT_STS; a++)
            wa_wr8(a, 0);
    }
}

/* ---- the interrupt handler ---- */

void kbd_isr_c(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t code, make, sbit;
    uint16_t gaddr;
    (void)r;
    if ((inb(PORT_KBD_CMD) & KST_RXRDY) == 0)
        goto eoi;                   /* spurious: nothing latched */
    code = inb(PORT_KBD_DATA);
    make = (uint8_t)(code & 0x7F);

    /* The key-state group table: every received code
     * takes part -- a make sets its bit, a break clears
     * it (spec section 5). */
    gaddr = (uint16_t)(WA_KB_GROUP + (make >> 3));
    if (code & 0x80)
        wa_wr8(gaddr, (uint8_t)(wa_rd8(gaddr) &
                                (uint8_t)~(1u << (make & 7))));
    else
        wa_wr8(gaddr, (uint8_t)(wa_rd8(gaddr) |
                                (uint8_t)(1u << (make & 7))));

    /* The shift-state byte: the modifiers 70h-74h carry
     * bits 0-4 in code order; the right-hand shift (7Dh)
     * shares bit 0.  A make sets the bit, a break clears
     * it; modifier codes are never queued. */
    if (make == MAKE_SHIFT || make == MAKE_RSHIFT)
        sbit = STS_SHIFT;
    else if (make >= MAKE_CAPS && make <= MAKE_CTRL)
        sbit = SHIFT_BIT(make);
    else
        sbit = 0;
    if (sbit) {
        if (code & 0x80)
            wa_wr8(WA_SHIFT_STS, (uint8_t)(wa_rd8(WA_SHIFT_STS) & ~sbit));
        else
            wa_wr8(WA_SHIFT_STS, (uint8_t)(wa_rd8(WA_SHIFT_STS) | sbit));
    } else if (!(code & 0x80)) {
        if (make < 0x35) {
            const uint8_t __far *tab = IMG_PTR(seg,
                (wa_rd8(WA_SHIFT_STS) & STS_SHIFT) ? keymap_hi : keymap_lo,
                const uint8_t);
            uint8_t ascii = tab[make];
            if ((wa_rd8(WA_SHIFT_STS) & STS_CTRL) &&
                ((ascii >= 'a' && ascii <= 'z') ||
                 (ascii >= 'A' && ascii <= 'Z')))
                ascii = (uint8_t)(ascii & 0x1F);   /* CTRL+letter */
            if (ascii)
                kbd_enqueue(ascii, make);
        } else if (make >= 0x35 && make <= 0x6F) {
            /* CTRL+XFER goes to the queue as its own code because
             * the front ends read it there; a plain XFER stays out
             * of the queue (WX3 processes the key from its own
             * hook, and a queued copy makes it convert twice). */
            if (make == 0x35) {
                if (wa_rd8(WA_SHIFT_STS) & STS_CTRL)
                    kbd_enqueue(0x00, 0xB5);
                else if (wa_rd8(WA_KB_XFERQ))
                    /* The DISK-BASIC FEP resident opted in at its
                     * start service: it has no hook of its own, so
                     * a plain XFER must reach the front end. */
                    kbd_enqueue(0x00, 0x35);
            } else if (make >= 0x40 && make <= 0x50) {
                const uint8_t __far *num = IMG_PTR(seg, keymap_num,
                                                   const uint8_t);
                kbd_enqueue(num[make - 0x40], make);
            } else if (make >= 0x62 && make <= 0x6B) {
                uint8_t sts = wa_rd8(WA_SHIFT_STS);
                uint8_t out_make = make;
                if (sts & STS_CTRL)
                    out_make = (uint8_t)(make + 0x30);      /* CTRL+F1..F10: 92h..9Bh */
                else if (sts & STS_SHIFT)
                    out_make = (uint8_t)(make + 0x20);      /* SHIFT+F1..F10: 82h..8Bh */
                kbd_enqueue(0x00, out_make);
            } else {
                kbd_enqueue(0x00, make);
            }
        }
    }
eoi:
    outb(PORT_PIC_CMD, PIC_EOI);
}

/* The ISR entry stub: the interrupt ABI fixes its shape. */
#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl kbd_isr_entry\n"
    "kbd_isr_entry:\n"
    "  push %ax\n"
    "  push %bx\n"
    "  push %cx\n"
    "  push %dx\n"
    "  push %si\n"
    "  push %di\n"
    "  push %bp\n"
    "  push %ds\n"
    "  push %es\n"
    "  mov %sp, %bp\n"
    "  push %cs\n"
    "  push %ss\n"
    "  push %bp\n"
    "  call kbd_isr_c\n"
    "  add $6, %sp\n"
    "  pop %es\n"
    "  pop %ds\n"
    "  pop %bp\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %dx\n"
    "  pop %cx\n"
    "  pop %bx\n"
    "  pop %ax\n"
    "  iret\n"
);
#endif

/* ---- INT 18h handlers ---- */

static void h_read_wait(struct saved_regs __far *r)
{
    uint8_t ascii = 0, make = 0;
    /* Sleep until the ISR queues a key.  STI immediately
     * before HLT is the race-free form: a key that arrives
     * between the count check and the HLT is taken as an
     * interrupt first, and its EOI wakes the halt. */
    for (;;) {
#ifdef __WATCOMC__
        ow_cli();
        if (wa_rd8(WA_KB_COUNT) != 0)
            break;
        ow_sti_hlt();
#else
        __asm__ volatile ("cli");
        if (wa_rd8(WA_KB_COUNT) != 0)
            break;
        __asm__ volatile ("sti\nhlt");
#endif
    }
    /* Keep IF=0 across kbd_take so INT 09h cannot race on WA_KB_COUNT /
     * WA_KB_HEAD while removing a key; iret restores the caller's IF. */
    kbd_take(&ascii, &make, 1);
    r->ax = (uint16_t)(((uint16_t)make << 8) | ascii);
}

static void h_dequeue(struct saved_regs __far *r, int remove)
{
    uint8_t ascii, make;
    if (kbd_take(&ascii, &make, remove)) {
        r->ax = (uint16_t)(((uint16_t)make << 8) | ascii);
        r->bx = (uint16_t)((r->bx & 0x00FF) | 0x0100);
    } else {
        r->bx = (uint16_t)(r->bx & 0x00FF);
    }
}

int kbd_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x00: h_read_wait(r);       return 1;
    case 0x01: h_dequeue(r, 0);      return 1;
    case 0x02:
        r->ax = (uint16_t)((r->ax & 0xFF00) | wa_rd8(WA_SHIFT_STS));
        return 1;
    case 0x03: kbd_init();           return 1;
    case 0x04: {
        uint8_t state = wa_rd8((uint16_t)(WA_KB_GROUP +
                                          (r->ax & 0xFF)));
        r->ax = (uint16_t)(((uint16_t)state << 8) | (r->ax & 0xFF));
        return 1;
    }
    case 0x05: h_dequeue(r, 1);      return 1;
    default:                         return 0;
    }
}
