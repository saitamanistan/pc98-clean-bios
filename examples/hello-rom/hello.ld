/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* HELLO WORLD expansion ROM: flat image, offsets are
   CS-relative with the ROM header at offset 0.  The image is
   loaded at a segment boundary in the C0000h-DFFFFh expansion
   window; the initialisation entry is at offset 3, immediately
   after the three-byte header.  There is no startup code: the
   payload must not rely on .data being copied or .bss being
   zeroed (it uses neither). */

SECTIONS {
  . = 0x0000;
  .romhdr   : { *(.romhdr) }
  .romentry : { *(.romentry) }
  .text     : { *(.text) *(.text.*) }
  . = ALIGN(2);
  .rodata   : { *(.rodata) *(.rodata.*) *(.data) }
  .bss      : { __bss_start = .; *(.bss) *(COMMON) __bss_end = .; }
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
