/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * fd.c -- the floppy class of the FDD generation delta
 * (spec/bios/spec-fd-ipl.md): a PIO sector core on the
 * 1 MB interface's uPD765 (ports 90h MSR, 92h data, 94h
 * drive status), shared by the POST IPL attempt and the
 * INT 1Bh class handler.
 *
 * The class entry sits at image offset 18h, where the
 * INT 1Bh router's far call lands (the registration-table
 * contract, spec/memory-map.md 04B0h): the router enters
 * with SS:BP pointing at the caller's saved-register frame
 * and this stub hands that frame to fd_dispatch, exactly
 * the frame discipline of the other dispatchers.  The
 * handler returns through a plain RETF to the router,
 * which restores the caller and IRETs.
 *
 * Command provision follows the measured floppy table
 * (spec/bios/bios-functions.md, INT 1Bh): the command is
 * the low nibble of AH, the high bits are modifiers
 * (10h seek-first, 40h DMA form, 80h media-check on
 * SENSE); nibbles {0,1,2,3,4,5,6,7,A,D,E} are served and
 * {8,9,B,C,F} take the bad-command error (AH=40h, CF=1).
 * The return convention is the family's: success AH=00h
 * with CF clear; failure CF set with the status byte in
 * AH (20h bad parameter, 60h not ready, D0h I/O error).
 * Register inputs are the pair sheets' set (spec-1b-01):
 * AL = 9xh | unit, CH = sector-size code N, CL = cylinder,
 * DH = head, DL = first sector, BX = byte count,
 * ES:BP = buffer.
 *
 * Two command semantics are deliberately plain, and are
 * recorded here rather than silently invented: MODE SET
 * programs nothing (the 1 MB interface of this generation
 * has no programmable mode; the command is accepted) and
 * FORMAT issues the FDC format-track command with the
 * caller's geometry (sectors per track from the size
 * code's conventional geometry, the ID stream generated
 * in place).  Neither has a measured pair contract; the
 * measured pair commands are VERIFY (spec-1b-01/21/31)
 * and diagnostic READ (spec-1b-52), and READ is the data
 * path IPL-loaded programs use after boot.
 */

#include <stdint.h>
#include "bios.h"

#ifdef __WATCOMC__
#define FD_WA_RD8(off) ((volatile uint8_t __far *)0)[off]
#define FD_WA_WR8(off, v) (((volatile uint8_t __far *)0)[off] = (v))
#undef wa_rd8
#undef wa_wr8
#define wa_rd8(off) FD_WA_RD8(off)
#define wa_wr8(off, v) FD_WA_WR8(off, v)
int fd_guard_decide(uint16_t ax_lo, uint16_t dx_hi, uint16_t cx_sz, uint16_t bx_keep);
#pragma aux fd_guard_decide \
    parm [ax] [dx] [cx] [bx] \
    value [ax] \
    modify exact [ax];

void fd_jump_ipl_ow(void);
#pragma aux fd_jump_ipl_ow = \
    "cli" \
    "xor ax, ax" \
    "mov ds, ax" \
    "mov es, ax" \
    "mov bp, ax" \
    "mov ax, 0030h" \
    "mov ss, ax" \
    "mov sp, 00DEh" \
    "xor ax, ax" \
    "sti" \
    "db 0EAh, 00h, 00h, 0E0h, 1Fh" \
    aborts;
#endif

/* ---- uPD765 PIO core (ports 90h/92h/94h) ---- */

#define FDC_MSR   0x90
#define FDC_DATA  0x92
#define FDC_STAT  0x94

#define MSR_RQM   0x80
#define MSR_DIO   0x40
#define STAT_RDY  0x10

/* Poll bound: every wait below is finite.  A drive that
 * never answers must fail its caller, never hang it (the
 * fall-through contract of spec-fd-ipl.md is a bounded
 * time, and the class handler inherits the discipline). */
#define FDC_SPIN  0xFFFFu

static int fdc_wait(uint8_t mask, uint8_t want)
{
    uint16_t i;
    for (i = 0; i < FDC_SPIN; i++) {
        if ((inb(FDC_MSR) & mask) == want)
            return 0;
    }
    return -1;
}

/* One command byte stream (opcode + parameters). */
static int fdc_cmd(const uint8_t *p, uint8_t n)
{
    uint8_t i;
    uint16_t spin;
    for (i = 0; i < n; i++) {
        /* fdc_wait, open-coded (see fdc_result). */
        for (spin = 0; spin < FDC_SPIN; spin++) {
            if ((inb(FDC_MSR) & MSR_RQM) == MSR_RQM)
                break;
        }
        if (spin >= FDC_SPIN)
            return -1;
        outb(FDC_DATA, p[i]);
    }
    return 0;
}

/* The 7-byte result phase; res[0] is ST0, whose top two
 * bits are the interrupt code (nonzero = abnormal).  Each
 * byte is published as it is read into the family's result
 * block (spec/bios/spec-1b-fdd.md, Work-area cells): the
 * raw result bytes ST0, ST1, ST2, C, H, R, N land at
 * +0..+6 of the addressed unit's eight-byte slot at
 * 0564h + unit*8, per call; byte +7 is not written by the
 * result phase, and a call that never reaches a result
 * phase publishes nothing.  The slot is selected by the
 * unit field of ST0 itself (bits 1-0): the unit the
 * controller completed for is the unit the caller
 * addressed.  No unit argument is taken, and the store
 * rides this loop rather than a helper of its own: this
 * poll is the deepest point of every INT 1Bh chain, and
 * both an extra argument word and a call level are stack
 * the budget cannot spare (CORE-INT1B-CALLER-STACK). */
static int fdc_result(uint8_t res[7])
{
    uint8_t i;
    uint16_t spin;
    for (i = 0; i < 7; i++) {
        /* fdc_wait, open-coded (see above). */
        for (spin = 0; spin < FDC_SPIN; spin++) {
            if ((inb(FDC_MSR) & (uint8_t)(MSR_RQM | MSR_DIO)) ==
                (uint8_t)(MSR_RQM | MSR_DIO))
                break;
        }
        if (spin >= FDC_SPIN)
            return -1;
        res[i] = inb(FDC_DATA);
        wa_wr8((uint16_t)(0x0564u + (uint16_t)(res[0] & 3u) * 8u + i),
               res[i]);
    }
    return 0;
}

static int fdc_sense_int(void)
{
    uint16_t tries;
    for (tries = 0; tries < 0xFFFFu; tries++) {
        uint8_t cmd = 0x08;
        uint8_t st0, pcn;
        if (fdc_cmd(&cmd, 1))
            return -1;
        if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO),
                     (uint8_t)(MSR_RQM | MSR_DIO)))
            return -1;
        st0 = inb(FDC_DATA);
        if (st0 == 0x80) {
            uint8_t w;
            for (w = 0; w < 16; w++)
                outb(0x5F, 0);
            continue;
        }
        if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO),
                     (uint8_t)(MSR_RQM | MSR_DIO)))
            return -1;
        pcn = inb(FDC_DATA);
        (void)pcn;
        return 0;
    }
    return -1;
}

