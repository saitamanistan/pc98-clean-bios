/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Flat single-segment layout for the libgcc differential-test
 * driver: the host runner loads the image at offset 0 of one
 * 64 KiB segment and starts at _start.
 */
SECTIONS
{
	. = 0x0000;
	.text : {
		*(.text.entry)
		*(.text)
		*(.text.*)
	}
	.rodata : {
		*(.rodata)
		*(.rodata.*)
	}
	.data : {
		*(.data)
		*(.data.*)
	}
	.bss : {
		*(.bss)
		*(.bss.*)
		*(COMMON)
	}
	/DISCARD/ : {
		*(.comment)
		*(.note.GNU-stack)
	}
}
