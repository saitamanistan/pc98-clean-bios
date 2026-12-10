/* SPDX-License-Identifier: GPL-2.0-or-later */
.code16
.section .text.cold_entry,"ax",@progbits
.globl basic_cold_entry
basic_cold_entry:
    call basic_cold_using_render
    lret
.globl basic_cold_decode_entry
basic_cold_decode_entry:
    call basic_cold_mbf_decode
    lret
.globl basic_cold_encode_entry
basic_cold_encode_entry:
    call basic_cold_mbf_encode
    lret
.globl basic_cold_single_print_entry
basic_cold_single_print_entry:
    push %ds
    push %ss
    pop %ds
    call basic_cold_single_print
    pop %ds
    lret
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
