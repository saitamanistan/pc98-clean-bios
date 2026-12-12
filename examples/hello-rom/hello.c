/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * hello.c -- "HELLO WORLD" expansion ROM sample.
 *
 * A minimal PC-98 expansion (option) ROM, written in C.  Its
 * initialisation entry writes HELLO WORLD into the text RAM;
 * that is the whole payload.  The point of the sample is the
 * ROM scaffolding around it: copy this directory, replace the
 * payload, and you have the skeleton of your own ROM.
 *
 * The expansion-ROM contract relied on here is summarised in
 * README.md, including which parts are assumptions that the
 * project's specification does not yet pin down.
 *
 * Language policy (see ../../AGENTS.md): C wherever possible;
 * assembly only where the ABI fixes the shape.  The ROM header
 * and the far-call entry/return glue below are exactly that
 * case, so they are written as inline asm; everything else is
 * plain C.
 */

typedef unsigned short u16;

/*
 * ROM header and initialisation entry.
 *
 * Layout at offset 0 of the image:
 *   +0  word  55AAh signature
 *   +2  byte  image size in 512-byte units (4 -> 2048 bytes;
 *             the Makefile pads the image to this size and
 *             refuses to build if the code outgrows it)
 *   +3  the initialisation entry: the BIOS far-calls
 *       segment:0003 during its expansion-ROM scan.
 *
 * The entry glue preserves the caller's DS, points DS at the
 * ROM segment (so the C code can read its own constant data),
 * clears DF (the C ABI expects it clear), calls the C payload,
 * restores DS, and returns far.  The payload runs on the
 * caller's stack segment, so the Makefile builds it with
 * -mno-callee-assume-ss-data-segment: its data is reached
 * through DS, never through SS.
 */
__asm__(
    ".section .romhdr,\"a\"\n\t"
    ".byte 0x55, 0xaa\n\t"
    ".byte 4\n\t"
    ".section .romentry,\"ax\"\n\t"
    ".globl rom_init\n"
    "rom_init:\n\t"
    "pushw %ds\n\t"
    "pushw %cs\n\t"
    "popw %ds\n\t"
    "cld\n\t"
    "call hello_main\n\t"
    "popw %ds\n\t"
    "retf\n\t"
);

void hello_main(void);

/*
 * Text RAM layout (spec/memory-map.md section 3): one word per
 * character cell -- the character code word at A0000h + 2n and
 * the attribute word at A2000h + 2n.
 */
#define TEXT_CODE_SEG 0xA000
#define TEXT_ATTR_SEG 0xA200

/* The normal-text attribute byte this project's firmware
 * uses: the in-tree BASIC writes E1h, and the memory-switch
 * published copy interleaves E1h on its attribute side. */
#define TEXT_ATTR 0xE1

static const char message[] = "HELLO WORLD";

void hello_main(void)
{
    volatile u16 __far *code =
        (volatile u16 __far *)((unsigned long)TEXT_CODE_SEG << 16);
    volatile u16 __far *attr =
        (volatile u16 __far *)((unsigned long)TEXT_ATTR_SEG << 16);
    unsigned int i;

    for (i = 0; message[i] != '\0'; i++) {
        code[i] = (u16)(unsigned char)message[i];
        attr[i] = (u16)TEXT_ATTR;
    }
}
