/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * bios.ld -- flat link of the minimal BIOS at offset 0 of
 * the F800h window (bank 7 of the 96 KiB BIOS.ROM; see pack.py).
 * F800:0000..3FFF holds the BIOS main image; F800:4000..79FF is
 * reserved for BASIC cold-path routines (basic_cold.bin) reached
 * via far calls; F800:7A00..7FEF holds the POST verbose section
 * (post_verbose.o: the screen printers and detail lines, split
 * out because the main image is nearly full), the INT 1Fh
 * copy helper's read-only GDT (.rodata.int1f from
 * int1fcopy.o; the 7700h slot is full, and the table must
 * stay in the F800h window for lgdt %cs:), followed by the
 * INT 1Ch timer section (timer.o/int08.o: the AH=02h/03h
 * services and the IRQ0 handler), followed by the INT 1Ah
 * 1284 mode/status services (.text.prt1284 from int1a.o,
 * placed here because the main image is full -- the same
 * reason the timer section lives in the tail), which come
 * last so the sections before them keep their addresses; F800:7700..79FF
 * holds the INT 1Fh section (int1f.o/int1fcopy.o, plus
 * fd_probe_units, POST's one-shot FD probe -- POST-only code
 * kept with the tail sections; pack.py guards the BASIC cold
 * path against overrunning it); and
 * F800:7FF0..7FFF holds the reset vector.  The INT 1Eh
 * seat (int1e_thunk.o: a lone retf,
 * spec/bios/spec-dos-fixed-entry.md) is pinned at
 * F800:7FEC, in the tail gap the timer section leaves.
 * The POST entry section comes first so bios_entry lands at
 * offset 0, and the INT 1Bh FD class entry is pinned at
 * offset 18h, where the class router's far call lands.  Read-only data follows the code in the same
 * flat image; there is no writable image data (all state
 * lives in the work area). */
ENTRY(bios_entry)
SECTIONS {
  . = 0x0000;
  .text : {
    *(.text.entry)
    . = 0x18;
    *(.text.fdentry)
    *(.text)
  }
  ASSERT(fd_entry == 0x18,
         "fd_entry must sit at image offset 18h (the INT 1Bh class entry)")
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) *(.data) *(.data.*) }
  __rom_end = .;
  ASSERT(__rom_end <= 0x4000,
         "BIOS main image exceeds F800:0000..3FFF (the cold path owns 4000h on)")
  . = 0x7700;
  .text.int1f : { *(.text.int1f) }
  ASSERT(. <= 0x7A00,
         "INT 1Fh section exceeds the F800:7700..79FF slot")
  . = 0x7A00;
  .text.verbose : { *(.text.verbose) *(.rodata_verbose)
                    *(.rodata.int1f) }
  .text.timer : { *(.text.timer) *(.rodata_timer) }
  .text.prt1284 : { *(.text.prt1284) }
  ASSERT(. <= 0x7FF0,
         "POST verbose section exceeds the F800:7A00..7FEF slot")
  ASSERT(. <= 0x7FEC,
         "bank-7 tail sections reach the INT 1Eh seat at 7FECh")
  . = 0x7FEC;
  .text.int1e : { *(.text.int1e) }
  ASSERT(int1e_thunk == 0x7FEC,
         "int1e_thunk must sit at image offset 7FECh (the INT 1Eh seat, FD80:27ECh)")
  ASSERT(. <= 0x7FF0,
         "INT 1Eh thunk overruns the reset vector at 7FF0h")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