/* Interface bring-up (spec-1b-fdd.md, "The 1-MiB FDC
 * interface"): select the 1-MiB window (BEh), then release the
 * controller from reset with the motor on and DMA off (94h).
 * Repeating it is harmless: the controller sees no reset edge
 * once nRESET is already set. */
static void fd_if_init(uint8_t al)
{
    uint8_t m144 = (uint8_t)(((al & 0x03) << 5) | 0x10 |
                             (((al & 0xF0) == 0x30) ? 1 : 0));
    outb(0xBE, 0x07);
    outb(0x4BE, m144);
    outb(0x94, 0x98);   /* nRESET | DMAE | MTON */
}

static void fd_pos_set(uint8_t unit, uint8_t cyl)
{
    wa_wr8((uint16_t)(0x05F6u + (unit & 3u)), cyl);
}

/* SPECIFY + the settle that the seek family needs.
 * fdc_specify selects DMA mode (ND=0), the mode INITIALIZE
 * establishes; fdc_specify_mode(1) selects the non-DMA mode
 * a non-direct sector transfer runs in (see fdc_xfer).
 * Issued by INITIALIZE and once by the IPL attempt before
 * its first read. */
static int fdc_specify_mode(int nd)
{
    /* The command block is built on the stack, not in a
     * static const array: fdc_cmd takes a near (DS-based)
     * pointer, and this service runs with DS = 0000, so a
     * ROM-resident block in the F800 segment would be read
     * back as work-area bytes.  (Measured the hard way: a
     * const block made every DMA transfer fail on the real
     * FDC -- the harness stub ignores SPECIFY, the fork's
     * uPD765 does not.) */
    uint8_t cmd[3];
    cmd[0] = 0x03;
    cmd[1] = 0xDF;   /* step rate / head unload (conventional) */
    cmd[2] = nd ? 0x01 : 0x00;   /* head load; ND bit */
    return fdc_cmd(cmd, 3);
}

static int fdc_specify(void)
{
    return fdc_specify_mode(0);
}

/* SEEK (0Fh, 3-byte command) and RECALIBRATE (07h, 2-byte
 * command, head 0) share one body: both end in the
 * sense-interrupt poll. */
static int fdc_seek_op(uint8_t unit, uint8_t head, uint8_t cyl,
                       uint8_t op)
{
    uint8_t cmd[3];
    cmd[0] = op;
    cmd[1] = (uint8_t)((head << 2) | unit);
    cmd[2] = cyl;
    if (fdc_cmd(cmd, op == 0x07 ? 2 : 3))
        return -1;
    return fdc_sense_int();
}

static int fdc_seek(uint8_t unit, uint8_t head, uint8_t cyl)
{
    return fdc_seek_op(unit, head, cyl, 0x0F);
}

static int fdc_recal(uint8_t unit)
{
    return fdc_seek_op(unit, 0, 0, 0x07);
}

/* READ ID: on success id[0..3] carry the ID field's C, H, R
 * and N (spec/bios/spec-1b-fdd.md, READ ID). */
static int fdc_read_id_mode(uint8_t unit, uint8_t head, uint8_t op, uint8_t id[4])
{
    union {
        uint8_t cmd[2];
        uint8_t res[7];
    } io;
    io.cmd[0] = op;
    io.cmd[1] = (uint8_t)((head << 2) | unit);
    if (fdc_cmd(io.cmd, 2))
        return -1;
    if (fdc_result(io.res))
        return -1;
    if (io.res[0] & 0xC0)
        return -1;
    id[0] = io.res[3];
    id[1] = io.res[4];
    id[2] = io.res[5];
    id[3] = io.res[6];
    return 0;
}

static int fdc_read_id(uint8_t unit, uint8_t head, uint8_t id[4])
{
    if (fdc_read_id_mode(unit, head, 0x4A, id) == 0)
        return 0;
    return fdc_read_id_mode(unit, head, 0x0A, id);
}

/* Transfer one sector (fdc_write = 0: READ 46h, the MFM
 * read; = 1: WRITE 45h).  Exactly 128 << n bytes move
 * through the data port; the first min(size, keep) of
 * them land in (or come from) buf, the rest are drained
 * (read) or filler-fed (write) so the result phase is
 * reached in step.  Returns 0 on a clean result phase. */
static void fd_dma_setup(uint32_t phys, uint16_t size, int fdc_write)
{
    uint16_t count = (uint16_t)(size - 1u);
    outb(0x15, 0x06);                           /* mask ch.2 */
    outb(0x19, 0x00);                           /* clear flip-flop */
    outb(0x17, fdc_write ? 0x4A : 0x46);        /* ch.2 single, write/read */
    outb(0x09, (uint8_t)(phys & 0xFF));
    outb(0x09, (uint8_t)((phys >> 8) & 0xFF));
    outb(0x23, (uint8_t)((phys >> 16) & 0xFF)); /* ch.2 page */
    outb(0x0B, (uint8_t)(count & 0xFF));
    outb(0x0B, (uint8_t)((count >> 8) & 0xFF));
    outb(0x15, 0x02);                           /* unmask ch.2 */
}

/* The stack-overlap guard's state (see fdc_xfer) lives
 * in scratch RAM beside the bounce buffer, not in any
 * frame of the chain: the INT 1Bh stack budget
 * (bios-functions.md, "Stack contract") leaves no room
 * for it on the stack.  The pending block at 9E40:0300:
 *   +0  the caller's SS (the pending window's segment)
 *   +2  SS offset of the first pending byte
 *   +4  pending byte count (0 = nothing pending)
 *   +6  SS offset the image at 9E40:0000 starts at
 *   +8  this sector's window start, as an SS offset
 *   +0Ah this sector's window [blo, bhi) as buffer
 *        offsets; bhi > blo exactly when guarded
 * The image accumulates the sector bytes that belong
 * over the live stack span; fd_deliver writes them back
 * from the class entry's exit, once the chain has
 * unwound (see fd_deliver below). */
struct fd_pend {
    uint16_t seg;
    uint16_t lo;
    uint16_t len;
    uint16_t base;
    uint16_t wlo;
    uint16_t blo;
    uint16_t bhi;
};
#define FD_PEND ((struct fd_pend __far *) \
                 (((uint32_t)0xA140 << 16) | 0x300u))
#define FD_PEND_IMG ((uint8_t __far *)((uint32_t)0xA140 << 16))

/* One sector transfer, parameterised by a block the walk
 * builds once in its own frame: passing the nine fields as
 * call arguments cost ~20 bytes of stack at the deepest
 * point of the INT 1Bh chain; a single block pointer
 * costs 2 (the INT 1Bh stack budget again). */
