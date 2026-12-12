
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# void int1f_xcopy(uint32_t src, uint32_t dst, uint32_t n)
# Copy n bytes (1..65536) between two linear addresses for
# the INT 1Fh AH=90h block move (src/bios/int1f.c).  The copy
# enters protected mode just long enough to load FS with a
# flat data descriptor ("unreal mode"); the byte loop then
# addresses memory through FS with 32-bit offsets, which is
# what lets a chunk cross the 1 MiB line while the caller
# holds the A20 gate released.  The caller's GDTR and FS are
# restored before returning.  Interrupts are off inside and
# restored from the saved FLAGS at exit.
#
# The GDT and its lgdt pseudo-descriptor are constants
# (below, in .rodata.int1f): the descriptor is read-only in use,
# so it no longer needs 22 bytes of the caller's stack every
# call.  The saved GDTR (6 bytes) lives in the slot at
# segment 0 (INT1F_SAVEGDTR, 067Ah; see int1f.c).  The slot
# is single, but the entry trampoline saves and restores it
# around every dispatch, so a nested call leaves the outer
# call's saved GDTR intact.  Keeping the scratch off the
# stack is what lets the whole INT 1Fh chain run on the
# handler's small private stack (int1f.c).
    .code16gcc
    .section .text.int1f
    .globl int1f_xcopy
int1f_xcopy:
    push %bp
    mov %sp, %bp
    pushf
    cli
    push %fs
    pushl %ebx
    pushl %ecx
    pushl %edx
    push %ds
    xorw %ax, %ax
    movw %ax, %ds           # DS = 0: the save block's segment
    sgdt 0x067A
    lgdt %cs:int1f_gdtr
    mov %cr0, %eax
    or $1, %al
    mov %eax, %cr0
    jmp 1f
1:  mov $8, %ax
    mov %ax, %fs
    mov %cr0, %eax
    and $0xFE, %al
    mov %eax, %cr0
    jmp 2f
2:  mov 4(%bp), %ebx
    mov 8(%bp), %edx
    mov 12(%bp), %ecx
3:  test %ecx, %ecx
    jz 4f
    addr32 mov %fs:(%ebx), %al
    addr32 mov %al, %fs:(%edx)
    inc %ebx
    inc %edx
    dec %ecx
    jmp 3b
4:  lgdt 0x067A             # restore the caller's GDTR
    pop %ds
    popl %edx
    popl %ecx
    popl %ebx
    pop %fs
    popf
    pop %bp
    retw

# The flat GDT: a null descriptor and one data descriptor
# (base 0, limit 4 GiB).  int1f_gdtr is the lgdt
# pseudo-descriptor for it; its base is the descriptor's
# linear address in the F800h window, fixed at link time.
# The table lives in .rodata.int1f, which bios.ld places
# with the tail's read-only data (the F800:7A00 block): the
# 7700h INT 1Fh slot is full, and the table must stay inside
# the F800h window where lgdt %cs: can address it.
    .section .rodata.int1f
    .globl int1f_gdt
int1f_gdt:
    .word 0, 0, 0, 0
    .word 0xFFFF            # limit 0-15
    .word 0x0000            # base 0-15
    .word 0x9200            # base 16-23 = 0, access 92h
    .word 0x00CF            # limit 16-19 = F, flags C, base 24-31 = 0
    .globl int1f_gdtr
int1f_gdtr:
    .word 15
    .long int1f_gdt + 0xF8000
    .section .text.int1f

