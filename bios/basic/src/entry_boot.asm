.8086
.model small

include rom_syms.inc

extrn basic_cold_main_     : near
extrn basic_cold_continue_ : near
extrn basic_c4_dispatch_   : near
extrn mdl_halt_            : near

_TEXT segment byte public 'CODE'
assume cs:_TEXT

base_addr:
public _start0_
_start0_:
    db 0EBh, (service_go - _start0_ - 2), 90h
public _start3_
_start3_:
    db 0EBh, (direct_go - _start3_ - 2), 90h
public _start6_
_start6_:
    db 0EBh, (int1e_ret_ - _start6_ - 2), 90h
public int1e_ret_
int1e_ret_:
    iret

service_go:
    xor ax, ax
    mov es, ax
    and byte ptr es:[0500h], 0BFh
    jmp short bootstrap

direct_go:
    xor ax, ax
    mov es, ax
    or byte ptr es:[0500h], 40h

    db (40h - ($ - base_addr)) dup (90h)
public basic_magic_
basic_magic_:
    db "PC98BAS1"

bootstrap:
    cli
    cld
    push ds
    push cs
    pop ds
    xor si, si
    mov ax, 9000h
    mov es, ax
    xor di, di
    mov cx, ROM_END
    shr cx, 1
    inc cx
    rep movsw
    pop ds
    db 0EAh
    dw offset ram_entry
    dw 9000h

ram_entry:
    mov ax, cs
    mov ss, ax
    mov sp, 8000h
    mov dx, 043Dh
    mov al, 02h
    out dx, al
    ; Use the interpreter's existing 64 KiB symbol/string reservation,
    ; immediately after the program segment, for small-model data/stack.
    ; The public firmware work area remains at 0060h.
    xor ax, ax
    mov es, ax
    mov al, es:[0501h]
    and ax, 7
    jnz short reserve_internal_segment
    ; The 128 KiB configuration cannot fit a separate 64 KiB segment
    ; alongside the existing BASIC program area.
    mov ax, 0060h
    jmp short memory_segment_ready
reserve_internal_segment:
    mov ax, 2000h
    test byte ptr es:[0500h], 40h
    jz short memory_segment_ready
    mov ax, 4000h
memory_segment_ready:
    mov ds, ax
    mov ss, ax
    mov es, ax
    mov sp, 0F000h
    sti
    cld
    push ds
    push cs
    pop ds
    mov si, RODATA_LMA
    mov di, RODATA_VMA
    mov cx, RODATA_END
    sub cx, RODATA_VMA
    push es
    push ds
    rep movsb
    pop ds
    pop es
    mov di, BSS_START
    mov cx, BSS_END
    sub cx, di
    xor ax, ax
    rep stosb
    pop ds
    call basic_cold_main_
    call mdl_halt_
halt_loop:
    jmp short halt_loop

public cold_restack_
cold_restack_:
    mov ax, 0060h
    mov es, ax
    mov sp, word ptr es:[06AAh]
    jmp basic_cold_continue_

public c4_default_
c4_default_:
    push ds
    push es
    push bp
    push di
    push si
    push dx
    push cx
    push bx
    push ax
    mov ax, ss
    mov ds, ax
    mov ax, sp
    mov word ptr ds:[1790h], ax
    xor ax, ax
    mov es, ax
    mov al, es:[0501h]
    and al, 7
    jz short c4_no_extra
    mov ax, 2000h
    test byte ptr es:[0500h], 40h
    jz short c4_seg_ready
    mov ax, 4000h
    jmp short c4_seg_ready
c4_no_extra:
    mov ax, 0060h
c4_seg_ready:
    cli
    mov ss, ax
    mov sp, 0D800h
    mov ds, ax
    mov es, ax
    cld
    sti
    call basic_c4_dispatch_
    cli
    mov ax, 0060h
    mov ss, ax
    mov ds, ax
    mov es, ax
    mov sp, word ptr ds:[1790h]
    pop ax
    pop bx
    pop cx
    pop dx
    pop si
    pop di
    pop bp
    pop es
    pop ds
    iret

public c6_default_
c6_default_:
    mov al, 0FFh
    iret

; Resident DISK BASIC expects its public data and stack in 0060h.
; The interpreter's own near pointers use the relocated DS=SS segment.
public basic_disk_c6_
basic_disk_c6_:
    push bp
    push ds
    push es
    push si
    push dx
    pushf
    push ax
    mov si, sp
    mov ax, ss
    mov es, ax
    mov ax, 0060h
    mov dx, es
    cmp dx, ax
    je short c6_same_stack
    cli
    mov ss, ax
    mov sp, 0F7FEh
    push es
    push si
    push word ptr es:[si+2]
    popf
    mov dx, es:[si+4]
    mov ax, es:[si]
    push ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    pop ax
    xor bp, bp
    int 0C6h
    pop si
    pop es
    mov dx, es
    cli
    mov ss, dx
    mov sp, si
    add sp, 2
    popf
    pop dx
    pop si
    pop es
    pop ds
    pop bp
    ret
c6_same_stack:
    pop ax
    popf
    pop dx
    push ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    pop ax
    xor bp, bp
    int 0C6h
    pop si
    pop es
    pop ds
    pop bp
    ret

; Same as basic_disk_c6_, but forwards DX into INT C6h (needed by DI=0Eh
; disk read where CX = cylinder and DX = (head << 8) | sector).
; Both entry points share identical stack-switching code.
public basic_disk_c6_dx_
basic_disk_c6_dx_:
    jmp short basic_disk_c6_

; Far-callable Watcom __watcall wrapper (ax, dx, bx, cx -> ax, bx, cx, di)
public basic_disk_c6_far_
basic_disk_c6_far_:
    push di
    mov di, cx
    mov cx, bx
    mov bx, dx
    call basic_disk_c6_
    pop di
    retf