struct fd_xfer_req {
    uint8_t unit, c, h, r, n;
    uint8_t hs;                 /* head select (command byte 1);
                                 * h above is the ID H (byte 3) */
    uint8_t __far *buf;
    uint16_t keep;
    int fdc_write;
};

static int fdc_xfer(const struct fd_xfer_req *q)
{
    /* The command block and the result block are never live
     * at once -- the result phase starts after the command
     * phase has ended -- so they share one buffer (the
     * INT 1Bh stack budget again). */
    union {
        uint8_t cmd[9];
        uint8_t res[7];
    } io;
    uint16_t size = (uint16_t)(128u << q->n);
    uint16_t i;
    uint32_t phys = (((uint32_t)q->buf >> 16) << 4) +
                    ((uint32_t)q->buf & 0xFFFFu);
    /* A sector moves by DMA only when it can go straight
     * between the controller and the caller's buffer: the
     * whole sector is the caller's (keep == size) and the
     * buffer does not cross a 64 KiB boundary (the DMAC
     * wraps inside its page).  Every other sector -- a
     * partial tail (keep < size; VERIFY's keep == 0
     * included) or a straddling buffer -- runs in non-DMA
     * mode instead: its bytes move through the data port
     * in the wait loop below, the excess drained (read) or
     * filler-fed (write) in place.  There is no staging
     * buffer for such transfers: every conventional-memory
     * address belongs to the caller once an OS is
     * resident -- the 9E000h staging this code used before
     * 2026-12-10 for them destroyed MS-DOS 6.20's
     * relocated IO.SYS (spec/bios/spec-1b-fdd.md,
     * Transfers, "No staging outside the caller's
     * buffer").  The stack-overlap guard below is the
     * one exception: its staging serves the caller's own
     * live stack, not a transfer the caller could have
     * taken directly. */
    /* The transfer-mode decision, packed into one word:
     * this frame sits at the shallow end of the INT 1Bh
     * stack budget (CORE-FD-SHALLOW-STACK leaves the
     * chain two bytes of margin), so the decision's
     * temporaries have no room of their own -- the same
     * reason the guard decision below runs in registers
     * and its state lives in the pending block. */
    uint16_t mode = 0;
#define FM_DIRECT 0x01   /* DMA straight on the caller's buffer */
#define FM_BOUNCE 0x02   /* guard-staged through 9E000h */
#define FM_PIO    0x04   /* data phase in non-DMA mode */
#define FM_ISSUED 0x08   /* the FDC command was issued */
    if ((q->keep >= size) &&
        (((phys & 0xFFFFu) + size) <= 0x10000u))
        mode |= FM_DIRECT;
    /* Stack-overlap guard (spec-1b-fdd.md, Transfers: "The
     * buffer may overlap the caller's own stack ... the BIOS
     * ... writes the caller's frame back after the data
     * phase").  A read-form transfer whose data phase would
     * land on the live stack span -- this chain's frames up
     * to the caller's frame top, published in WA_FD_STK_TOP
     * by the class handler -- is staged through the bounce
     * buffer instead, so the DMA never touches the stack.
     * The sector bytes that belong over the span are not
     * delivered from here -- this chain's own frames occupy
     * the span -- but merged into the pending image in the
     * 9E40 scratch; fd_deliver writes them back from the
     * class entry's exit, after the chain has unwound, and
     * never over the caller's frame itself.  All guard
     * state lives in the pending block (see its definition
     * above): the stack budget leaves no room for it in
     * this frame.  A WRITE only reads its buffer, and the
     * POST IPL path publishes no frame top: neither is
     * guarded. */
    if (!q->fdc_write && wa_rd16(WA_FD_STK_TOP)) {
        /* fd_guard_decide (assembly, below) makes the
         * staging decision and records the window in the
         * pending block: AX:DX = phys, CX = size, BX =
         * keep in, AX = 1 when the transfer must stage
         * through the bounce buffer.  It runs entirely in
         * registers -- this frame has no room for the
         * decision's temporaries (CORE-FD-SHALLOW-STACK
         * leaves the chain two bytes of margin).  Its
         * result travels in i, dead at this point. */
#ifdef __WATCOMC__
        i = fd_guard_decide((uint16_t)phys, (uint16_t)(phys >> 16), size, q->keep);
#else
        __asm__ volatile (
            "call fd_guard_decide"
            : "=a" (i)
            : "a" ((uint16_t)phys), "d" ((uint16_t)(phys >> 16)),
              "c" (size), "b" (q->keep)
            : "memory", "cc");
#endif
        if (i)
            mode |= FM_BOUNCE;
    }
    phys = (mode & FM_BOUNCE) ? 0xA1000UL : phys;
    /* A non-direct transfer the guard did not stage
     * runs its data phase in non-DMA mode, straight on
     * the caller's buffer (dma_buf == q->buf there). */
    if (!(mode & (FM_DIRECT | FM_BOUNCE)))
        mode |= FM_PIO;

    io.cmd[0] = q->fdc_write ? 0x45 : 0x46;
    io.cmd[1] = (uint8_t)((q->hs << 2) | q->unit);
    io.cmd[2] = q->c;
    io.cmd[3] = q->h;
    io.cmd[4] = q->r;
    io.cmd[5] = q->n;
    io.cmd[6] = q->r;       /* EOT: single-sector transfers */
    io.cmd[7] = 0x1B;     /* GPL (conventional for the class) */
    io.cmd[8] = 0xFF;     /* DTL: unused with an explicit N */
    if (!(mode & FM_PIO)) {
        fd_dma_setup(phys, size, q->fdc_write);
    } else if (fdc_specify_mode(1)) {
        return -1;
    }
    if (fdc_cmd(io.cmd, 9))
        goto xfer_fail;
    mode |= FM_ISSUED;

    /* Wait for either DMAC ch.2 Terminal Count (port 11h bit 2) or PIO data phase (NDM=1). */
    {
        uint32_t wait;
        for (wait = 0; wait < 0x40000UL; wait++) {
            uint8_t msr = inb(FDC_MSR);
            if (inb(0x11) & 0x04) {
                /* DMAC ch.2 TC reached (all bytes transferred). */
                break;
            }
            if (msr & 0x20) {
                /* Non-DMA (PIO) execution phase.  The bytes
                 * move through the same target the DMA form
                 * would use -- the caller's buffer directly,
                 * or the bounce buffer for a guard-staged
                 * transfer (whose SPECIFY stays in DMA mode;
                 * this branch then serves a controller that
                 * presents the phase by port anyway) -- so a
                 * guarded buffer is only ever written by the
                 * delivery step, and the copy-back below
                 * applies uniformly. */
                for (i = 0; i < size; i++) {
                    if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO),
                                 q->fdc_write ? MSR_RQM : (uint8_t)(MSR_RQM | MSR_DIO)))
                        goto xfer_fail;
                    if (q->fdc_write) {
                        outb(FDC_DATA, i < q->keep ? q->buf[i] : 0);
                    } else {
                        uint8_t b = inb(FDC_DATA);
                        if (i < q->keep) {
                            if (mode & FM_BOUNCE)
                                ((uint8_t __far *)
                                 ((uint32_t)0xA100 << 16))[i] = b;
                            else
                                q->buf[i] = b;
                        }
                    }
                }
                break;
            }
            outb(0x5F, 0);
        }
        if (wait >= 0x40000UL)
            goto xfer_fail;
    }

    outb(0x15, 0x06);   /* mask ch.2 */

    if (fdc_result(io.res))
        return -1;
    if (io.res[0] & 0xC0)
        return -1;
    if (!q->fdc_write && (mode & FM_BOUNCE)) {
        uint8_t __far *dma_buf =
            (uint8_t __far *)((uint32_t)0xA100 << 16);
        if (FD_PEND->bhi) {
            /* Guarded (see the decision above): deliver
             * the bytes outside the window now, and merge
             * the window bytes into the pending image;
             * fd_deliver writes them back from the class
             * entry's exit, once this chain has unwound. */
            struct fd_pend __far *p = FD_PEND;
            for (i = 0; i < p->blo; i++)
                q->buf[i] = dma_buf[i];
            for (i = p->bhi; i < q->keep; i++)
                q->buf[i] = dma_buf[i];
            for (i = p->blo; i < p->bhi; i++)
                FD_PEND_IMG[p->wlo - p->base + (i - p->blo)]
                    = dma_buf[i];
            if (!p->len) {
                p->lo = p->wlo;
                p->len = (uint16_t)(p->bhi - p->blo);
            } else {
                uint16_t end = (uint16_t)(p->wlo + (p->bhi - p->blo));
                uint16_t nlo = p->wlo < p->lo ? p->wlo : p->lo;
                uint16_t nend = (uint16_t)(p->lo + p->len);
                if (end > nend)
                    nend = end;
                p->lo = nlo;
                p->len = (uint16_t)(nend - nlo);
            }
        } else {
            for (i = 0; i < q->keep; i++)
                q->buf[i] = dma_buf[i];
        }
    }
    /* A non-DMA transfer restores DMA mode behind it.
     * The restore is best-effort: its failure is not the
     * caller's error. */
    if (mode & FM_PIO)
        fdc_specify_mode(0);
    return 0;

