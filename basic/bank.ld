/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC bank: 32 KiB flat image, loaded at segment E800 (offsets are
   CS-relative).  C data lives in segment 0060 (DS=SS): .rodata/.data
   have VMAs in DS space and LMAs in the ROM image; the cold start
   copies them before any C runs.  .bss is zeroed by the cold start.
   The .rodata VMA simply follows .text (the two address spaces are
   numerically distinct but share the flat image); the copy code
   uses __rodata_vma, never a hardcoded offset. */

ENTRY(_start0)
SECTIONS {
  . = 0x0000;
  .text : { *(.text.head) *(.text) }
  . = ALIGN(2);
  __rodata_lma = .;
  .rodata : AT(__rodata_lma) { *(.rodata) *(.rodata.*) *(.data) }
  __rodata_vma = ADDR(.rodata);
  __rodata_end = .;
  .bss : { __bss_start = .; *(.bss) *(COMMON) __bss_end = .; }
  __rom_end = LOADADDR(.rodata) + SIZEOF(.rodata);
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
