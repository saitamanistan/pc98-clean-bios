/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Banked kanji / DATA extension module: a flat image for
   ROM bank 2, executed at segment F800 while the bank is
   paged into the F8000h window (port 043Fh).  The gate is
   at offset 3000h -- the resident side calls F800:3000
   through the bank pager in basic_kanji_data_ext.  Bank 2
   is shared: the numeric extension module owns offsets
   0..2FFFh, this module owns 3000h..3FFFh.  The module is
   stateless: all data travels by far pointer in the
   request structs, so it carries no writable state.  The
   one .bss cell the MBF sources define, mbf_overflow_flag,
   is write-only dead state for the one MBF entry point
   linked here (mbf32_from_i32, for integer DATA data) --
   exactly as in the bank-2 numeric module, whose link
   discards the same cell -- so it is discarded here too.
   The image must stay below 4000h: the BASIC harness's
   flat model pre-maps this bank at F8000h and the cold
   image at F800:4000 over it, mirroring the paged layout. */
ENTRY(basic_kanji_data_gate)
SECTIONS {
  . = 0x3000;
  .text : {
    KEEP(*(.text.gate))
    *(.text)
    *(.text.*)
  }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  .data : { *(.data) *(.data.*) }
  __rom_end = .;
  ASSERT(basic_kanji_data_gate == 0x3000, "kanji/data gate moved from F800:3000")
  ASSERT(__rom_end <= 0x4000, "kanji/data module reaches into the cold image's flat-map slot (4000h)")
  ASSERT(SIZEOF(.data) == 0, "kanji/data module must be stateless (no .data)")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
