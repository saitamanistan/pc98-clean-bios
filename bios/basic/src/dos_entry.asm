.8086
.model small

_TEXT segment byte public 'CODE'
assume cs:_TEXT

public dos_fixed_entry_
dos_fixed_entry_:
    cli
    db 31h, 0C0h        ; xor ax, ax (matches DOS fixed-entry byte signature)
    mov ds, ax
    mov es, ax
    mov ax, 0030h
    mov ss, ax
    mov sp, 0FFFEh
    db 0EAh, 00h, 00h, 00h, 0F8h

_TEXT ends
end