public basic_disk_c6_far_ptr_
basic_disk_c6_far_ptr_:
    mov dx, cs
    mov ax, offset basic_disk_c6_far_
    ret

; Bank 2 wrapper: pages Bank 7 in around basic_disk_c6_ and restores Bank 2.
; Used ONLY by the Bank 2 fallback (commercial disks without M26D disk_ext)
; so disk_ext callers on Bank 7 keep using unswitched basic_disk_c6_far_.
public basic_disk_c6_b2_far_
basic_disk_c6_b2_far_:
    push di
    mov di, cx
    mov cx, bx
    mov bx, dx
    push ax
    mov dx, 043Fh
    mov al, 0EEh
    out dx, al
    pop ax
    call basic_disk_c6_
    push ax
    mov dx, 043Fh
    mov al, 0E4h
    out dx, al
    pop ax
    pop di
    retf

public basic_disk_c6_b2_far_ptr_
basic_disk_c6_b2_far_ptr_:
    mov dx, cs
    mov ax, offset basic_disk_c6_b2_far_
    ret

; Call resident INT B4h with DS=ES=SS=0060h so stack-relative work stays
; inside the resident data segment instead of the relocated interpreter stack.
public basic_disk_b4_
basic_disk_b4_:
    push bp
    push ds
    push es
    push si
    push dx
    pushf
    push ax
    mov si, sp
    mov ax, ss
    mov es, ax
    mov ax, 0060h
    mov dx, es
    cmp dx, ax
    je short b4_same_stack
    cli
    mov ss, ax
    mov sp, 0F7FEh
    push es
    push si
    push word ptr es:[si+2]
    popf
    mov bp, es:[si]
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    int 0B4h
    mov ax, bp
    pop si
    pop es
    mov dx, es
    cli
    mov ss, dx
    mov sp, si
    add sp, 2
    popf
    pop dx
    pop si
    pop es
    pop ds
    pop bp
    ret
b4_same_stack:
    pop ax
    popf
    pop dx
    mov bp, ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    int 0B4h
    mov ax, bp
    pop si
    pop es
    pop ds
    pop bp
    ret

; Far transfer to a user routine, which returns through IRET.
; AX = segment, DX = offset, CX = argument count, BX = pointer table.
public basic_machine_call_
basic_machine_call_:
    push bp
    push bx
    push si
    push di
    push ds
    push es
    push cx
    pushf
    push ax
    mov si, sp
    mov ax, ss
    mov es, ax
    cmp ax, 0060h
    je short machine_same_stack
    mov ax, 0060h
    cli
    mov ss, ax
    mov sp, 0F7FEh
    push es
    push si
    push word ptr es:[si+2]
    popf
    mov ax, es:[si]
    mov si, cx
    push ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    pop ax
    pushf
    push cs
    mov cx, offset machine_public_return
    push cx
    push ax
    push dx
    mov ax, si
    retf
machine_public_return:
    pop si
    pop es
    mov dx, es
    cli
    mov ss, dx
    mov sp, si
    add sp, 2
    popf
    jmp short machine_call_return
machine_same_stack:
    pop ax
    popf
    mov si, cx
    ; CALL argument descriptors are copied to public memory by the caller;
    ; USR also exposes its accumulator in the public BASIC work area.
    push ax
    mov ax, 0060h
    mov ds, ax
    pop ax
    pushf
    push cs
    mov cx, offset machine_call_return
    push cx
    push ax
    push dx
    mov ax, si
    retf
machine_call_return:
    pop cx
    pop es
    pop ds
    pop di
    pop si
    pop bx
    pop bp
    ret

public int_default_
int_default_:
    iret

; INT 98h: observed default-console text clear.  Preserve the attribute
; plane and the function-key rows; the general CONSOLE contract is open.
public basic_text_clear_
basic_text_clear_:
    push ax
    push cx
    push di
    push es
    mov ax, 0A000h
    mov es, ax
    xor di, di
    mov ax, 0020h
    mov cx, 1600
    cld
    rep stosw
    mov ax, 0060h
    mov es, ax
    mov word ptr es:[1F00h], 0
    mov word ptr es:[1F02h], 0
    pop es
    pop di
    pop cx
    pop ax
    iret

; Minimal GSCREEN forms observed for the disk boot program.
public basic_gscreen_
basic_gscreen_:
    push ax
    cmp word ptr [bx], 3
    je gscreen_400
    cmp word ptr [bx], 0
    jne gscreen_done
    cmp word ptr [bx+2], 0
    je gscreen_enable
    cmp word ptr [bx+2], 0100h
    jne gscreen_done
    xor al, al
    out 0A6h, al
    mov al, 0Dh
    out 0A2h, al
    xor al, al
    out 0A4h, al
    mov al, 02h
    out 68h, al
    mov al, 09h
    out 68h, al
    mov al, 4Bh
    out 0A2h, al
    mov al, 01h
    out 0A0h, al
    mov al, 70h
    out 0A2h, al
    xor al, al
    out 0A0h, al
    out 0A0h, al
    out 0A0h, al
    mov al, 19h
    out 0A0h, al
    jmp short gscreen_done
gscreen_400:
    cmp word ptr [bx+2], 0
    je gscreen_enable
    cmp word ptr [bx+2], 0100h
    jne gscreen_done
    push cx
    mov ax, 4200h
    mov cx, 0C000h
    int 18h
    pop cx
    xor al, al
    out 6Ah, al             ; GSCREEN mode 3 uses the digital palette.
    out 0A4h, al
gscreen_enable:
    xor al, al
    out 0A6h, al
    mov al, 0Dh
    out 0A2h, al
gscreen_done:
    pop ax
    iret

_TEXT ends
end