xfer_fail:
    outb(0x15, 0x06);   /* mask ch.2 */
    /* Restore DMA mode only when the command never entered
     * its execution phase; a controller wedged mid-phase is
     * recovered by the caller's INITIALIZE, which
     * re-specifies DMA mode itself. */
    if ((mode & FM_PIO) && !(mode & FM_ISSUED))
        fdc_specify_mode(0);
    return -1;
}

/* The READ-shaped walk shared by READ, diagnostic READ,
 * WRITE and VERIFY: count bytes from (c, h, r) forward,
 * sector by sector, wrapping r within the track geometry
 * the size code implies and h/c outward.  VERIFY passes
 * buf = 0 with keep = 0 (the FDC read runs, the data is
 * drained): the pair sheet leaves its buffer behaviour
 * UNVERIFIED and the FDC-level verify it names transfers
 * nothing to memory. */
/* Sectors per track by size code (the conventional
 * geometries of the class: 128 B -> 26, 256 B -> 15,
 * 512 B -> 9, 1024 B -> 8).  A switch, not a table: this
 * image's code cannot address its own rodata through the
 * caller's DS. */
static uint8_t fd_spt(uint8_t n, uint8_t al)
{
    switch (n & 3) {
    case 0:                 /* N=0 is rounded up to 512 B */
    case 2: return 18;
    case 1: return ((al & 0xF0) == 0x70) ? 16 : 26;
    default: return 8;
    }
}

/* Inlined into fd_dispatch (its only caller): as an
 * out-of-line call, its argument block cost more stack
 * than its locals cost inside the dispatch frame. */
#ifndef __WATCOMC__
static __attribute__((always_inline)) inline int fd_walk(uint8_t unit, uint8_t c, uint8_t h, uint8_t hs, uint8_t r,
                   uint8_t n, uint8_t spt, uint16_t count,
                   uint8_t __far *buf, uint16_t keep, int fdc_write)
{
    uint16_t size = (uint16_t)(128u << n);
    uint8_t start_c = c;
    struct fd_xfer_req q;
    q.unit = unit;
    q.n = n;
    q.buf = buf;
    q.fdc_write = fdc_write;
    while (count) {
        uint16_t chunk = count < size ? count : size;
        q.c = c;
        q.h = h;
        q.hs = hs;
        q.r = r;
        q.keep = chunk < keep ? chunk : keep;
        if (fdc_xfer(&q)) {
            fd_pos_set(unit, start_c);
            return -1;
        }
        count = (uint16_t)(count - chunk);
        keep = (uint16_t)(keep - q.keep);
        if (q.buf)
            q.buf += chunk;
        if (count) {
            r++;
            if (r > spt) {
                r = 1;
                h++;
                hs++;
                if (hs > 1)
                    hs = 0;
                if (h > 1) {
                    h = 0;
                    c++;
                    if (fdc_seek(unit, hs, c)) {
                        fd_pos_set(unit, c);
                        return -1;
                    }
                }
            }
        }
    }
    fd_pos_set(unit, c);
    return 0;
}
#endif

/* The drive-status sense behind SENSE and the IPL's
 * readiness gate: ST3's READY bit from SENSE DRIVE STATUS
 * (spec-1b-fdd.md: the 94h window carries no READY bit). */
static int fd_ready(uint8_t unit)
{
    uint8_t cmd[2];
    uint8_t st3;
    cmd[0] = 0x04;                  /* SENSE DRIVE STATUS */
    cmd[1] = unit;
    if (fdc_cmd(cmd, 2))
        return 0;
    if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO),
                 (uint8_t)(MSR_RQM | MSR_DIO)))
        return 0;
    st3 = inb(FDC_DATA);
    return (st3 & 0x20) != 0 && (st3 & 0x80) == 0;
}

/* POST unit probe (spec/bios/spec-1b-fdd.md, Unit map):
 * SENSE DRIVE STATUS on each unit; ST3's FAULT bit is set
 * only when no drive is attached, whether or not a medium
 * is inserted.  Bit u of DISK_EQUIP (055Ch) is set for each
 * attached unit. */
/* POST-only, and linked into the bank-7 tail sections
 * (.text.int1f): the main image is full, and this probe
 * has no stack or reachability ties to the resident
 * image -- POST calls it once, through the same flat
 * F800 window. */
