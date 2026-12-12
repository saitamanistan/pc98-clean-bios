.8086
.model small

include rom_syms.inc

extrn _g_prog_seg : word
extrn mdl_init_   : near
extrn core_list_  : near
extrn core_run_   : near
extrn mdl_halt_   : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

public harness_list_
harness_list_:
    mov ax, 0060h
    mov ds, ax
    mov ss, ax
    mov es, ax
    mov sp, 0F000h
    cld
    push ds
    push cs
    pop ds
    mov si, RODATA_LMA
    mov di, RODATA_VMA
    mov cx, RODATA_END
    sub cx, RODATA_VMA
    rep movsb
    pop ds
    mov di, BSS_START
    mov cx, BSS_END
    sub cx, di
    xor ax, ax
    rep stosb
    mov word ptr _g_prog_seg, 1000h
    call mdl_init_
    call core_list_
    jmp mdl_halt_

public harness_run_
harness_run_:
    mov ax, 0060h
    mov ds, ax
    mov ss, ax
    mov es, ax
    mov sp, 0F000h
    cld
    push ds
    push cs
    pop ds
    mov si, RODATA_LMA
    mov di, RODATA_VMA
    mov cx, RODATA_END
    sub cx, RODATA_VMA
    rep movsb
    pop ds
    mov di, BSS_START
    mov cx, BSS_END
    sub cx, di
    xor ax, ax
    rep stosb
    mov word ptr _g_prog_seg, 1000h
    call mdl_init_
    call core_run_
    jmp mdl_halt_

_TEXT ends
end