# int1f_trampoline -- the INT 1Fh entry body (int1f_entry in
# int1f.c jumps here; the main image has no room for it).
# Implements the stack contract documented in int1f.c:
# stage 1 pushes three transit words on the caller's stack
# (AX, DS, BP); stage 2 claims a private-stack level via
# INT1F_DEPTH (05FCh) and parks the level top in a fourth
# transit word; stage 3 switches stacks, builds this
# invocation's own save block (caller SS:SP and the saved-GDTR
# slot's previous contents) and the dispatch frame on the
# level's stack, and calls int1f_dispatch; stage 4 restores
# the caller's stacked FLAGS carry, pops the frame back,
# restores the GDTR slot and the depth counter, and returns
# to the caller's stack through the save pair with one LSS.
# A third concurrent entry (depth already 2) fails with CF=1
# without moving any data.
    .globl int1f_trampoline
int1f_trampoline:
    # --- stage 1: transit words on the caller's stack ----------
    push %ax
    pushw %ds
    pushw %bp
    movw %sp, %bp           # BP -> transit base (S0-6), SS = caller's
    # --- stage 2: claim a private-stack level ------------------
    xorw %ax, %ax
    movw %ax, %ds           # DS = 0 (work area)
    movw 0x05FC, %ax        # INT1F_DEPTH
    cmpw $2, %ax
    jae int1f_depth_fail
    incw 0x05FC
    testw %ax, %ax
    movw $0x0700, %ax       # level 0 top
    jz 1f
    subw $0x86, %ax         # level 1 top = 067Ah
1:  push %ax                # transit: level top at BP-2
    movw %ss, %ax
    movw %ax, %ds           # DS = caller's SS
    xorw %ax, %ax
    movw %ax, %ss           # SS = 0
    movw %ds:-2(%bp), %sp   # SP = this level's top
    # --- stage 3: per-invocation save + dispatch frame ---------
    pushw %ds               # save: caller SS
    leaw 6(%bp), %ax        # caller SP (transit base + 6)
    pushw %ax               # save: caller SP
    pushw %ss:0x067E        # save: GDTR slot +4
    pushw %ss:0x067C        # save: GDTR slot +2
    pushw %ss:0x067A        # save: GDTR slot +0
    pushw %ds:4(%bp)        # frame AX (transit)
    pushw %bx
    pushw %cx
    pushw %dx
    pushw %si
    pushw %di
    pushw %ds:0(%bp)        # frame BP (transit)
    pushw %ds:2(%bp)        # frame DS (transit)
    pushw %es               # frame ES
    movw %sp, %bp           # BP -> dispatch frame
    xorw %ax, %ax
    movw %ax, %ds           # DS = 0 for the C chain, as before
    pushw %cs
    pushw %ss
    pushw %bp
    callw int1f_dispatch
    addw $6, %sp
    # --- stage 4: unwind ----------------------------------------
    # Patch the caller's stacked FLAGS carry (the low byte at
    # saveSS:saveSP+4): clear bit 0, then OR the returned carry
    # (AL is 0/1) in.  The save pair sits above the frame:
    # +24 = caller SP, +26 = caller SS.
    andb $1, %al
    movw 24(%bp), %bx
    movw 26(%bp), %es
    andb $0xFE, %es:4(%bx)
    orb %al, %es:4(%bx)
    decw %ss:0x05FC         # release the level (SS = 0 here)
    popw %es
    popw %ds
    addw $2, %sp            # skip the BP slot: BP stays the frame base
    popw %di
    popw %si
    popw %dx
    popw %cx
    popw %bx
    popw %ax
    popw %ss:0x067A         # GDTR slot +0
    popw %ss:0x067C         # GDTR slot +2
    popw %ss:0x067E         # GDTR slot +4
    lss 24(%bp), %sp        # back on the caller's stack
    movw %sp, %bp
    subw $6, %bp            # BP -> transit base
    movw (%bp), %bp         # caller's BP (transit word)
    iret

int1f_depth_fail:
    # Both levels are busy: fail cleanly with CF=1, nothing
    # moved.  BP still addresses the caller's stack (SS =
    # caller's); the stacked FLAGS are at S0+4 = BP+10.  The
    # three transit words are popped back off.
    orw $1, 10(%bp)
    popw %bp
    popw %ds
    popw %ax
    iret
