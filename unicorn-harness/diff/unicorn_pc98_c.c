/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * genuine_run_c: the emulation hot loop of the BASIC
 * genuine-diff rig's genuine leg, in C (libunicorn), driven
 * from Python through ctypes (see genuine_run.py).
 *
 * This is a semantic mirror of the bench machine
 * (tests/harness/bios_harness.py's Machine) and of the
 * genuine leg's original Python drive layer, for the genuine
 * leg's exact
 * configuration: 1 MiB RAM, the 96 KiB genuine image in the
 * E8000h frame, the F8000h window switched by ports 43Dh/43Fh,
 * the stub port set, software-interrupt dispatch through the
 * IVT, substituted IRQ/keyboard delivery with full register
 * save/restore, and capture of the interpreter's character
 * plot store.  Every budget and pacing constant is copied
 * from the Python drive it replaced; behaviour is defined
 * by instruction counts, so the mirror is exact, only
 * faster.  The Python drive was removed (2026-12-05) once
 * this loop had reproduced its output byte for byte, so
 * this file is now the drive's implementation of record.
 *
 * The one deliberate mechanism difference: the Python drive
 * registered a UC_HOOK_CODE over the whole address space whose
 * only effect in this leg is stopping invoke() at its HLT
 * return cell (the stop set is empty everywhere else and the
 * magic stop is off).  Here that is a ranged hook on the stop
 * cell alone, armed only during invoke(); everywhere else no
 * code hook runs.  Profiling (2026-12-05) showed the
 * full-range Python callback cost ~20x the emulation itself.
 *
 * The library does not link libunicorn: the Python side loads
 * the libunicorn bundled with the unicorn package with
 * RTLD_GLOBAL first, and the uc_* symbols resolve from it.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

#include "../core/pc98_gfx.h"

#define BANK_SIZE 32768
#define N_BANKS 8
#define MEM_SIZE 0x100000
#define PLOT_ADDR 0xF491C /* F320:171C, the plot store */
#define BUDGET_DEFAULT 20000000u

static const int ALL_REGS[] = {
    UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX,
    UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP, UC_X86_REG_SP,
    UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS,
    UC_X86_REG_IP, UC_X86_REG_EFLAGS
};
#define N_ALL_REGS (sizeof(ALL_REGS) / sizeof(ALL_REGS[0]))

/* ---- FD stub (media == NULL configuration) ------------------ */
typedef struct {
    int has_cmd;
    uint8_t cmd;
    uint8_t params[8];
    int nparams;
    int need;
    uint8_t result[8];
    int res_len, res_pos;
    int seek_done;
} fd_stub;

static void fd_reset(fd_stub *f)
{
    f->has_cmd = 0;
    f->nparams = 0;
    f->need = 0;
    f->res_len = 0;
    f->res_pos = 0;
    f->seek_done = 0;
}

static int fd_need(uint8_t cmd)
{
    switch (cmd) {
    case 0x03: return 2;
    case 0x07: return 1;
    case 0x0F: return 2;
    case 0x08: return 0;
    case 0x0A: return 1;
    case 0x4A: return 1;
    case 0x06: return 8;
    case 0x46: return 8;
    default: return 0;
    }
}

static void fd_set_result(fd_stub *f, const uint8_t *bytes, int n)
{
    memcpy(f->result, bytes, (size_t)n);
    f->res_len = n;
    f->res_pos = 0;
}

static void fd_execute(fd_stub *f, uint8_t cmd)
{
    static const uint8_t err_result[7] = {0x40, 0x01, 0, 0, 0, 0, 0};
    switch (cmd) {
    case 0x03: /* SPECIFY: accept */
        break;
    case 0x07: case 0x0F: /* RECALIBRATE / SEEK */
        f->seek_done = 1;
        break;
    case 0x0A: case 0x4A: /* READ ID, no media */
        fd_set_result(f, err_result, 7);
        break;
    case 0x06: case 0x46: /* READ, no media */
        fd_set_result(f, err_result, 7);
        break;
    default: /* anything else: accepted, no result */
        break;
    }
}

static void fd_write_data(fd_stub *f, uint8_t byte)
{
    static const uint8_t sense_result[2] = {0x20, 0x00};
    if (!f->has_cmd) {
        f->cmd = byte;
        f->has_cmd = 1;
        f->nparams = 0;
        f->need = fd_need(byte);
        if (byte == 0x08) { /* SENSE INTERRUPT completes at once */
            fd_set_result(f, sense_result, 2);
            f->has_cmd = 0;
        } else if (f->need == 0) {
            f->has_cmd = 0;
        }
        return;
    }
    if (f->nparams < 8)
        f->params[f->nparams] = byte;
    f->nparams++;
    if (f->nparams < f->need)
        return;
    f->has_cmd = 0;
    fd_execute(f, f->cmd);
}

static uint8_t fd_read_data(fd_stub *f)
{
    /* data_out is always empty with no media (only the READ
     * path fills it, and that path needs media). */
    if (f->res_pos < f->res_len)
        return f->result[f->res_pos++];
    return 0xFF;
}

/* ---- session ------------------------------------------------ */
typedef struct {
    uc_engine *uc;
    uint8_t banks[N_BANKS][BANK_SIZE];
    int window;
    uint32_t p60; /* GenuineMachine VSYNC toggle counter */
    uint8_t kbd_rx[8192];
    size_t kbd_head, kbd_len;
    fd_stub fd;
    int stop_armed;
    uint32_t stop_addr;
    int plot_enabled;
    uint32_t *plot; /* (dx, cx, al) triples */
    size_t plot_len, plot_cap;
    uint32_t *port_log; /* (port << 16) | value, every OUT */
    size_t port_log_len, port_log_cap;
    uint64_t err_count;
    uint64_t emu_calls;
    uint8_t *tape; /* bench cassette stream; NULL = not attached */
    size_t tape_len, tape_pos;
    uint8_t *com_rx;
    size_t com_rx_len, com_rx_pos;
    uint8_t *com_tx;
    size_t com_tx_len, com_tx_cap;
    uint8_t com_cmd;
    int trace_gfx;
    int force_80col;
    void *gfx;
    /* Text GDC state (ports 60h/62h) */
    uint8_t tgdc_cmd;
    uint8_t tgdc_param_cnt;
    uint8_t tgdc_pram[16];
} gr_session;

static uint64_t reg_read(gr_session *s, int reg)
{
    uint64_t v = 0;
    uc_reg_read(s->uc, reg, &v);
    return v;
}

static void reg_write(gr_session *s, int reg, uint64_t v)
{
    uc_reg_write(s->uc, reg, &v);
}

static uint16_t mem16(gr_session *s, uint32_t addr)
{
    uint16_t v = 0;
    uc_mem_read(s->uc, addr, &v, 2);
    return v;
}

/* Graphics hardware is shared via ../core/pc98_gfx.h */

/* ---- ports (Machine.port_in / port_out + GenuineMachine) ---- */
static uint8_t kbd_pop(gr_session *s)
{
    uint8_t b;
    if (!s->kbd_len)
        return 0;
    b = s->kbd_rx[s->kbd_head];
    s->kbd_head = (s->kbd_head + 1) % sizeof(s->kbd_rx);
    s->kbd_len--;
    return b;
}

static void kbd_push(gr_session *s, uint8_t b)
{
    size_t tail;
    if (s->kbd_len >= sizeof(s->kbd_rx))
        return;
    tail = (s->kbd_head + s->kbd_len) % sizeof(s->kbd_rx);
    s->kbd_rx[tail] = b;
    s->kbd_len++;
}

static void set_window(gr_session *s, int bank)
{
    s->window = bank;
    uc_mem_write(s->uc, 0xF8000, s->banks[bank], BANK_SIZE);
    uc_ctl_remove_cache(s->uc, 0xF8000, 0x100000);
}

static uint8_t port_in(gr_session *s, uint32_t port)
{
    switch (port) {
    case 0x60: case 0xA0: { /* GenuineMachine: toggling VSYNC */
        uint8_t val = 0x04; /* FIFO empty */
        s->p60++;
        if ((s->p60 / 64) % 2 == 0)
            val |= 0x20;
        return val;
    }
    case 0x62: return 0x00;
    case 0xA2: return 0x00;
    case 0x43: {
        uint8_t val = 0x85; /* TXRDY | TXEMPTY | DSR */
        if (s->kbd_len)
            val |= 0x02; /* RXRDY */
        return val;
    }
    case 0x41: return kbd_pop(s);
    case 0x31: return 0xF3; /* DIP SW1: SW1-3/4 ON (80-col, 25-line), BASIC mode */
    case 0x32:
        return (uint8_t)(0x85u | ((s->com_rx && s->com_rx_pos < s->com_rx_len) ? 0x02u : 0x00u));
    case 0x30:
        if (s->com_rx && s->com_rx_pos < s->com_rx_len)
            return s->com_rx[s->com_rx_pos++];
        return 0x00;
    case 0x33:
        return 0x00; /* ~CD=0, ~CS=0, ~DSR=0: online */
    case 0x91:
        if (s->tape && s->tape_pos < s->tape_len)
            return s->tape[s->tape_pos++];
        return 0x00;
    case 0x93:
        return (uint8_t)(0x05u | ((s->tape && s->tape_pos < s->tape_len) ? 0x02u : 0x00u));
    case 0x90: /* FD MSR (data_out always empty, see fd_read_data) */
        return (s->fd.res_pos < s->fd.res_len) ? 0xD0 : 0x80;
    case 0x92: return fd_read_data(&s->fd);
    case 0x94: return 0x44; /* FD status, no media READY bit */
    case 0xBE: return 0xFC;
    default: return 0xFF;
    }
}

static void port_log_push(gr_session *s, uint32_t port, uint32_t value)
{
    if (s->port_log_len == s->port_log_cap) {
        size_t ncap = s->port_log_cap ? s->port_log_cap * 2 : 1024;
        uint32_t *p = realloc(s->port_log, ncap * sizeof(uint32_t));
        if (!p)
            return;
        s->port_log = p;
        s->port_log_cap = ncap;
    }
    s->port_log[s->port_log_len++] = (port << 16) | (value & 0xFFFFu);
}

static void port_out(gr_session *s, uint32_t port, uint32_t value)
{
    port_log_push(s, port, value);
    switch (port) {
    case 0x43D:
        if (value == 0x02 || value == 0x12)
            set_window(s, 7);
        else if (value == 0x00 || value == 0x10 || value == 0x18)
            set_window(s, 4);
        break;
    case 0x43F:
        if ((value & 0xF0) == 0xE0)
            set_window(s, (value >> 1) & 7);
        break;
    case 0x30:
        if (s->com_tx_len == s->com_tx_cap) {
            size_t ncap = s->com_tx_cap ? s->com_tx_cap * 2 : 4096;
            uint8_t *p = realloc(s->com_tx, ncap);
            if (p) {
                s->com_tx = p;
                s->com_tx_cap = ncap;
            }
        }
        if (s->com_tx_len < s->com_tx_cap)
            s->com_tx[s->com_tx_len++] = (uint8_t)value;
        break;
    case 0x32:
        s->com_cmd = (uint8_t)value;
        break;
    case 0x35:
        break;
    case 0x91: /* CMT transmit: captured by the Python stub, unused here */
    case 0x95: /* CMT latch lo */
    case 0x97: /* CMT latch hi */
        break;
    case 0x92:
        fd_write_data(&s->fd, (uint8_t)value);
        break;
    case 0x94:
        if (!(value & 0x80))
            fd_reset(&s->fd);
        break;
    case 0x60:
        if ((s->tgdc_cmd & 0xF0u) == 0x70u) {
            uint8_t idx = (uint8_t)((s->tgdc_cmd & 0x0Fu) + s->tgdc_param_cnt);
            s->tgdc_pram[idx & 0x0Fu] = (uint8_t)value;
        }
        s->tgdc_param_cnt++;
        break;
    case 0x62:
        s->tgdc_cmd = (uint8_t)value;
        s->tgdc_param_cnt = 0;
        break;
    case 0x68:
    case 0x6A:
    case 0x7C:
    case 0x7E:
    case 0xA0:
    case 0xA2:
    case 0xA4:
    case 0xA6:
    case 0xA8:
    case 0xAA:
    case 0xAC:
    case 0xAE:
        gfx_port_out(s->gfx, port, value);
        break;
    default:
        if (s->trace_gfx && ((port >= 0x60 && port <= 0x6F) || (port >= 0x7C && port <= 0x7F) || (port >= 0xA0 && port <= 0xAF))) {
            fprintf(stderr, "OUT 0x%02X <- 0x%02X\n", port, value & 0xFF);
        }
        break;
    }
}

/* ---- hooks -------------------------------------------------- */
static uint64_t cb_in(uc_engine *uc, uint32_t port, int size,
                      void *user_data)
{
    gr_session *s = user_data;
    uint32_t val = port_in(s, port);
    (void)uc;
    return val & (size == 1 ? 0xFFu : 0xFFFFu);
}

static void cb_out(uc_engine *uc, uint32_t port, int size,
                   uint32_t value, void *user_data)
{
    gr_session *s = user_data;
    (void)uc;
    port_out(s, port, value & (size == 1 ? 0xFFu : 0xFFFFu));
}

/* ---- bench cassette service (INT 1Ah cassette group) -------- */
/* The VX-era genuine BIOS contains no cassette driver: its
 * INT 1Ah handler answers the cassette group (AH bit 4 clear)
 * from a ROM stub that reports AH=02h (not ready) for receive,
 * so the genuine interpreter's LOAD "CAS1:" retries forever.
 * When a tape stream is attached (gr_set_tape), the bench
 * serves the group itself, honouring the contract measured
 * from the interpreter's own driver code (investigation
 * 2026-12-05, rig-cmt-loading-investigation.md SS2):
 *   AH=01h close          -> AH=00h
 *   AH=02h open receive   -> AH=00h, stream rewound
 *                            (AL: 80h = CAS1:, 00h = CAS2:)
 *   AH=03h open transmit  -> AH=00h
 *   AH=04h transmit byte  -> AH=00h (byte accepted, discarded)
 *   AH=05h receive byte   -> AH=00h + AL = byte; AH=02h when
 *                            the stream is exhausted (not
 *                            ready -- the interpreter retries)
 * Serving a call means NOT dispatching through the IVT: the
 * hook returns with AX set and execution continues after the
 * INT instruction, exactly as the investigation's Python-side
 * service did.  All other INT 1Ah functions, and every call
 * with no tape attached, dispatch normally. */
static int cmt_serve(gr_session *s, uint32_t intno)
{
    uint16_t ax;
    uint8_t ah, al;
    if (intno != 0x1A || !s->tape || s->force_80col)
        return 0;
    ax = (uint16_t)reg_read(s, UC_X86_REG_AX);
    ah = (uint8_t)(ax >> 8);
    al = (uint8_t)ax;
    if (ah < 1 || ah > 5)
        return 0;
    switch (ah) {
    case 2: /* open receive: rewind */
        s->tape_pos = 0;
        reg_write(s, UC_X86_REG_AX, al);
        break;
    case 5: /* receive byte */
        if (s->tape_pos < s->tape_len)
            reg_write(s, UC_X86_REG_AX, s->tape[s->tape_pos++]);
        else
            reg_write(s, UC_X86_REG_AX, 0x0200);
        break;
    default: /* 1 close, 3 open transmit, 4 transmit byte */
        reg_write(s, UC_X86_REG_AX, al);
        break;
    }
    return 1;
}

static int com_serve(gr_session *s, uint32_t intno)
{
    uint16_t ax;
    uint8_t ah, al;
    if (intno != 0x19)
        return 0;
    ax = (uint16_t)reg_read(s, UC_X86_REG_AX);
    ah = (uint8_t)(ax >> 8);
    al = (uint8_t)ax;
    switch (ah) {
    case 0x03: /* transmit byte */
        if (s->com_tx_len == s->com_tx_cap) {
            size_t ncap = s->com_tx_cap ? s->com_tx_cap * 2 : 4096;
            uint8_t *p = realloc(s->com_tx, ncap);
            if (p) {
                s->com_tx = p;
                s->com_tx_cap = ncap;
            }
        }
        if (s->com_tx_len < s->com_tx_cap)
            s->com_tx[s->com_tx_len++] = al;
        reg_write(s, UC_X86_REG_AX, al);
        break;
    case 0x04: /* receive byte: AH=00h, CH=byte (and AL=byte) */
        if (s->com_rx && s->com_rx_pos < s->com_rx_len) {
            uint8_t b = s->com_rx[s->com_rx_pos++];
            reg_write(s, UC_X86_REG_AX, b);
            reg_write(s, UC_X86_REG_CX, (uint16_t)b << 8);
        } else {
            reg_write(s, UC_X86_REG_AX, 0x0300);
        }
        break;
    case 0x06: /* status: CH = 8251 status (DSR|TxEMPTY|TxRDY), AL = 0x85 */
        reg_write(s, UC_X86_REG_AX, 0x0085);
        reg_write(s, UC_X86_REG_CX, 0x8500);
        break;
    default:
        reg_write(s, UC_X86_REG_AX, al);
        break;
    }
    return 1;
}

static void cb_intr(uc_engine *uc, uint32_t intno, void *user_data)
{
    /* Mirror of Machine._intr_hook: Unicorn does not dispatch
     * real-mode software interrupts, so emulate the IVT
     * dispatch (push FLAGS/CS/IP, clear IF/TF, jump through
     * the vector; the handler's iret runs natively). */
    gr_session *s = user_data;
    if (cmt_serve(s, intno) || com_serve(s, intno))
        return;
    uint16_t ss = (uint16_t)reg_read(s, UC_X86_REG_SS);
    uint16_t sp = (uint16_t)reg_read(s, UC_X86_REG_SP);
    uint16_t off, seg;
    (void)uc;
    off = mem16(s, 4 * intno);
    seg = mem16(s, 4 * intno + 2);
    if (seg == 0 && off == 0)
        return;
    sp = (uint16_t)(sp - 2);
    {
        uint16_t v = (uint16_t)reg_read(s, UC_X86_REG_EFLAGS);
        uc_mem_write(s->uc, (uint64_t)ss * 16 + sp, &v, 2);
    }
    sp = (uint16_t)(sp - 2);
    {
        uint16_t v = (uint16_t)reg_read(s, UC_X86_REG_CS);
        uc_mem_write(s->uc, (uint64_t)ss * 16 + sp, &v, 2);
    }
    sp = (uint16_t)(sp - 2);
    {
        uint16_t v = (uint16_t)reg_read(s, UC_X86_REG_IP);
        uc_mem_write(s->uc, (uint64_t)ss * 16 + sp, &v, 2);
    }
    reg_write(s, UC_X86_REG_SP, sp);
    reg_write(s, UC_X86_REG_EFLAGS,
              reg_read(s, UC_X86_REG_EFLAGS) & ~(uint64_t)0x300);
    reg_write(s, UC_X86_REG_CS, seg);
    reg_write(s, UC_X86_REG_IP, off);
}

static void cb_stop(uc_engine *uc, uint64_t address, uint32_t size,
                    void *user_data)
{
    gr_session *s = user_data;
    (void)size;
    if (s->stop_armed && address == s->stop_addr)
        uc_emu_stop(uc);
}

static void cb_plot(uc_engine *uc, uint64_t address, uint32_t size,
                    void *user_data)
{
    gr_session *s = user_data;
    (void)uc;
    (void)address;
    (void)size;
    if (!s->plot_enabled)
        return;
    if (s->plot_len == s->plot_cap) {
        size_t ncap = s->plot_cap ? s->plot_cap * 2 : 4096;
        uint32_t *np = realloc(s->plot, ncap * 3 * sizeof(uint32_t));
        if (!np)
            return;
        s->plot = np;
        s->plot_cap = ncap;
    }
    s->plot[s->plot_len * 3 + 0] =
        (uint32_t)reg_read(s, UC_X86_REG_DX);
    s->plot[s->plot_len * 3 + 1] =
        (uint32_t)reg_read(s, UC_X86_REG_CX);
    s->plot[s->plot_len * 3 + 2] =
        (uint32_t)(reg_read(s, UC_X86_REG_AX) & 0xFF);
    s->plot_len++;
}

/* ---- execution primitives (Machine.run / invoke, GenuineRun) - */
static void run_raw(gr_session *s, uint16_t cs, uint32_t ip,
                    uint32_t budget)
{
    uc_err err;
    reg_write(s, UC_X86_REG_CS, cs);
    reg_write(s, UC_X86_REG_IP, ip);
    s->emu_calls++;
    err = uc_emu_start(s->uc, (uint64_t)cs * 16 + ip, 0, 0, budget);
    if (err != UC_ERR_OK)
        s->err_count++;
}

static void invoke(gr_session *s, uint16_t seg, uint16_t off,
                   uint32_t budget)
{
    /* Use the interrupted guest's stack, as a hardware interrupt does.
       A fixed scratch stack or return byte can overlap live guest RAM. */
    uint16_t ss = (uint16_t)reg_read(s, UC_X86_REG_SS);
    uint16_t sp = (uint16_t)reg_read(s, UC_X86_REG_SP);
    uint16_t cs = (uint16_t)reg_read(s, UC_X86_REG_CS);
    uint16_t ip = (uint16_t)reg_read(s, UC_X86_REG_IP);
    uint16_t flags = (uint16_t)reg_read(s, UC_X86_REG_EFLAGS);
    uint16_t frame_sp = (uint16_t)(sp - 6u);
    uint8_t stack[6];
    uc_hook stop_hook;
    unsigned int i;
    stack[0] = (uint8_t)ip; stack[1] = (uint8_t)(ip >> 8);
    stack[2] = (uint8_t)cs; stack[3] = (uint8_t)(cs >> 8);
    stack[4] = (uint8_t)flags; stack[5] = (uint8_t)(flags >> 8);
    for (i = 0; i < sizeof(stack); ++i)
        uc_mem_write(s->uc, (uint64_t)ss * 16 + (uint16_t)(frame_sp + i),
                     &stack[i], 1);
    reg_write(s, UC_X86_REG_SP, frame_sp);
    reg_write(s, UC_X86_REG_EFLAGS, flags & (uint16_t)~0x0300u);
    s->stop_addr = (uint32_t)cs * 16u + ip;
    if (uc_hook_add(s->uc, &stop_hook, UC_HOOK_CODE, (void *)cb_stop, s,
                    s->stop_addr, s->stop_addr) != UC_ERR_OK)
        return;
    s->stop_armed = 1;
    run_raw(s, seg, off, budget);
    s->stop_armed = 0;
    uc_hook_del(s->uc, stop_hook);
}

static void save_regs(gr_session *s, uint64_t *saved)
{
    size_t i;
    for (i = 0; i < N_ALL_REGS; i++)
        saved[i] = reg_read(s, ALL_REGS[i]);
}

static void restore_regs(gr_session *s, const uint64_t *saved)
{
    size_t i;
    for (i = 0; i < N_ALL_REGS; i++)
        reg_write(s, ALL_REGS[i], saved[i]);
}

static void deliver_irq(gr_session *s, uint32_t vec)
{
    uint16_t off, seg;
    uint64_t saved[N_ALL_REGS];
    if (!(reg_read(s, UC_X86_REG_EFLAGS) & 0x200))
        return;
    off = mem16(s, 4 * vec);
    seg = mem16(s, 4 * vec + 2);
    if (seg == 0)
        return;
    save_regs(s, saved);
    invoke(s, seg, off, 200000);
    restore_regs(s, saved);
}

static void deliver_make(gr_session *s, uint8_t make)
{
    kbd_push(s, make);
    deliver_irq(s, 0x09);
}

static void do_slice(gr_session *s, uint32_t budget)
{
    uint16_t cs;
    uint32_t ip;
    uint8_t b = 0;
    deliver_irq(s, 0x08);
    deliver_irq(s, 0x0A);
    if (s->kbd_len)
        deliver_irq(s, 0x09);
    if (s->com_rx && s->com_rx_pos < s->com_rx_len && (s->com_cmd & 0x04u))
        deliver_irq(s, 0x0C);
    cs = (uint16_t)reg_read(s, UC_X86_REG_CS);
    ip = (uint32_t)reg_read(s, UC_X86_REG_IP);
    uc_mem_read(s->uc, (uint64_t)cs * 16 + ip, &b, 1);
    if (b == 0xF4) /* HLT: step past */
        ip += 1;
    run_raw(s, cs, ip, budget);
}

/* ---- screen decode (GenuineRun._screen_rows / logical_lines) - */
/* Writes the decoded screen_text into buf (NUL-terminated),
 * returns its length.  buf must hold at least 4096 bytes. */
static uint32_t screen_text(gr_session *s, char *buf)
{
    uint8_t raw[0x4000];
    int wide = !s->force_80col && (mem16(s, 0xA74) & 2) == 0;
    char lines[50][41];
    int nlines = 0;
    uint32_t out = 0;
    int r, c, i;
    uc_mem_read(s->uc, 0xA0000, raw, 0x4000);
    for (r = 0; r < 25; r++) {
        char row[81];
        int skip = 0;
        for (c = 0; c < 80; c++) {
            uint32_t off = (uint32_t)(r * 160 + c * 2)
                * (wide ? 2u : 1u);
            uint8_t b = off < 0x4000 ? raw[off] : 0;
            row[c] = (b >= 32 && b < 127) ? (char)b : ' ';
        }
        row[80] = '\0';
        if (strstr(row, "load \"") || strstr(row, "save \""))
            skip = 1; /* function-key guide row */
        if (skip)
            continue;
        for (i = 0; i < 2; i++) {
            int len = 40;
            while (len > 0 && row[i * 40 + len - 1] == ' ')
                len--;
            memcpy(lines[nlines], row + i * 40, (size_t)len);
            lines[nlines][len] = '\0';
            nlines++;
        }
    }
    while (nlines > 0 && lines[nlines - 1][0] == '\0')
        nlines--;
    for (i = 0; i < nlines; i++) {
        size_t len;
        if (i)
            buf[out++] = '\n';
        len = strlen(lines[i]);
        memcpy(buf + out, lines[i], len);
        out += (uint32_t)len;
    }
    buf[out] = '\0';
    return out;
}

/* ---- public API ---------------------------------------------- */
/* banks: 8 * 32768 bytes in bank order 0..7.
 * writes: records {u32 addr, u32 len, bytes[len]} terminated
 * by addr == 0xFFFFFFFF (the IVT image and the published
 * post-POST work-area cells). */
static uint8_t s_hole_page[0x1000];
static bool cb_unmapped(uc_engine *uc, uc_mem_type type, uint64_t addr,
                        int size, int64_t value, void *user)
{
    (void)type; (void)size; (void)value; (void)user;
    if (addr >= 0x100000ull && addr < 0x10000000ull) {
        uint64_t page = addr & ~0xFFFull;
        memset(s_hole_page, 0xFF, sizeof(s_hole_page));
        uc_mem_map_ptr(uc, page, 0x1000, UC_PROT_ALL, s_hole_page);
        return true;
    }
    return false;
}

void *gr_create(const uint8_t *banks, const uint8_t *writes,
                uint32_t writes_len)
{
    gr_session *s = calloc(1, sizeof(*s));
    uc_hook hh;
    const uint8_t *p = writes;
    const uint8_t *end = writes + writes_len;
    if (!s)
        return NULL;
    memcpy(s->banks, banks, N_BANKS * BANK_SIZE);
    fd_reset(&s->fd);
    if (uc_open(UC_ARCH_X86, UC_MODE_16, &s->uc) != UC_ERR_OK) {
        free(s);
        return NULL;
    }
    uc_mem_map(s->uc, 0, MEM_SIZE, UC_PROT_ALL);
    uc_mem_write(s->uc, 0xE8000,
                 banks + 5 * BANK_SIZE, 3 * BANK_SIZE);
    s->window = 7;
    uc_mem_write(s->uc, 0xF8000, s->banks[7], BANK_SIZE);
    s->gfx = gfx_create();
    if (s->gfx)
        gfx_attach(s->gfx, s->uc, 0);
    uc_hook_add(s->uc, &hh, UC_HOOK_INSN, (void *)cb_in, s, 1, 0,
                UC_X86_INS_IN);
    uc_hook_add(s->uc, &hh, UC_HOOK_INSN, (void *)cb_out, s, 1, 0,
                UC_X86_INS_OUT);
    uc_hook_add(s->uc, &hh, UC_HOOK_INTR, (void *)cb_intr, s, 1, 0);
    uc_hook_add(s->uc, &hh, UC_HOOK_CODE, (void *)cb_plot, s,
                PLOT_ADDR, PLOT_ADDR);
    uc_hook_add(s->uc, &hh, UC_HOOK_MEM_UNMAPPED, (void *)cb_unmapped, s,
                0x100000ull, 0xFFFFFFFFull);
    while (p + 8 <= end) {
        uint32_t addr, len;
        memcpy(&addr, p, 4);
        memcpy(&len, p + 4, 4);
        p += 8;
        if (addr == 0xFFFFFFFFu)
            break;
        if (p + len > end)
            break;
        uc_mem_write(s->uc, addr, p, len);
        p += len;
    }
    return s;
}

void gr_destroy(void *vs)
{
    gr_session *s = vs;
    if (!s)
        return;
    uc_close(s->uc);
    if (s->gfx)
        gfx_destroy(s->gfx);
    free(s->plot);
    free(s->port_log);
    free(s->tape);
    free(s);
}

void gr_set_window(void *vs, int bank)
{
    set_window((gr_session *)vs, bank);
}

/* GenuineRun.boot's register setup: DS = SS = 0060h, SP = F000h. */
void gr_boot_regs(void *vs)
{
    gr_session *s = vs;
    reg_write(s, UC_X86_REG_DS, 0x0060);
    reg_write(s, UC_X86_REG_SS, 0x0060);
    reg_write(s, UC_X86_REG_SP, 0xF000);
}

void gr_run_at(void *vs, uint32_t cs, uint32_t ip, uint32_t budget)
{
    run_raw(vs, (uint16_t)cs, ip, budget);
}

void gr_slice(void *vs, uint32_t budget)
{
    do_slice(vs, budget);
}

void gr_idle(void *vs, uint32_t slices)
{
    gr_session *s = vs;
    uint32_t i;
    for (i = 0; i < slices; i++)
        do_slice(s, 60000);
}

int gr_wait_screen(void *vs, const char *needle, uint32_t cap)
{
    gr_session *s = vs;
    char buf[4096];
    uint32_t i;
    for (i = 0; i < cap; i++) {
        screen_text(s, buf);
        if (strstr(buf, needle))
            return 1;
        do_slice(s, 60000);
    }
    screen_text(s, buf);
    return strstr(buf, needle) ? 1 : 0;
}

int gr_wait_stable(void *vs, uint32_t cap)
{
    gr_session *s = vs;
    char buf[4096], prev[4096];
    int have_prev = 0;
    int stable = 0;
    uint32_t i;
    for (i = 0; i < cap; i++) {
        screen_text(s, buf);
        if (have_prev && strcmp(buf, prev) == 0) {
            stable++;
            if (stable >= 15)
                return 1;
        } else {
            stable = 0;
            memcpy(prev, buf, strlen(buf) + 1);
            have_prev = 1;
        }
        do_slice(s, 60000);
    }
    return 0;
}

uint32_t gr_screen_text(void *vs, char *out, uint32_t cap)
{
    gr_session *s = vs;
    uint32_t len = screen_text(s, out);
    (void)cap;
    return len;
}

void gr_type_makes(void *vs, const uint8_t *makes, uint32_t n,
                   uint32_t gap)
{
    gr_session *s = vs;
    uint32_t i, j;
    for (i = 0; i < n; i++) {
        deliver_make(s, makes[i]);
        for (j = 0; j < gap; j++)
            do_slice(s, 60000);
    }
}

/* Mirror of GenuineRun.run_program's drive: enable plot
 * capture, type the RUN makes (idle(2) after each), deliver
 * the CR make, reset the capture, then slice at budget 3000
 * until the screen is stable for 30 consecutive polls (cap
 * 6000).  Returns the number of plot triples recorded; copy
 * them out with gr_plot_copy. */
uint32_t gr_run_capture(void *vs, const uint8_t *run_makes,
                        uint32_t n_run, uint8_t cr_make)
{
    gr_session *s = vs;
    char buf[4096], prev[4096];
    int have_prev = 0;
    int stable = 0;
    uint32_t i;
    s->plot_len = 0;
    s->plot_enabled = 1;
    for (i = 0; i < n_run; i++) {
        uint32_t j;
        deliver_make(s, run_makes[i]);
        for (j = 0; j < 2; j++)
            do_slice(s, 60000);
    }
    deliver_make(s, cr_make);
    s->plot_len = 0;
    for (i = 0; i < 6000; i++) {
        do_slice(s, 3000);
        screen_text(s, buf);
        if (have_prev && strcmp(buf, prev) == 0) {
            stable++;
            if (stable >= 30)
                break;
        } else {
            stable = 0;
            memcpy(prev, buf, strlen(buf) + 1);
            have_prev = 1;
        }
    }
    s->plot_enabled = 0;
    return (uint32_t)s->plot_len;
}

void gr_plot_copy(void *vs, uint32_t *out, uint32_t max_triples)
{
    gr_session *s = vs;
    size_t n = s->plot_len < max_triples ? s->plot_len : max_triples;
    memcpy(out, s->plot, n * 3 * sizeof(uint32_t));
}

/* The benchmark may draw for a long time without touching text VRAM.
 * Wait for its final PRINT and the following prompt, within the slice budget. */
int gr_run_until(void *vs, uint8_t cr_make, const char *marker,
                 uint32_t max_slices)
{
    gr_session *s = vs;
    char buf[4096], *line, *next;
    uint32_t i;
    deliver_make(s, cr_make);
    for (i = 0; i < max_slices; i++) {
        int printed = 0;
        do_slice(s, 60000);
        screen_text(s, buf);
        for (line = buf; line; line = next) {
            next = strchr(line, '\n');
            if (next)
                *next++ = '\0';
            if (strcmp(line, marker) == 0)
                printed = 1;
            if (printed && strcmp(line, "Ok") == 0)
                return 1;
        }
    }
    return 0;
}

/* Local comparison harness profiler. The caller maps BASIC record offsets
 * to phase indices and supplies the address of its current-record pointer. */
struct profile_state {
    const uint8_t *phases;
    uint64_t *counts;
    unsigned phase;
};

static void profile_line(uc_engine *uc, uc_mem_type type, uint64_t addr,
                         int size, int64_t value, void *opaque)
{
    struct profile_state *p = opaque;
    (void)uc; (void)type; (void)addr; (void)size;
    p->phase = p->phases[(uint16_t)value];
}

static void profile_instruction(uc_engine *uc, uint64_t addr, uint32_t size,
                                void *opaque)
{
    struct profile_state *p = opaque;
    (void)uc; (void)addr; (void)size;
    p->counts[p->phase]++;
}

int gr_profile_run(uc_engine *uc, uint64_t start, uint64_t end, size_t budget,
                   uint64_t record_pointer, const uint8_t *phases,
                   uint64_t *counts)
{
    struct profile_state p = { phases, counts, 0 };
    uc_hook line_hook, code_hook;
    uc_err err = uc_hook_add(uc, &line_hook, UC_HOOK_MEM_WRITE,
                             (void *)profile_line, &p,
                             record_pointer, record_pointer);
    if (err)
        return err;
    err = uc_hook_add(uc, &code_hook, UC_HOOK_CODE,
                      (void *)profile_instruction, &p, 1, 0);
    if (!err) {
        err = uc_emu_start(uc, start, end, 0, budget);
        uc_hook_del(uc, code_hook);
    }
    uc_hook_del(uc, line_hook);
    return err;
}

/* Attach a cassette byte stream for the bench INT 1Ah
 * service (see cmt_serve).  The bytes are copied; passing
 * len == 0 detaches the stream. */
void gr_set_tape(void *vs, const uint8_t *bytes, uint32_t len)
{
    gr_session *s = vs;
    free(s->tape);
    s->tape = NULL;
    s->tape_len = 0;
    s->tape_pos = 0;
    if (len) {
        s->tape = malloc(len);
        if (!s->tape)
            return;
        memcpy(s->tape, bytes, len);
        s->tape_len = len;
    }
}

uint32_t gr_tape_pos(void *vs)
{
    return (uint32_t)((gr_session *)vs)->tape_pos;
}

/* Raw guest-memory access for the Python side (load readback
 * verification and the end-pointer compensation). */
void gr_mem_read(void *vs, uint32_t addr, uint8_t *out,
                 uint32_t len)
{
    uc_mem_read(((gr_session *)vs)->uc, addr, out, len);
}

void gr_mem_write(void *vs, uint32_t addr, const uint8_t *bytes,
                  uint32_t len)
{
    uc_mem_write(((gr_session *)vs)->uc, addr, bytes, len);
}

uint64_t gr_err_count(void *vs)
{
    return ((gr_session *)vs)->err_count;
}

/* OUT log for the BASIC regression cases' port_expect checks:
 * one entry per OUT as (port << 16) | value. */
uint32_t gr_port_log_count(void *vs)
{
    return (uint32_t)((gr_session *)vs)->port_log_len;
}

uint32_t gr_port_log_copy(void *vs, uint32_t *out, uint32_t cap)
{
    gr_session *s = vs;
    uint32_t n = (uint32_t)s->port_log_len;
    if (out && cap) {
        uint32_t cp = n < cap ? n : cap;
        memcpy(out, s->port_log, (size_t)cp * sizeof(uint32_t));
    }
    return n;
}

void gr_set_com_rx(void *vs, const uint8_t *bytes, uint32_t len)
{
    gr_session *s = vs;
    free(s->com_rx);
    s->com_rx = NULL;
    s->com_rx_len = 0;
    s->com_rx_pos = 0;
    if (len) {
        s->com_rx = malloc(len);
        if (!s->com_rx)
            return;
        memcpy(s->com_rx, bytes, len);
        s->com_rx_len = len;
    }
}

uint32_t gr_get_com_tx(void *vs, uint8_t *out, uint32_t cap)
{
    gr_session *s = vs;
    uint32_t n = (uint32_t)s->com_tx_len;
    if (out && cap > 0) {
        uint32_t cp = n < cap ? n : cap;
        memcpy(out, s->com_tx, cp);
    }
    return n;
}

void gr_clear_com_tx(void *vs)
{
    ((gr_session *)vs)->com_tx_len = 0;
}

uint64_t gr_emu_calls(void *vs)
{
    return ((gr_session *)vs)->emu_calls;
}

void gr_set_trace_gfx(void *vs, int enable)
{
    ((gr_session *)vs)->trace_gfx = enable;
}

void gr_set_80col(void *vs, int enable)
{
    ((gr_session *)vs)->force_80col = enable;
}

uint32_t gr_read_gvram(void *vs, int plane, uint8_t *out, uint32_t cap)
{
    gr_session *s = vs;
    return gfx_plane_read(s->gfx, plane, -1, out, cap);
}

void gr_read_palette(void *vs, uint8_t *out4)
{
    gr_session *s = vs;
    gfx_palette(s->gfx, out4);
}

uint16_t gr_text_start(void *vs)
{
    gr_session *s = vs;
    return (uint16_t)(s->tgdc_pram[0] | ((s->tgdc_pram[1] & 0x1Fu) << 8));
}
