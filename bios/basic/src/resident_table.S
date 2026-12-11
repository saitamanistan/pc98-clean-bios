/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
	.code16
	.section .resident_table, "ax"
	.globl resident_library_table
resident_library_table:
	.ascii "PBIO"
	.word 2
	.word 28
	.byte 0xea
	.word mdl_paint_fill_ext
	.word 0xf000
	.byte 0xea
	.word mdl_fill_rect_ext
	.word 0xf000
	.byte 0xea
	.word mdl_fill_area_ext
	.word 0xf000
	.byte 0xea
	.word mdl_clear_rect_ext
	.word 0xf000
