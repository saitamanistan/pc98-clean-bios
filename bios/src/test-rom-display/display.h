/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* test-rom-display -- shared declarations for the M0 size measurement.
 *
 * The saved-register frame layout matches the push order of the
 * INT 18h entry stub in int18.c (ES lowest, AX highest).
 */
#ifndef TEST_ROM_DISPLAY_H
#define TEST_ROM_DISPLAY_H

#include <stdint.h>

struct saved_regs {
    uint16_t es, ds, bp, di, si, dx, cx, bx, ax;
};

/* INT 18h dispatcher (int18.c).  img_seg is the code segment the
 * image executes from; module tables and state are reached through
 * far pointers formed from it, so the handlers never depend on the
 * ambient DS (the toolchain restores DS from SS around far
 * accesses). */
void int18_dispatch(struct saved_regs __far *r, uint16_t img_seg);

#endif
