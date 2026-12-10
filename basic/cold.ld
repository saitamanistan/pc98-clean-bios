/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Cold-path segment for BASIC, mapped at F800:4000..79FF
   inside bank 7 of the 96 KiB BIOS.ROM (see src/pack.py).
   The fixed entry accepts a near request pointer in AX.

   The DOS fixed-entry island (spec/bios/spec-dos-fixed-entry.md)
   sits at 611Eh, inside this span: the link splits around
   it into three consecutive sections (.text, .text.dosisland,
   .text.high), which objcopy flattens into the one cold
   image.  The functions named in the low group below are
   the ones that currently fill 4000h..611Eh; every other
   function section goes high, at 613Eh.  The split works
   because the cold link line carries -ffunction-sections
   (see basic/Makefile for why it is on the link line
   only), so each function is its own input section and
   the groups are named, not measured.  The ASSERTs make
   any drift loud: if code growth pushes the low group
   into the island, or the island out of its 32-byte
   reserve, the link fails instead of moving the island.
   Rebalance the groups deliberately when that happens. */
SECTIONS {
  . = 0x4000;
  .text : {
    KEEP(*(.text.cold_entry))
    /* Low group: fills 4028h..611Eh. */
    *(.text.using_render_overflow)
    *(.text.cold_clip_line*)
    *(.text.cold_grcg_begin*)
    *(.text.cold_gdc_segment*)
    *(.text.basic_cold_error_text)
    *(.text.basic_cold_statement_end)
    *(.text.basic_cold_single_print)
    *(.text.basic_cold_mbf_encode)
    *(.text.basic_cold_mbf_decode)
    *(.text.basic_cold_using_render)
    *(.text.mbf32_pack)
    *(.text.mbf32_unpack)
    *(.text.cold_rect_edge)
    *(.text.mbf64_cmp)
    *(.text.mbf64_pack*)
  }
  ASSERT(. <= 0x611E,
         "BASIC cold low group outgrew the DOS fixed-entry island at 611Eh")
  . = 0x611E;
  .text.dosisland : {
    *(.text.dos_entry)
  }
  ASSERT(dos_fixed_entry == 0x611E,
         "DOS fixed entry must sit at F800:611Eh (FD80:091Eh)")
  ASSERT(. <= 0x613E,
         "DOS fixed entry overruns its island reserve 611Eh..613Dh")
  . = 0x613E;
  .text.high : {
    /* High group: every remaining function section. */
    *(.text)
    *(.text.*)
    *(.numeric_*)
  }
  ASSERT(basic_cold_entry == 0x4000, "BASIC cold gate moved")
  ASSERT(basic_cold_decode_entry == 0x4004, "BASIC cold decode gate moved")
  ASSERT(basic_cold_encode_entry == 0x4008, "BASIC cold encode gate moved")
  ASSERT(basic_cold_single_print_entry == 0x400c, "BASIC cold single print gate moved")
  ASSERT(basic_cold_statement_end_entry == 0x4014, "BASIC cold statement scan gate moved")
  ASSERT(basic_cold_error_text_entry == 0x401c, "BASIC cold error text gate moved")
  ASSERT(basic_cold_gfx_draw_entry == 0x4024, "BASIC cold gfx draw gate moved")
  ASSERT(basic_cold_editor_edit_entry == 0x4028, "BASIC cold editor gate moved")
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) }
  ASSERT(. <= 0x7A00, "basic_cold.bin exceeds F800:4000..79FF slot (POST verbose owns 7A00h on)")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.bss) *(COMMON) }
}
