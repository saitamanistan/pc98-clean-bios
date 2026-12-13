.code16
.intel_syntax noprefix
.global _start
_start:
    mov ax, 0x4300
    int 0x2f
    cmp al, 0x80
    jne fail
    mov ax, 0x4310
    int 0x2f
    mov word ptr [entry], bx
    mov word ptr [entry+2], es
    mov ah, 8
    lcall [entry]
    test ax, ax
    jz fail
    mov bx, dx
    mov di, offset digits
    mov cx, 4
next:
    rol bx, 4
    mov al, bl
    and al, 15
    cmp al, 10
    jb decimal
    add al, 7
decimal:
    add al, 48
    mov [di], al
    inc di
    loop next
    mov dx, offset msg
    mov ah, 9
    int 0x21
fail:
    int 0x20
entry: .long 0
msg: .ascii "XMS="
digits: .ascii "0000\r\n$"
