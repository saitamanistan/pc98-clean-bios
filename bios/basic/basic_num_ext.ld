/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Banked numeric extension module: a flat image for ROM
   bank 2, executed at segment F800 while the bank is paged
   into the F8000h window (port 043Fh).  The gate is at
   offset 0 -- the resident side calls F800:0000 through
   mdl_bank_call.  Code only: the module is stateless and
   literal-free (all data travels by far pointer in the
   request structs), so it carries no .data/.bss/.rodata.
   The one .bss byte the MBF sources define,
   mbf_overflow_flag, is write-only dead state in this
   image -- exactly as in the bank-7 cold image, whose link
   discarded the same cell -- so it is discarded here too
   and the writes land where they always did.
   The image must stay below 3000h: bank 2 is shared with
   the kanji / DATA extension module at offset 3000h (and
   the BASIC harness's flat model pre-maps this bank at
   F8000h with the cold image at F800:4000 over it,
   mirroring the paged layout). */
ENTRY(basic_num_gate)
SECTIONS {
  . = 0x0000;
  .text : {
    KEEP(*(.text.gate))
    *(.text)
    *(.text.*)
    *(.numeric_*)
  }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  .data : { *(.data) *(.data.*) }
  __rom_end = .;
  ASSERT(basic_num_gate == 0, "numeric gate moved from F800:0000")
  ASSERT(__rom_end <= 0x3000, "numeric module reaches into the kanji / DATA module at 3000h")
  ASSERT(SIZEOF(.rodata) == 0 && SIZEOF(.data) == 0,
         "numeric module must be stateless and literal-free (no .rodata/.data)")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
