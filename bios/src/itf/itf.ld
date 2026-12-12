/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * itf.ld -- flat link of the ITF at bank offset 4000h: the
 * image executes from the F8000h window with its entry at
 * F800:4000 (the reset vector pack.py plants at bank offset
 * 7FF0h far-jumps there).  Read-only data follows the code
 * in the same flat image; there is no writable image data
 * (all state lives in the work area).  The image must end
 * before the reset vector at 7FF0h. */
ENTRY(itf_entry)
SECTIONS {
  . = 0x4000;
  .text : {
    *(.text.entry)
    *(.text)
  }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) *(.data) *(.data.*) }
  __rom_end = .;
  ASSERT(__rom_end <= 0x7FF0,
         "ITF image overruns the reset vector at bank offset 7FF0h")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
