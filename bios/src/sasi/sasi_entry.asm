.8086
.model small

extrn sasi_probe_ready_     : near
extrn sasi_initialise_body_ : near
extrn sasi_boot_body_       : near
extrn sasi_dispatch_        : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

public sasi_header_
sasi_header_:
    db 0CBh, 90h, 90h      ; +00h reserved: far return
    db 0CBh, 90h, 90h      ; +03h reserved
    db 0CBh, 90h, 90h      ; +06h reserved
    db 055h, 0AAh, 02Ah    ; +09h signature + class byte
    db 0E9h                ; +0Ch install
    dw sasi_install_ - $ - 2
    db 0E9h                ; +0Fh initialise
    dw sasi_initialise_ - $ - 2
    db 0CBh, 90h, 90h      ; +12h reserved
    db 0E9h                ; +15h boot
    dw sasi_boot_ - $ - 2
    db 0E9h                ; +18h service entry
    dw sasi_entry_ - $ - 2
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

public sasi_install_
sasi_install_ proc near
    push ds
    push bx
    mov ax, ss
    mov ds, ax
    call sasi_probe_ready_
    pop bx
    pop ds
    test ax, ax
    jz short inst_done
    mov byte ptr [bx], 0D9h
    cmp word ptr ds:[04B0h], 0
    jne inst_1
    mov word ptr ds:[04B0h], cs
inst_1:
    cmp word ptr ds:[04C0h], 0
    jne inst_done
    mov word ptr ds:[04C0h], cs
inst_done:
    retf
sasi_install_ endp

public sasi_initialise_
sasi_initialise_ proc near
    push ds
    mov ax, ss
    mov ds, ax
    call sasi_initialise_body_
    pop ds
    retf
sasi_initialise_ endp

public sasi_boot_
sasi_boot_ proc near
    push ds
    mov ax, ss
    mov ds, ax
    call sasi_boot_body_
    pop ds
    retf
sasi_boot_ endp

public sasi_entry_
sasi_entry_ proc near
    push ds
    mov cx, ss
    mov dx, sp
    cmp cx, 0A180h
    je short sasi_entry_nosw
    mov ax, 0A180h
    mov ss, ax
    mov sp, 0400h
    mov ds, ax
    push cx
    push dx
    push bp
    mov dx, cx
    mov ax, bp
    mov bx, cs
    call sasi_dispatch_
    pop bp
    pop dx
    pop cx
    mov ss, cx
    mov sp, dx
    pop ds
    retf
sasi_entry_nosw:
    mov ds, cx
    mov dx, cx
    mov ax, bp
    mov bx, cs
    call sasi_dispatch_
    pop ds
    retf
sasi_entry_ endp

_TEXT ends
end