#ifdef __WATCOMC__
#pragma code_seg("CODE_INT1F", "CODE_1F")
#else
__attribute__((section(".text.int1f")))
#endif
void fd_probe_units(void)
{
    uint8_t map = 0;
    uint8_t u;
    wa_wr8(0x0493, 0xFF);
    wa_wr8(0x05CA, 0xFF);
    fd_if_init(0x90);
    for (u = 0; u < 4; u++) {
        uint8_t cmd[2];
        uint8_t st3;
        cmd[0] = 0x04;
        cmd[1] = u;
        if (fdc_cmd(cmd, 2))
            continue;
        if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO),
                     (uint8_t)(MSR_RQM | MSR_DIO)))
            continue;
        st3 = inb(FDC_DATA);
        if (!(st3 & 0x80))
            map |= (uint8_t)(1u << u);
    }
    wa_wr8(0x055C, map);
}

/* ---- the POST IPL attempt ----
 * Load exactly 512 bytes to physical 1FE00h from
 * C0/H0/S1 and, on success only, publish the boot device
 * and enter the IPL.  The medium's sector size is read
 * from its ID field, so both measured classes (128-byte
 * sectors: four reads; 1024-byte sectors: one read, half
 * kept) land the same 512 bytes.  Any failure returns
 * nonzero and POST falls through to BASIC. */
#ifdef __WATCOMC__
#pragma code_seg()
#endif
int fd_try_ipl(void)
{
    uint8_t id[4];
    uint8_t n;
    uint8_t __far *dst =
        (uint8_t __far *)((uint32_t)0x1FE0 << 16);

    fd_if_init(0x90);
    wa_wr16(WA_FD_STK_TOP, 0);   /* no INT 1Bh frame in flight:
                                  * the transfer guard stays off */
    if (!fd_ready(0))
        return -1;
    if (fdc_specify())
        return -2;
    if (fdc_recal(0))
        return -3;
    if (fdc_read_id(0, 0, id))
        return -4;
    n = id[3];
    if (n > 3)
        return -5;
    /* The IPL read stays a hand-rolled single-purpose
     * loop, not fd_walk: it is one clipped transfer at a
     * fixed address, and POST code is kept as close to
     * its measured form as the tree allows. */
    {
        uint16_t got = 0;
        uint8_t r = 1;
        while (got < 512) {
            uint16_t size = (uint16_t)(128u << n);
            uint16_t keep = (uint16_t)(512 - got);
            if (keep > size)
                keep = size;
            {
                struct fd_xfer_req q;
                q.unit = 0;
                q.c = 0;
                q.h = 0;
                q.hs = 0;
                q.r = r;
                q.n = n;
                q.buf = dst + got;
                q.keep = keep;
                q.fdc_write = 0;
                if (fdc_xfer(&q))
                    return -6;
            }
            got = (uint16_t)(got + keep);
            r++;
        }
    }
    wa_wr8(WA_DISK_BOOT, 0x90);
#ifdef __WATCOMC__
    fd_jump_ipl_ow();
#else
    __asm__ volatile (
        "cli\n"
        "xor %ax, %ax\n"
        "mov %ax, %ds\n"
        "mov %ax, %es\n"
        "mov %ax, %bp\n"
        "mov $0x0030, %ax\n"
        "mov %ax, %ss\n"
        "mov $0x00DE, %sp\n"
        "xor %ax, %ax\n"
        "sti\n"
        "ljmp $0x1FE0, $0x0000\n");
#endif
    return 0;   /* not reached */
}

/* ---- the INT 1Bh class handler ---- */

/* The outcome helpers below set the caller's AH and CF
 * only.  The family's result block (0564h, DISK_RESULT) is
 * published inside fdc_result, never from here: a call
 * with no result phase leaves the block exactly as it
 * found it. */
static void fd_fail(struct saved_regs __far *r, uint8_t status)
{
    r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)status << 8));
    ((uint16_t __far *)r)[11] |= 0x0001;
}

static void fd_ok(struct saved_regs __far *r)
{
    r->ax = (uint16_t)(r->ax & 0x00FF);
    ((uint16_t __far *)r)[11] &= 0xFFFE;
}

static void fd_ok_ah(struct saved_regs __far *r, uint8_t ah)
{
    r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)ah << 8));
    ((uint16_t __far *)r)[11] &= 0xFFFE;
}

/* FORMAT one track: the caller's table supplies the ID
 * stream, DL the fill byte.  A separate function so its
 * command/result buffers do not sit in fd_dispatch's frame
 * on every path (the INT 1Bh stack budget). */
#ifndef __WATCOMC__
__attribute__((noinline))
#endif
static void fd_format(struct saved_regs __far *r, uint8_t al,
                      uint8_t unit, uint8_t head, uint8_t n,
                      uint8_t fill, uint16_t count,
                      uint8_t __far *buf)
{
    /* Command and result blocks share one buffer, as in
     * fdc_xfer: never live at once. */
    union {
        uint8_t fcmd[6];
        uint8_t res[7];
    } io;
    uint8_t spt;
    uint8_t i, rr;
    /* N=3: 8 sectors; N=2: 15 (18 on the 1.44 MB class
     * 30h); other N and a table shorter than 4 bytes per
     * sector are bad parameters (spec-1b-fdd.md). */
    if (n == 3)
        spt = 8;
    else if (n == 1)
        spt = fd_spt(1, al);
    else if (n == 2)
        spt = ((al & 0xF0) == 0x30) ? 18 : 15;
    else {
        fd_fail(r, 0x20);
        return;
    }
    if (count < (uint16_t)(4u * spt)) {
        fd_fail(r, 0x20);
        return;
    }
    io.fcmd[0] = 0x4D;
    io.fcmd[1] = (uint8_t)((head << 2) | unit);
    io.fcmd[2] = n;
    io.fcmd[3] = spt;
    io.fcmd[4] = 0x1B;
    io.fcmd[5] = fill;         /* DL = data fill byte */
    if (fdc_cmd(io.fcmd, 6)) {
        fd_fail(r, 0xD0);
        return;
    }
    {
        uint8_t __far *p = buf;
        for (i = 0; i < spt; i++) {
            for (rr = 0; rr < 4; rr++) {
                if (fdc_wait((uint8_t)(MSR_RQM | MSR_DIO), MSR_RQM)) {
                    fd_fail(r, 0xD0);
                    return;
                }
                outb(FDC_DATA, *p++);
            }
        }
    }
    if (fdc_result(io.res)) {
        fd_fail(r, 0xD0);
        return;
    }
    if (io.res[0] & 0xC0) {
        fd_fail(r, 0xD0);
        return;
    }
    fd_ok(r);
}

/* SENSE (spec-1b-fdd.md): plain form ready (01h);
 * media-check form (AH bit 7): 0Dh for the 2HD medium.
 * BX is untouched.  A separate function so its ID buffer
 * does not sit in fd_dispatch's frame on every path (the
 * INT 1Bh stack budget; noinline is load-bearing -- an
 * inlined copy would put the buffers back). */
