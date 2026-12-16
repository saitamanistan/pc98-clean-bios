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
    mov ax, 0060h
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
    mov ax, 0060h
    mov es, ax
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
    mov sp, word ptr ds:[06AAh]
    jmp basic_cold_continue_

public c4_default_
c4_default_:
    push es
    push ds
    push bp
    push di
    push si
    push dx
    push cx
    push bx
    push ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    mov ax, sp
    call basic_c4_dispatch_
    pop ax
    pop bx
    pop cx
    pop dx
    pop si
    pop di
    pop bp
    pop ds
    pop es
    iret

public c6_default_
c6_default_:
    mov al, 0FFh
    iret

public int_default_
int_default_:
    iret

_TEXT ends
end
