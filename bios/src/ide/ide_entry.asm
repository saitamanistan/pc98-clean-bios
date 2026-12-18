.8086
.model small

extrn ide_initialise_body_ : near
extrn ide_boot_body_       : near
extrn ide_dispatch_        : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

public ide_header_
ide_header_:
    db 0CBh, 90h, 90h      ; +00h reserved: far return
    db 0CBh, 90h, 90h      ; +03h reserved
    db 0CBh, 90h, 90h      ; +06h reserved
    db 055h, 0AAh, 02Ah    ; +09h signature + class byte
    db 0E9h                ; +0Ch install
    dw ide_install_ - $ - 2
    db 0E9h                ; +0Fh initialise
    dw ide_initialise_ - $ - 2
    db 0CBh, 90h, 90h      ; +12h reserved
    db 0E9h                ; +15h boot
    dw ide_boot_ - $ - 2
    db 0E9h                ; +18h service entry
    dw ide_entry_ - $ - 2
    db 0CBh, 90h, 90h      ; +1Bh
    db 0CBh, 90h, 90h      ; +1Eh
    db 0CBh, 90h, 90h      ; +21h
    db 0CBh, 90h, 90h      ; +24h
    db 0CBh, 90h, 90h      ; +27h
    db 0CBh, 90h, 90h      ; +2Ah
    db 0CBh, 90h, 90h      ; +2Dh
    db 0CBh, 90h, 90h      ; +30h
    db 0CBh, 90h, 90h      ; +33h
    db 0CBh, 90h, 90h      ; +36h
    db 0CBh, 90h, 90h      ; +39h
    db 0CBh, 90h, 90h      ; +3Ch
    db 0CBh                ; +3Fh

public ide_install_
ide_install_ proc near
    mov byte ptr [bx], 0D8h
    cmp word ptr ds:[04B0h], 0
    jne inst_1
    mov word ptr ds:[04B0h], cs
inst_1:
    cmp word ptr ds:[04C0h], 0
    jne inst_2
    mov word ptr ds:[04C0h], cs
inst_2:
    retf
ide_install_ endp

public ide_initialise_
ide_initialise_ proc near
    push ds
    mov ax, ss
    mov ds, ax
    call ide_initialise_body_
    pop ds
    retf
ide_initialise_ endp

public ide_boot_
ide_boot_ proc near
    push ds
    mov ax, ss
    mov ds, ax
    call ide_boot_body_
    pop ds
    retf
ide_boot_ endp

public ide_entry_
ide_entry_ proc near
    push ds
    mov cx, ss
    mov dx, sp
    cmp cx, 0A1C0h
    je short ide_entry_nosw
    mov ax, 0A1C0h
    mov ss, ax
    mov sp, 0400h
    mov ds, ax
    push cx
    push dx
    push bp
    mov dx, cx
    mov ax, bp
    mov bx, cs
    call ide_dispatch_
    pop bp
    pop dx
    pop cx
    mov ss, cx
    mov sp, dx
    pop ds
    retf
ide_entry_nosw:
    mov ds, cx
    mov dx, cx
    mov ax, bp
    mov bx, cs
    call ide_dispatch_
    pop ds
    retf
ide_entry_ endp

_TEXT ends
end