#ifndef __WATCOMC__
__attribute__((noinline))
#endif
static void fd_sense(struct saved_regs __far *r, uint8_t ah,
                     uint8_t unit)
{
    uint8_t id[4];
    if (fdc_read_id(unit, 0, id)) {
        fd_fail(r, 0x60);
        return;
    }
    if (id[3] > 3) {
        fd_fail(r, 0xD0);
        return;
    }
    fd_ok_ah(r, (ah & 0x80) ? 0x0D : 0x01);
}

/* READ ID: with the seek-first modifier, seek first; the
 * ID field's N, C, H, R come back in CX/DX. */
#ifndef __WATCOMC__
__attribute__((noinline))
#endif
static void fd_read_id_cmd(struct saved_regs __far *r, uint8_t ah,
                           uint8_t unit)
{
    uint8_t head = (uint8_t)(r->dx >> 8);
    /* The issued head select folds AL bit 2 into DH, as in
     * the transfer commands; the ID fields READ ID returns
     * come from the track that select addresses. */
    uint8_t phead = (uint8_t)(head ^ (((uint8_t)r->ax & 0x04) >> 2));
    uint8_t cyl = (uint8_t)r->cx;
    uint8_t id[4];
    if (ah & 0x10) {
        if (fdc_seek(unit, phead, cyl)) {
            fd_fail(r, 0xD0);
            return;
        }
        fd_pos_set(unit, cyl);
    }
    if (fdc_read_id(unit, phead, id)) {
        fd_fail(r, 0xD0);
        return;
    }
    r->cx = (uint16_t)(((uint16_t)id[3] << 8) | id[0]);
    r->dx = (uint16_t)(((uint16_t)id[1] << 8) | id[2]);
    fd_ok(r);
}

#ifdef __WATCOMC__
/* The BASIC public stack provides the depth that the DOS IPL cannot.
 * Exclude aliases and wrapping buffers from this path. */
#pragma code_seg("CODE_LIO", "CODE_LIO")
int fd_can_use_caller_stack(struct saved_regs __far *r)
{
    uint32_t frame = ((uint32_t)(uint16_t)((uint32_t)r >> 16) << 4) +
                     (uint16_t)(uint32_t)r;
    uint8_t cmd = (uint8_t)((r->ax >> 8) & 15);
    uint32_t buf, end;
    if (!(wa_rd8(0x0500) & 0x20u) || cmd > 0x0Au)
        return 0;
    if (cmd != 2 && cmd != 5 && cmd != 6)
        return 1;
    if ((uint32_t)r->bp + r->bx > 0x10000UL)
        return 0;
    buf = ((uint32_t)r->es << 4) + r->bp;
    end = buf + r->bx;
    return end <= 0x100000UL &&
           (end <= frame - 0x400u || buf >= frame + 24u);
}
#pragma code_seg("_TEXT", "CODE")
void fd_dispatch(struct saved_regs __far *r, uint16_t seg, uint16_t guard)
#else
void fd_dispatch(struct saved_regs __far *r, uint16_t seg)
#endif
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    uint8_t al = (uint8_t)r->ax;
    uint8_t cmd = (uint8_t)(ah & 0x0F);
    uint8_t unit = (uint8_t)(al & 0x03);
    uint8_t n = (uint8_t)(r->cx >> 8);
    uint8_t cyl = (uint8_t)r->cx;
    uint8_t head = (uint8_t)(r->dx >> 8);
    /* The head select issued to the controller folds AL
     * bit 2 into DH (the NP-line prologue applies it to
     * every command); the ID H a transfer names stays DH
     * itself (biosfd_setchrn).  The two differ exactly
     * when AL bit 2 is set, and the select is what steers
     * the core's track slot. */
    uint8_t phead = (uint8_t)(head ^ ((al & 0x04) >> 2));
    (void)seg;

    fd_if_init(al);
    if ((cmd == 0x01 || cmd == 0x02 || cmd == 0x05 ||
         cmd == 0x06 || cmd == 0x0D) && n > 3) {
        fd_fail(r, 0x20);
        return;
    }
    /* Transfers round N=0 up to 512-byte sectors
     * (spec-1b-fdd.md, Transfers). */
    if (n == 0 && (cmd == 0x01 || cmd == 0x02 ||
                   cmd == 0x05 || cmd == 0x06))
        n = 2;
    /* The seek-first modifier (and the flag forms' other
     * bits) folds into the transfer commands: the walk
     * addresses its start sector explicitly either way.
     * INITIALIZE (re)programs the controller. */
    if (cmd == 0x03) {
        if (fdc_specify()) {
            fd_fail(r, 0xD0);
            return;
        }
        fd_ok(r);
        return;
    }
    if (cmd == 0x0E) {          /* MODE SET (spec-1b-fdd.md) */
        uint8_t mode = wa_rd8(0x0493);
        uint8_t nib = (uint8_t)(al & 0x0Fu);
        if (ah & 0x80u)
            mode = (uint8_t)((mode & 0x0Fu) | (nib << 4));
        else
            mode = (uint8_t)((mode & 0xF0u) | nib);
        wa_wr8(0x0493, mode);
        fd_ok(r);
        return;
    }
    if (!fd_ready(unit)) {
        fd_fail(r, 0x60);
        return;
    }
    switch (cmd) {
    case 0x00:                  /* SEEK / INIT */
        if (ah & 0x10) {
            if (fdc_seek(unit, phead, cyl)) {
                fd_fail(r, 0xD0);
                return;
            }
            fd_pos_set(unit, cyl);
        } else if (fdc_specify()) {
            fd_fail(r, 0xD0);
            return;
        }
        break;
    case 0x07:                  /* RECALIBRATE */
        if (fdc_recal(unit)) {
            fd_fail(r, 0xD0);
            return;
        }
        fd_pos_set(unit, 0);
        break;
    case 0x04:                  /* SENSE */
        fd_sense(r, ah, unit);
        return;
    case 0x0A:                  /* READ ID */
        fd_read_id_cmd(r, ah, unit);
        return;
    case 0x01:                  /* VERIFY */
    case 0x02:                  /* diagnostic READ */
    case 0x06:                  /* READ */
    case 0x05: {                /* WRITE */
        uint8_t sect = (uint8_t)r->dx;
        uint16_t count = r->bx;
        /* Publish the caller-frame top for the transfer
         * path's stack-overlap guard (spec-1b-fdd.md,
         * Transfers): the saved-register block r addresses
         * is 18 bytes and the CPU interrupt frame above it
         * 6 more, so the frame top -- the caller's SP at
         * the interrupt -- sits 24 bytes above r. */
        wa_wr16(WA_FD_STK_TOP,
#ifdef __WATCOMC__
                !guard ? 0 :
#endif
                (uint16_t)((uint16_t)(uint32_t)r + 24u));
        /* The transfer addresses CL as the ID cylinder
         * unconditionally; the 10h modifier only
         * pre-seeks.  This is the NP-line behaviour
         * (biosfd_setchrn applies CL to every transfer
         * command), adopted by direction on 2026-12-18
         * in place of the positional reading --
         * measurement queue item 4 of spec-1b-fdd.md.
         * The recorded position (fd_pos_set, below and
         * in the seek family) is still maintained; it
         * no longer selects the transfer cylinder.  The
         * ID H below is DH itself; the head select issued
         * to the controller is phead, which steers the
         * core's track slot (the two are the same value
         * unless AL bit 2 is set). */
        uint8_t tcyl = cyl;
        uint8_t thead = phead;
        if ((ah & 0x10) && fdc_seek(unit, thead, tcyl)) {
            fd_fail(r, 0xD0);
            return;
        }
        /* VERIFY (cmd 01h) runs the walk with no buffer and
         * nothing kept; the walk records the head position
         * at its own exits. */
#ifdef __WATCOMC__
        {
            struct fd_xfer_req q;
            q.unit = unit;
            q.c = tcyl;
            q.h = head;
            q.hs = thead;
            q.r = sect;
            q.n = n;
            q.buf = (cmd == 0x01) ? (uint8_t __far *)0 :
                (uint8_t __far *)(((__segment)r->es) :> ((void __near *)r->bp));
            q.fdc_write = (cmd == 0x05) ? 1 : 0;
            while (count) {
                uint16_t chunk = (uint16_t)(128u << q.n);
                if (count < chunk)
                    chunk = count;
                q.keep = q.buf ? chunk : 0;
                if (fdc_xfer(&q)) {
                    fd_pos_set(unit, tcyl);
                    fd_fail(r, 0xD0);
                    return;
                }
                count = (uint16_t)(count - chunk);
                if (q.buf)
                    q.buf += chunk;
                if (count) {
                    q.r++;
                    if (q.r > fd_spt(q.n, al)) {
                        q.r = 1;
                        q.h++;
                        q.hs++;
                        if (q.hs > 1)
                            q.hs = 0;
                        if (q.h > 1) {
                            q.h = 0;
                            q.c++;
                            if (fdc_seek(unit, q.hs, q.c)) {
                                fd_pos_set(unit, q.c);
                                fd_fail(r, 0xD0);
                                return;
                            }
                        }
                    }
                }
            }
            fd_pos_set(unit, q.c);
        }
#else
        if (fd_walk(unit, tcyl, head, thead, sect, n, fd_spt(n, al), count,
                    (cmd == 0x01) ? (uint8_t __far *)0 : buf,
                    (cmd == 0x01) ? 0 : 0xFFFF,
                    (cmd == 0x05) ? 1 : 0)) {
            fd_fail(r, 0xD0);
            return;
        }
#endif
        break;
    }
    case 0x0D: {                /* FORMAT one track */
        uint8_t __far *fbuf = (uint8_t __far *)
            (((uint32_t)r->es << 16) | r->bp);
        fd_format(r, al, unit, phead, n, (uint8_t)r->dx, r->bx, fbuf);
        return;
    }
    default:                    /* 8, 9, B, C, F */
        fd_fail(r, 0x40);
        return;
    }
    fd_ok(r);
}

