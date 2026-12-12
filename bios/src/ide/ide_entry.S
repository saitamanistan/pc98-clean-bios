# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# ide_entry.S -- the IDE option ROM's header, entry table
# and assembly entry bodies (install, and the stubs that
# reach the C bodies in ide.c).  The contract is
# spec/option-rom/spec-ide-rom.md: the header layout and
# the independent 3-byte entries are the disk-ROM ABI, so
# this file is assembly, not C.

    .code16
    .section .text.header,"ax"
    .globl ide_header
ide_header:
    .byte 0xCB, 0x90, 0x90      # +00h reserved: far return
    .byte 0xCB, 0x90, 0x90      # +03h reserved
    .byte 0xCB, 0x90, 0x90      # +06h reserved
    .byte 0x55, 0xAA, 0x2A      # +09h signature + class byte
    .byte 0xE9                  # +0Ch install
    .word ide_install - . - 2
    .byte 0xE9                  # +0Fh initialise
    .word ide_initialise - . - 2
    .byte 0xCB, 0x90, 0x90      # +12h reserved
    .byte 0xE9                  # +15h boot
    .word ide_boot - . - 2
    .byte 0xE9                  # +18h service entry
    .word ide_entry - . - 2
    # +1Bh..+3Eh: twelve more stub slots, and +3Fh a lone
    # far return, so a call landing anywhere in the
    # reserved span returns at once.
    .byte 0xCB, 0x90, 0x90      # +1Bh
    .byte 0xCB, 0x90, 0x90      # +1Eh
    .byte 0xCB, 0x90, 0x90      # +21h
    .byte 0xCB, 0x90, 0x90      # +24h
    .byte 0xCB, 0x90, 0x90      # +27h
    .byte 0xCB, 0x90, 0x90      # +2Ah
    .byte 0xCB, 0x90, 0x90      # +2Dh
    .byte 0xCB, 0x90, 0x90      # +30h
    .byte 0xCB, 0x90, 0x90      # +33h
    .byte 0xCB, 0x90, 0x90      # +36h
    .byte 0xCB, 0x90, 0x90      # +39h
    .byte 0xCB, 0x90, 0x90      # +3Ch
    .byte 0xCB                  # +3Fh

    .text

# Install (ROM sheet, Install): far-called by POST with
# DS = 0 and BX -> POST's report cell.  Write the report
# byte D8h, and claim INT 1Bh classes 0 and 8 in the
# registration table at 0000:04B0h for this image's
# segment, each only if still unclaimed (first claim
# wins).
    .globl ide_install
ide_install:
    movb $0xD8, (%bx)
    cmpw $0, 0x04B0
    jne 1f
    movw %cs, 0x04B0
1:  cmpw $0, 0x04C0
    jne 2f
    movw %cs, 0x04C0
2:  lret

# The C bodies (initialise, boot, service) follow the
# ia16 small-model convention under which DS == SS: some
# compiled functions reach their stack arguments and
# locals through DS, and the far calls arrive with the
# caller's arbitrary DS (POST's 0, or an INT 1Bh caller's
# own).  Each stub therefore saves DS, sets DS = SS for
# the body, and restores DS before the far return -- the
# same treatment the BIOS's SASI ROM service entry uses.
# Initialise (+0Fh): no arguments, no return value.
    .globl ide_initialise
ide_initialise:
    push %ds
    movw %ss, %ax
    movw %ax, %ds
    call ide_initialise_body
    pop %ds
    lret

# Boot (+15h): no arguments.  The C body returns on
# failure; on success it has already jumped to the IPL
# and never returns.
    .globl ide_boot
ide_boot:
    push %ds
    movw %ss, %ax
    movw %ax, %ds
    call ide_boot_body
    pop %ds
    lret

# The service entry at +18h, mirroring the BIOS's class
# entries (fd_entry): the router's far call arrives with
# SS:BP at the caller's saved-register frame; push the
# frame far pointer and this image's segment and call the
# C dispatcher.
    .globl ide_entry
ide_entry:
    push %ds
    movw %ss, %ax
    movw %ax, %ds
    push %cs
    push %ss
    push %bp
    call ide_dispatch
    add $6, %sp
    pop %ds
    lret
