.8086
.model small

extrn itf_main_ : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

public itf_entry_
itf_entry_ proc near
    cli
    cld
    xor ax, ax
    mov ds, ax
    in al, 35h
    test al, 80h
    jnz cold_start
    mov ax, ds:[0406h]
    mov ss, ax
    mov sp, ds:[0404h]
    mov byte ptr ds:[04F8h], 0EEh
    mov byte ptr ds:[04F9h], 0CBh
    mov al, 12h
    mov dx, 043Dh
    db 0EAh
    dw 04F8h
    dw 0000h
cold_start:
    xor ax, ax
    mov es, ax
    mov ss, ax
    mov sp, 0400h
    mov ax, cs
    call itf_main_
    hlt
itf_entry_ endp

public itf_handover_
itf_handover_ proc near
    mov di, 04F8h
    xor ax, ax
    mov es, ax
    mov byte ptr es:[di], 0EEh
    mov byte ptr es:[di+1], 0EAh
    mov word ptr es:[di+2], 0000h
    mov word ptr es:[di+4], 0F800h
    mov al, 12h
    mov dx, 043Dh
    db 0EAh
    dw 04F8h
    dw 0000h
itf_handover_ endp

_TEXT ends
end