/* The class entry at image offset 18h.  The router's far
 * call arrives with SS:BP at the caller's saved-register
 * frame (the router stub's convention); the arguments
 * pushed below mirror the other entry stubs: the frame
 * far pointer, then this image's segment.  DS is set to
 * SS for the dispatch, as at the disk ROMs' entries:
 * the compiled service reaches its stack-resident
 * command blocks through DS-based near pointers, so the
 * entry -- not an accident of the call chain -- must
 * establish DS == SS.  (Until the IDE split removed the
 * intermediate dispatch layer, that layer's compiled
 * frame access happened to leave DS == SS behind; the
 * dependence was latent, and CORE-FD-RESULTPUB's legs
 * exposed it.) */
#ifndef __WATCOMC__
__asm__(
    ".section .text.fdentry,\"ax\"\n"
    ".globl fd_entry\n"
    "fd_entry:\n"
    "  push %ds\n"
    "  mov %ss, %ax\n"
    "  mov %ax, %ds\n"
    "  push %cs\n"
    "  push %ss\n"
    "  push %bp\n"
    "  call fd_dispatch\n"
    "  add $6, %sp\n"
    "  call fd_deliver\n"
    "  pop %ds\n"
    "  lret\n"
    ".previous\n"
);

/* The INT 1Bh class entry is fixed at F800:0018h and
 * serves the floppy classes registered for this segment
 * (1/3/7/9).  The fixed-disk classes 0/8 belong to the
 * separate IDE option ROM at D800h
 * (spec/option-rom/spec-ide-rom.md), whose own entry
 * serves them; the router reaches each class through the
 * segment its provider registered. */
/* The decision half of the stack-overlap guard (see
 * fdc_xfer): fd_guard_decide decides, for one read-form
 * sector transfer, whether it must stage through the
 * bounce buffer, and records the deferred window in the
 * pending block.  Custom register convention: in DX:AX
 * = the buffer's physical address, CX = the sector
 * size, BX = the kept byte count; out AX = 1 when the
 * transfer stages (the data phase may not touch the
 * caller's stack span), else 0.  It preserves every
 * register it uses: the INT 1Bh stack budget leaves the
 * C chain no frame for this decision (the chain's
 * measured margin over the shallowest caller is two
 * bytes), so the whole computation runs in registers
 * and in the 9E40 scratch (workspace at 0310h-0328h),
 * and its transient stack use stays far above the
 * chain's deepest point.  The span it tests against is
 * [SS:SP, WA_FD_STK_TOP): SP is read after this
 * routine's own pushes, which only widens the window
 * downward over stack that is dead by delivery time. */
