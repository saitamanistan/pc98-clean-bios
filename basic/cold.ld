/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Cold-path segment for BASIC, mapped at F800:4000..79FF
   inside bank 7 of the 96 KiB BIOS.ROM (see src/pack.py).
   The fixed entry accepts a near request pointer in AX. */
SECTIONS {
  . = 0x4000;
  .text : {
    KEEP(*(.text.cold_entry))
    *(.text) *(.text.*)
    *(.numeric_*)
  }
  ASSERT(basic_cold_entry == 0x4000, "BASIC cold gate moved")
  ASSERT(basic_cold_decode_entry == 0x4004, "BASIC cold decode gate moved")
  ASSERT(basic_cold_encode_entry == 0x4008, "BASIC cold encode gate moved")
  ASSERT(basic_cold_single_print_entry == 0x400c, "BASIC cold single print gate moved")
  ASSERT(basic_cold_statement_end_entry == 0x4014, "BASIC cold statement scan gate moved")
  ASSERT(basic_cold_error_text_entry == 0x401c, "BASIC cold error text gate moved")
  ASSERT(basic_cold_gfx_draw_entry == 0x4024, "BASIC cold gfx draw gate moved")
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  ASSERT(. <= 0x7A00, "basic_cold.bin exceeds F800:4000..79FF slot (POST verbose owns 7A00h on)")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
