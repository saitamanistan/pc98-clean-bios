/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef MDL_H
#define MDL_H
/* Machine-dependent layer: the ONLY code allowed to touch hardware
   (or, in the harness build, the stub surface).  See spec section 4. */
void mdl_init(void);
void mdl_putc(int c);
void mdl_cls(void);  /* clear the 80x25 text screen and home its cursor */
int  mdl_com_open(void);
void mdl_com_putc(int c);
void mdl_com_close(void);
int  mdl_getkey(void); /* blocking key read: ASCII code of the key */
void mdl_halt(void);   /* never returns */
/* Cassette byte stream (spec/bios/spec-1a-cmt.md): on the
   QEMU path these are the INT 1Ah group; on the harness
   path, a supplied buffer.  rate: 1 = CAS1: (1200 bit/s),
   2 = CAS2: (600 bit/s). */
int  mdl_cmt_open(int rate);  /* 0 = ready, nonzero = error */
int  mdl_cmt_getc(void);      /* byte 0..255, or -1 on error/end */
void mdl_cmt_close(void);
#endif
