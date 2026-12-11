/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Cold-path segment for BASIC, mapped at F800:4000..79FF
   inside bank 7 of the 96 KiB BIOS.ROM (see src/pack.py).
   The fixed entry accepts a near request pointer in AX.

   The DOS fixed-entry island (spec/bios/spec-dos-fixed-entry.md)
   sits at 611Eh, inside this span: the link places all cold
   code and read-only data below 5800h (ahead of FD80:0000,
   keeping them clear of both the DOS island and the FD800h+
   region) and pins .text.dosisland at 611Eh.  The ASSERTs
   make any growth past 5800h loud: if the cold image ever
   outgrows 4000h..57FFh, split non-essential functions into
   a .text.high section at 613Eh.

   Offsets 4000h..4013h are reserved: the numeric gates that
   lived there moved to the bank-2 extension module
   (basic/src/num_ext.c), and the live gates keep their
   pinned offsets behind the reservation. */
SECTIONS {
  . = 0x4000;
  .text : {
    KEEP(*(.text.cold_entry))
    *(EXCLUDE_FILE(*dos_entry.o) .text)
    *(EXCLUDE_FILE(*dos_entry.o) .text.*)
    *(.numeric_*)
  }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  ASSERT(. <= 0x5800,
         "BASIC cold code/rodata entered FD80:0000+ (5800h+)")
  . = 0x611E;
  .text.dosisland : {
    *(.text.dos_entry)
  }
  ASSERT(dos_fixed_entry == 0x611E,
         "DOS fixed entry must sit at F800:611Eh (FD80:091Eh)")
  ASSERT(. <= 0x613E,
         "DOS fixed entry overruns its island reserve 611Eh..613Dh")
  ASSERT(basic_cold_statement_end_entry == 0x4014, "BASIC cold statement scan gate moved")
  ASSERT(basic_cold_error_text_entry == 0x401c, "BASIC cold error text gate moved")
  ASSERT(basic_cold_gfx_draw_entry == 0x4024, "BASIC cold gfx draw gate moved")
  ASSERT(basic_cold_editor_edit_entry == 0x4028, "BASIC cold editor gate moved")
  ASSERT(. <= 0x7A00, "basic_cold.bin exceeds F800:4000..79FF slot (POST verbose owns 7A00h on)")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
