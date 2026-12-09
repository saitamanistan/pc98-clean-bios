
# void int1f_xcopy(uint32_t src, uint32_t dst, uint32_t n)
# Copy n bytes (1..65536) between two linear addresses for
# the INT 1Fh AH=90h block move (src/bios/int1f.c).  Unlike
# the POST probe above, this runs at interrupt time, when
# the POST GDT page at linear 0600h may already hold DOS
# data, so it builds its own two-entry GDT on the stack:
# a null descriptor and a flat data descriptor (base 0,
# 4 GiB).  FS keeps the flat cache after the brief
# protected-mode excursion ("unreal mode"); the byte loop
# then addresses memory through FS with 32-bit offsets,
# which is what lets a chunk cross the 1 MiB line while the
# caller holds the A20 gate released.  The caller's GDTR
# and FS are restored before returning.  Interrupts are off
# inside and restored from the saved FLAGS at exit.
# Stack layout below %bp: -2 saved flags, -4 saved FS,
# -8/-12/-16 saved EBX/ECX/EDX; locals: -23 the saved GDTR
# (6 bytes), -29 the new GDTR pseudo-descriptor (6 bytes),
# -45 the GDT itself (16 bytes).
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
    sub $46, %sp
    sgdt -23(%bp)
    xor %eax, %eax
    mov %ax, -45(%bp)
    mov %ax, -43(%bp)
    mov %ax, -41(%bp)
    mov %ax, -39(%bp)
    movw $0xFFFF, -37(%bp)
    movw $0x0000, -35(%bp)
    movw $0x9200, -33(%bp)
    movw $0x00CF, -31(%bp)
    movw $15, -29(%bp)
    xor %edx, %edx
    mov %ss, %dx
    shl $4, %edx
    lea -45(%bp), %ax
    movzwl %ax, %eax
    add %eax, %edx
    mov %edx, -27(%bp)
    lgdt -29(%bp)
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
4:  lgdt -23(%bp)
    add $46, %sp
    popl %edx
    popl %ecx
    popl %ebx
    pop %fs
    popf
    pop %bp
    retw
