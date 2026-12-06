/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Optional cold-path segment for BASIC, mapped at F800:4000..7FEF
   inside bank 7 of the 96 KiB BIOS.ROM (see src/pack.py).
   Functions here are called via far calls (__far) from E800h. */
SECTIONS {
  . = 0x4000;
  .text : { *(.text) *(.text.*) }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  ASSERT(. <= 0x7FF0, "basic_cold.bin exceeds F800:4000..7FEF slot")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
