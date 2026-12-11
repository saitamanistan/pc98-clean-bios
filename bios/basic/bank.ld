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
  .text : {
    *(.text.head)
    *(.text)
    *(.text.*)
    *(.numeric_*)
    *(.double_*)
    *(.control_scan)
  }
  . = ALIGN(2);
  __rodata_lma = .;
  .rodata 0x2000 : AT(__rodata_lma) { *(.rodata) *(.rodata.*) *(.data) }
  __rodata_vma = ADDR(.rodata);
  __rodata_end = .;
  .bss (NOLOAD) : { __bss_start = .; *(.bss) *(COMMON) __bss_end = .; }
  __paint_workspace = ALIGN(__bss_end, 2);
  __paint_workspace_end = __paint_workspace + 4096;
  /* The runtime stack descends from the top of the 0060 segment:
     the cold start publishes [06ACh]=0xF9FE, sets SP=0xF7FE, and
     the interpreter's stack floor is [06A8h]=0xF3FE.  The resident
     data and workspace must stay clear of that stack; the limit
     below keeps the workspace end 0x3FE under the stack floor.
     Per the ROM size policy (AGENTS.md rule 8) this guards the
     stack only -- it is not a size budget. */
  ASSERT(__paint_workspace_end <= 0xf000,
         "BASIC RAM data and resident workspace overlap the runtime stack")
  __rom_end = LOADADDR(.rodata) + SIZEOF(.rodata);
  ASSERT(__rom_end <= 0x10000,
         "BASIC ROM image exceeds 64 KiB")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
