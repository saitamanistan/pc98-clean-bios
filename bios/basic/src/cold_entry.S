/* SPDX-License-Identifier: GPL-2.0-or-later */
.code16
.section .text.cold_entry,"ax",@progbits
/* The four numeric gates that used to occupy 4000h..4013h
   (USING render, double decode/encode, single print) moved to
   the bank-2 numeric extension module (basic/src/num_ext.c),
   reached through mdl_bank_call.  Their slots stay reserved
   so the live gates below keep their pinned offsets. */
    .fill 0x14, 1, 0xcb
.globl basic_cold_statement_end_entry
basic_cold_statement_end_entry:
    push %ds
    push %ss
    pop %ds
    call basic_cold_statement_end
    pop %ds
    lret
.globl basic_cold_error_text_entry
basic_cold_error_text_entry:
    push %ds
    push %cs
    pop %ds
    call basic_cold_error_text
    pop %ds
    lret
.globl basic_cold_gfx_draw_entry
basic_cold_gfx_draw_entry:
    call basic_cold_gfx_draw
    lret
.globl basic_cold_editor_edit_entry
basic_cold_editor_edit_entry:
    call basic_cold_editor_edit
    lret