__asm__(
    ".text\n"
    ".globl fd_guard_decide\n"
    "fd_guard_decide:\n"
    "  push %ds\n"
    "  push %es\n"
    "  push %bx\n"
    "  push %si\n"
    "  push %di\n"
    "  mov $0x9E40, %si\n"
    "  mov %si, %ds\n"
    "  movw $0, 0x30C\n"
    "  xor %si, %si\n"
    "  mov %si, %ds\n"
    "  mov 0x0586, %di\n"
    "  mov $0x9E40, %si\n"
    "  mov %si, %ds\n"
    "  test %di, %di\n"
    "  jz 8f\n"
    "  mov %bx, 0x328\n"
    "  mov %ax, 0x31C\n"
    "  mov %dx, 0x31E\n"
    "  xor %si, %si\n"
    "  mov %si, 0x312\n"
    "  mov %ss, %si\n"
    "  mov %si, 0x310\n"
    "  shl $1, 0x310\n"
    "  rcl $1, 0x312\n"
    "  shl $1, 0x310\n"
    "  rcl $1, 0x312\n"
    "  shl $1, 0x310\n"
    "  rcl $1, 0x312\n"
    "  shl $1, 0x310\n"
    "  rcl $1, 0x312\n"
    "  mov 0x310, %si\n"
    "  mov %si, 0x314\n"
    "  mov 0x312, %si\n"
    "  mov %si, 0x316\n"
    "  mov %sp, %si\n"
    "  add %si, 0x314\n"
    "  adc $0, 0x316\n"
    "  mov %sp, %si\n"
    "  sub %si, %di\n"
    "  jb 8f\n"
    "  cmp $0x300, %di\n"
    "  ja 8f\n"
    "  mov 0x314, %si\n"
    "  mov %si, 0x318\n"
    "  mov 0x316, %si\n"
    "  mov %si, 0x31A\n"
    "  add %di, 0x318\n"
    "  adc $0, 0x31A\n"
    "  mov 0x31E, %dx\n"
    "  cmp 0x31A, %dx\n"
    "  ja 8f\n"
    "  jb 1f\n"
    "  mov 0x31C, %ax\n"
    "  cmp 0x318, %ax\n"
    "  jae 8f\n"
    "1:\n"
    "  mov 0x31C, %ax\n"
    "  add %cx, %ax\n"
    "  mov 0x31E, %dx\n"
    "  adc $0, %dx\n"
    "  cmp 0x316, %dx\n"
    "  jb 8f\n"
    "  ja 2f\n"
    "  cmp 0x314, %ax\n"
    "  jbe 8f\n"
    "2:\n"
    "  mov 0x31C, %ax\n"
    "  mov %ax, 0x320\n"
    "  mov 0x31E, %ax\n"
    "  mov %ax, 0x322\n"
    "  mov 0x31E, %dx\n"
    "  cmp 0x316, %dx\n"
    "  jb 3f\n"
    "  ja 4f\n"
    "  mov 0x31C, %ax\n"
    "  cmp 0x314, %ax\n"
    "  jae 4f\n"
    "3:\n"
    "  mov 0x314, %ax\n"
    "  mov %ax, 0x320\n"
    "  mov 0x316, %ax\n"
    "  mov %ax, 0x322\n"
    "4:\n"
    "  mov 0x31C, %ax\n"
    "  add 0x328, %ax\n"
    "  mov %ax, 0x324\n"
    "  mov 0x31E, %dx\n"
    "  adc $0, %dx\n"
    "  mov %dx, 0x326\n"
    "  cmp 0x31A, %dx\n"
    "  ja 5f\n"
    "  jb 6f\n"
    "  mov 0x324, %ax\n"
    "  cmp 0x318, %ax\n"
    "  jbe 6f\n"
    "5:\n"
    "  mov 0x318, %ax\n"
    "  mov %ax, 0x324\n"
    "  mov 0x31A, %ax\n"
    "  mov %ax, 0x326\n"
    "6:\n"
    "  mov %ss, %ax\n"
    "  mov %ax, 0x300\n"
    "  mov 0x320, %ax\n"
    "  sub 0x310, %ax\n"
    "  mov %ax, 0x308\n"
    "  mov 0x320, %ax\n"
    "  sub 0x31C, %ax\n"
    "  mov %ax, 0x30A\n"
    "  mov 0x324, %ax\n"
    "  sub 0x31C, %ax\n"
    "  mov %ax, 0x30C\n"
    "  cmp 0x30A, %ax\n"
    "  ja 7f\n"
    "  xor %ax, %ax\n"
    "  mov %ax, 0x30C\n"
    "  mov %ax, 0x30A\n"
    "7:\n"
    "  mov 0x304, %ax\n"
    "  test %ax, %ax\n"
    "  jnz 9f\n"
    "  mov 0x314, %ax\n"
    "  sub 0x310, %ax\n"
    "  mov %ax, 0x306\n"
    "9:\n"
    "  mov $1, %ax\n"
    "  jmp 10f\n"
    "8:\n"
    "  xor %ax, %ax\n"
    "  jmp 10f\n"
    "10:\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %bx\n"
    "  pop %es\n"
    "  pop %ds\n"
    "  ret\n"
    ".previous\n"
);

/* The delivery half of the stack-overlap guard (see
 * fdc_xfer): write the pending image (9E40:0000) back over
 * the caller's stack span.  fd_entry calls this on its
 * exit path -- the one point where the transfer chain
 * has unwound and only the caller's frame is still live.
 * The write stops at the frame floor (BP - 6: the saved
 * DS and the far return the router planted below the
 * frame base): the frame's own bytes are never
 * overwritten, so the exit path consumes them exactly
 * as the transfer left them.  The parameter block sits
 * at 9E40:0300 (+0 segment, +2 first SS offset, +4
 * count, +6 image base offset); 0330h/0332h/0334h are
 * this routine's own save cells (return address,
 * caller's DS, caller's ES).  A call that failed (CF
 * set in the frame's stacked FLAGS, BP + 22) delivers
 * nothing: the pending bytes belong to a transfer the
 * caller was told did not happen.  All working state
 * is in registers; the return address is popped before
 * the copy and pushed back after it. */
__asm__(
    ".text\n"
    ".globl fd_deliver\n"
    "fd_deliver:\n"
    "  pop %ax\n"
    "  mov %ds, %bx\n"
    "  mov $0x9E40, %cx\n"
    "  mov %cx, %ds\n"
    "  mov %ax, 0x330\n"
    "  mov %bx, 0x332\n"
    "  mov %es, %bx\n"
    "  mov %bx, 0x334\n"
    "  mov 0x304, %cx\n"
    "  test %cx, %cx\n"
    "  jz 9f\n"
    "  xor %ax, %ax\n"
    "  mov %ax, 0x304\n"
    "  testb $1, 22(%bp)\n"
    "  jnz 9f\n"
    "  mov 0x302, %di\n"
    "  mov %di, %bx\n"
    "  add %cx, %bx\n"
    "  mov %bp, %dx\n"
    "  sub $6, %dx\n"
    "  cmp %dx, %bx\n"
    "  jbe 1f\n"
    "  mov %dx, %bx\n"
    "1:\n"
    "  mov %bx, %cx\n"
    "  sub %di, %cx\n"
    "  jbe 9f\n"
    "  mov %di, %si\n"
    "  sub 0x306, %si\n"
    "  mov 0x300, %ax\n"
    "  mov %ax, %es\n"
    "  cld\n"
    "  rep movsb\n"
    "9:\n"
    "  mov 0x330, %ax\n"
    "  mov 0x334, %bx\n"
    "  mov %bx, %es\n"
    "  mov 0x332, %bx\n"
    "  mov %bx, %ds\n"
    "  push %ax\n"
    "  ret\n"
    ".previous\n"
);
#endif
